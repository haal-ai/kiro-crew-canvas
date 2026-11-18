"""Background refresh jobs: a hidden agent run the panel can poll to completion.

Pins the behaviour that replaced the old "send a chat message, clear the spinner
after 8 s" refresh:

- the refresh runs through ctx.spawn with the app's OWN agent (no chat slot);
- the job stays `running` until the spawned agent is actually done;
- the BACKEND splices + validates what the agent staged, so a bad region never
  reaches the canvas and a missing one is reported, not shown as success;
- a restart (unknown spawn id, read as done) finalizes from the staged file;
- the UI polls the job instead of posting to /api/chat for a refresh.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest

APP_ROOT = Path(__file__).resolve().parent.parent
BACKEND = APP_ROOT / "backend"


def _load_routes():
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    spec = importlib.util.spec_from_file_location("canvas_routes_job", BACKEND / "routes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


routes = _load_routes()

CANVAS = (
    "// >>> canvas:data\n"
    "const N = 1\n"
    "// <<< canvas:data\n"
    "export default function C(){ return null }\n"
)


class _Spawn:
    def __init__(self, fail=False):
        self.calls = []
        self.done = False
        self.fail = fail

    async def run(self, task, agent="", *, silent=False, model=""):
        if self.fail:
            raise RuntimeError("host declined")
        self.calls.append({"task": task, "agent": agent, "silent": silent})
        return "spawn-1"

    def is_done(self, spawn_id):
        return self.done


class _Ctx:
    def __init__(self, data_dir, spawn=None):
        self.data_dir = str(data_dir)
        self.spawn = spawn


class _Req:
    def __init__(self, match_info=None, user="fixture-user"):
        self.match_info = match_info or {}
        self.query = {}
        self._user = user

    def get(self, key, default=None):
        return self._user if key == "user" else default

    async def json(self):
        return {}


def _call(handler, ctx, **mi):
    resp = asyncio.run(handler(_Req(match_info=mi), ctx))
    return resp.status, json.loads(resp.body.decode())


@pytest.fixture()
def setup(tmp_path):
    spawn = _Spawn()
    ctx = _Ctx(tmp_path, spawn)
    p = Path(ctx.data_dir) / "canvases" / "c.canvas.tsx"
    p.parent.mkdir(parents=True)
    p.write_text(CANVAS)
    (p.parent / "c.canvas.meta.json").write_text(json.dumps({"sources": ["/data/ledger.md"]}))
    return ctx, spawn, p


def _start(ctx):
    return _call(routes.start_refresh_job, ctx, name="c.canvas.tsx")


def _poll(ctx, job_id):
    return _call(routes.get_refresh_job, ctx, job=job_id)


def _staged(ctx, job_id, suffix):
    return Path(ctx.data_dir) / "refresh-jobs" / f"{job_id}.{suffix}"


def test_start_spawns_the_apps_own_agent_silently(setup):
    ctx, spawn, _ = setup
    status, body = _start(ctx)
    assert status == 202 and body["job"]["status"] == "running"
    call = spawn.calls[0]
    assert call["agent"] == routes.REFRESH_AGENT == "canvas-refresher"
    assert call["silent"] is True
    assert "/data/ledger.md" in call["task"] and "const N = 1" in call["task"]
    # Staging paths are inside the app's own data dir.
    assert str(_staged(ctx, body["job"]["id"], "region.tsx")) in call["task"]


def test_stays_running_until_the_agent_is_done(setup):
    ctx, spawn, p = setup
    job = _start(ctx)[1]["job"]
    _staged(ctx, job["id"], "region.tsx").write_text("const N = 2")
    assert _poll(ctx, job["id"])[1]["job"]["status"] == "running"
    assert "const N = 1" in p.read_text()  # not applied while the agent runs


def test_done_applies_staged_region_and_reports_notes(setup):
    ctx, spawn, p = setup
    job = _start(ctx)[1]["job"]
    _staged(ctx, job["id"], "region.tsx").write_text("```tsx\n// >>> canvas:data\nconst N = 2\n// <<< canvas:data\n```\n")
    _staged(ctx, job["id"], "notes.txt").write_text("N went from 1 to 2.")
    spawn.done = True
    status, body = _poll(ctx, job["id"])
    assert status == 200 and body["job"]["status"] == "done"
    assert body["job"]["changed"] is True and "1 to 2" in body["job"]["notes"]
    src = p.read_text()
    assert "const N = 2" in src and src.count("// >>> canvas:data") == 1
    meta = json.loads((p.parent / "c.canvas.meta.json").read_text())
    assert meta["refreshCount"] == 1 and meta["sources"] == ["/data/ledger.md"]
    # Staging files are cleaned up and a second poll does not re-apply.
    assert not _staged(ctx, job["id"], "region.tsx").exists()
    assert _poll(ctx, job["id"])[1]["job"]["status"] == "done"
    assert json.loads((p.parent / "c.canvas.meta.json").read_text())["refreshCount"] == 1


def test_agent_finishing_without_a_region_is_an_error_not_success(setup):
    ctx, spawn, p = setup
    job = _start(ctx)[1]["job"]
    spawn.done = True
    body = _poll(ctx, job["id"])[1]["job"]
    assert body["status"] == "error" and "unchanged" in body["error"]
    assert p.read_text() == CANVAS


def test_invalid_region_is_refused_and_canvas_untouched(setup):
    ctx, spawn, p = setup
    job = _start(ctx)[1]["job"]
    _staged(ctx, job["id"], "region.tsx").write_text("import x from 'lodash'\nconst N = 2")
    spawn.done = True
    body = _poll(ctx, job["id"])[1]["job"]
    assert body["status"] == "error" and body.get("error")
    assert p.read_text() == CANVAS


def test_restart_unknown_spawn_finalizes_from_staged_file(setup, tmp_path):
    ctx, spawn, p = setup
    job = _start(ctx)[1]["job"]
    _staged(ctx, job["id"], "region.tsx").write_text("const N = 3")
    restarted = _Ctx(tmp_path, None)  # e.g. no SDK after restart: reads as done
    assert _poll(restarted, job["id"])[1]["job"]["status"] == "done"
    assert "const N = 3" in p.read_text()


def test_second_start_reuses_the_running_job(setup):
    ctx, spawn, _ = setup
    first = _start(ctx)[1]["job"]
    status, body = _start(ctx)
    assert status == 200 and body["reused"] and body["job"]["id"] == first["id"]
    assert len(spawn.calls) == 1


def test_no_spawn_sdk_is_a_clear_503(setup, tmp_path):
    _, _, _ = setup
    status, body = _start(_Ctx(tmp_path, None))
    assert status == 503 and "restart" in body["hint"].lower()


def test_spawn_refusal_is_502(tmp_path):
    ctx = _Ctx(tmp_path, _Spawn(fail=True))
    p = Path(ctx.data_dir) / "canvases" / "c.canvas.tsx"
    p.parent.mkdir(parents=True)
    p.write_text(CANVAS)
    status, body = _start(ctx)
    assert status == 502 and "host declined" in body["detail"]


def test_bad_job_ids_are_404(setup):
    ctx, _, _ = setup
    for bad in ("../../etc/passwd", "zz", ""):
        assert _poll(ctx, bad)[0] == 404


def test_manifest_and_agent_are_wired():
    manifest = json.loads((APP_ROOT / "app.json").read_text())
    assert manifest["permissions"]["spawn"] is True
    assert "agents/canvas-refresher.json" in manifest["agents"]
    agent = json.loads((APP_ROOT / "agents" / "canvas-refresher.json").read_text())
    assert agent["name"] == routes.REFRESH_AGENT
    assert "shell" not in agent["tools"] and "execute_bash" not in agent["tools"]
    assert "spawn_run" in agent["managedToolPolicy"]["exclude"]


def test_ui_refresh_polls_the_job_instead_of_chat():
    ui = (APP_ROOT / "ui" / "index.mjs").read_text()
    i = ui.index("async function refreshCanvas(")
    body = ui[i : ui.index("/** Record which sources", i)]
    assert "/refresh-job" in body and "/api/chat" not in body
    assert "setTimeout(() => { setRefreshing('')" not in body  # no fake completion
    assert "REFRESH_JOB_KEY" in body  # reconnects after navigation


# --- deterministic sidecar refresh script -----------------------------------


def _script(p, body):
    s = p.with_name("c.canvas.refresh.py")
    s.write_text(body)
    return s


def test_sidecar_script_runs_instead_of_the_agent(setup):
    ctx, spawn, p = setup
    _script(p, "print('const N = 42')\n")
    status, body = _start(ctx)
    assert status == 200 and body["job"]["status"] == "done" and body["job"]["changed"] is True
    assert spawn.calls == []  # the LLM refresher was not used
    assert "const N = 42" in p.read_text()
    assert _poll(ctx, body["job"]["id"])[1]["job"]["status"] == "done"


def test_sidecar_script_failure_leaves_canvas_untouched(setup):
    ctx, spawn, p = setup
    _script(p, "import sys; sys.stderr.write('boom'); sys.exit(3)\n")
    status, body = _start(ctx)
    assert status == 500 and body["job"]["status"] == "error" and "boom" in body["job"]["error"]
    assert p.read_text() == CANVAS


def test_sidecar_script_invalid_region_is_refused(setup):
    ctx, spawn, p = setup
    _script(p, "print(\"import x from 'lodash'\")\n")
    status, body = _start(ctx)
    assert body["job"]["status"] == "error"
    assert p.read_text() == CANVAS


def test_interrupted_script_job_reads_as_error(setup):
    ctx, spawn, p = setup
    job = {"id": "0123456789abcdef", "canvas": p.name, "status": "running", "runner": "script", "startedAt": 1}
    routes._write_job(ctx, job)
    body = _poll(ctx, job["id"])[1]["job"]
    assert body["status"] == "error" and "interrupted" in body["error"]
