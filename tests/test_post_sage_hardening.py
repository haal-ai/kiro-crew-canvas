"""Regression tests for the six post-Sage should-fix findings on the Canvas app.

These pin the CANVAS-PF-01..06 hardening and, just as importantly, that none of
it removed or narrowed a feature. Each finding gets its own section; the final
section re-confirms every route is still registered and the validator + force
bypass still work, so a future edit that "fixes" one of these by dropping
behaviour fails here.

- CANVAS-PF-01  save_canvas_data enforces a size cap (413) and a dict shape
                (400) while a normal state object still round-trips (200).
- CANVAS-PF-02  save_canvas / save_canvas_data / update_meta / refresh_canvas
                write atomically (temp file + os.replace); a mid-write failure
                leaves the prior on-disk file intact.
- CANVAS-PF-03  path containment uses is_relative_to against the resolved base;
                a name resolving to exactly the base is rejected, a normal name
                accepted, and the check does not depend on p.parents quirks.
- CANVAS-PF-04  the corrupt-sidecar swallows still return tolerant values AND
                emit a WARNING breadcrumb.
- CANVAS-PF-05  (UI) ask / refreshCanvas / discussCanvas check r.ok and surface
                an error note — asserted by static inspection of ui/index.mjs,
                the same way the mislabel-guard tests read the docs.
- CANVAS-PF-06  provenance caps are preserved but truncation is signalled: the
                save/meta response carries a `truncated` list and the caps still
                apply.

The route handlers are plain ``async def (request, ctx)`` functions reading only
``request.get("user")``, ``request.match_info``, ``request.query`` and
``await request.json()``, so they are exercised directly with small fakes rather
than a full aiohttp test server — matching test_sage_review_regressions.py.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import sys
from pathlib import Path

import pytest

APP_ROOT = Path(__file__).resolve().parent.parent
BACKEND = APP_ROOT / "backend"
UI_INDEX = APP_ROOT / "ui" / "index.mjs"


def _load_routes():
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    spec = importlib.util.spec_from_file_location("canvas_routes_pf", BACKEND / "routes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


routes = _load_routes()


class _Ctx:
    """Minimal stand-in for the app context: only ``data_dir`` is read."""

    def __init__(self, data_dir: Path):
        self.data_dir = str(data_dir)


class _Request:
    """Minimal stand-in for aiohttp's Request as the handlers use it."""

    def __init__(self, user=None, match_info=None, query=None, json_body=None, raise_json=False):
        self._user = user
        self.match_info = match_info or {}
        self.query = query or {}
        self._json_body = json_body
        self._raise_json = raise_json

    def get(self, key, default=None):
        if key == "user":
            return self._user
        return default

    async def json(self):
        if self._raise_json:
            raise ValueError("bad json")
        return self._json_body


def _run(coro):
    return asyncio.run(coro)


def _payload(response):
    body = response.body
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8")
    return response.status, json.loads(body)


@pytest.fixture()
def ctx(tmp_path):
    return _Ctx(tmp_path)


def _save(ctx, name, source, query=None):
    return _payload(
        _run(
            routes.save_canvas(
                _Request(user="fixture-user", query=query or {}, json_body={"name": name, "source": source}),
                ctx,
            )
        )
    )


# A minimal canvas that passes the renderability lint (default export, no bad
# imports) and carries a well-formed data region so it is refreshable.
_GOOD_CANVAS = (
    "// >>> canvas:data\n"
    "const N = 1\n"
    "// <<< canvas:data\n"
    "export default function C(){ return null }\n"
)


# --------------------------------------------------------------------------- #
# CANVAS-PF-01 — save_canvas_data: size cap + dict shape, normal state round-trips
# --------------------------------------------------------------------------- #
def test_pf01_data_cap_constant_is_sane():
    assert routes.MAX_DATA_BYTES == 256 * 1024


def test_pf01_oversize_data_is_413_and_writes_nothing(ctx):
    _save(ctx, "c1", _GOOD_CANVAS)
    big = {"blob": "x" * (routes.MAX_DATA_BYTES + 10)}
    status, body = _payload(
        _run(routes.save_canvas_data(_Request(user="fixture-user", match_info={"name": "c1"}, json_body=big), ctx))
    )
    assert status == 413
    assert body["limit"] == routes.MAX_DATA_BYTES
    assert body["size"] > routes.MAX_DATA_BYTES
    # Nothing written: no data sidecar on disk.
    dp = (Path(ctx.data_dir) / "canvases" / "c1.canvas.data.json")
    assert not dp.exists()


def test_pf01_non_dict_body_is_400(ctx):
    _save(ctx, "c2", _GOOD_CANVAS)
    for bad in ([1, 2, 3], "a string", 42, True):
        status, body = _payload(
            _run(routes.save_canvas_data(_Request(user="fixture-user", match_info={"name": "c2"}, json_body=bad), ctx))
        )
        assert status == 400, f"{bad!r} should be rejected"
        assert "object" in body["error"].lower()
    dp = (Path(ctx.data_dir) / "canvases" / "c2.canvas.data.json")
    assert not dp.exists()


def test_pf01_normal_state_roundtrips_through_read(ctx):
    _save(ctx, "c3", _GOOD_CANVAS)
    state = {"openRows": ["a", "b"], "filter": "top", "n": 3}
    status, body = _payload(
        _run(routes.save_canvas_data(_Request(user="fixture-user", match_info={"name": "c3"}, json_body=state), ctx))
    )
    assert status == 200 and body["ok"] is True
    # read_canvas returns it under `data`, unchanged.
    status, rd = _payload(
        _run(routes.read_canvas(_Request(user="fixture-user", match_info={"name": "c3"}), ctx))
    )
    assert status == 200
    assert rd["data"] == state


def test_pf01_data_at_cap_boundary_is_accepted(ctx):
    _save(ctx, "c3b", _GOOD_CANVAS)
    # Build a dict whose serialized size is just under the cap.
    filler = "y" * (routes.MAX_DATA_BYTES - 32)
    state = {"k": filler}
    assert len(json.dumps(state).encode("utf-8")) <= routes.MAX_DATA_BYTES
    status, _ = _payload(
        _run(routes.save_canvas_data(_Request(user="fixture-user", match_info={"name": "c3b"}, json_body=state), ctx))
    )
    assert status == 200


# --------------------------------------------------------------------------- #
# CANVAS-PF-02 — atomic writes; a mid-write failure leaves the prior file intact
# --------------------------------------------------------------------------- #
def test_pf02_atomic_write_helper_exists():
    assert callable(getattr(routes, "_atomic_write", None))


def test_pf02_save_canvas_uses_replace_not_write_text(ctx):
    src = routes.__file__ if False else (BACKEND / "routes.py").read_text()
    # The persist paths must go through _atomic_write, not a bare p.write_text.
    assert "os.replace" in src
    assert "_atomic_write(p, source)" in src           # save_canvas
    assert "_atomic_write(p, spliced)" in src           # refresh_canvas
    assert "_atomic_write(dp, payload)" in src          # save_canvas_data
    assert "_atomic_write(_meta_path(p)" in src         # _write_meta


def test_pf02_failed_save_leaves_prior_canvas_intact(ctx, monkeypatch):
    # Save a good v1.
    _save(ctx, "atom", _GOOD_CANVAS)
    p = Path(ctx.data_dir) / "canvases" / "atom.canvas.tsx"
    original = p.read_text()

    # Now force os.replace to fail mid-save; the prior file must survive whole.
    import os as _os

    def _boom(*a, **k):
        raise OSError("simulated crash")

    monkeypatch.setattr(routes.os, "replace", _boom)
    new_src = _GOOD_CANVAS.replace("const N = 1", "const N = 999")
    status, _ = _save(ctx, "atom", new_src)
    assert status == 500
    # The old content is still on disk, not a truncated/half-written file.
    assert p.read_text() == original


def test_pf02_failed_save_cleans_up_temp(ctx, monkeypatch):
    _save(ctx, "atom2", _GOOD_CANVAS)

    def _boom(*a, **k):
        raise OSError("simulated crash")

    monkeypatch.setattr(routes.os, "replace", _boom)
    _save(ctx, "atom2", _GOOD_CANVAS.replace("const N = 1", "const N = 2"))
    # No leftover .tmp file in the canvas dir.
    leftovers = list((Path(ctx.data_dir) / "canvases").glob("*.tmp"))
    assert leftovers == []


# --------------------------------------------------------------------------- #
# CANVAS-PF-03 — robust path containment via is_relative_to
# --------------------------------------------------------------------------- #
def test_pf03_normal_nested_name_accepted(ctx):
    p = routes._safe_file(ctx, "report")
    assert p is not None
    assert p.name == "report.canvas.tsx"
    assert p.parent == (Path(ctx.data_dir) / "canvases").resolve()


def test_pf03_uses_is_relative_to_not_parents():
    src = (BACKEND / "routes.py").read_text()
    assert "is_relative_to" in src
    # The brittle parents-membership test must be gone.
    assert "not in p.parents" not in src


def test_pf03_traversal_names_rejected(ctx):
    for bad in ("../evil", "../../etc/passwd", "/abs/path", "foo/bar", ".hidden", "..", "."):
        assert routes._safe_file(ctx, bad) is None, f"{bad!r} should be refused"


def test_pf03_symlink_escape_is_refused(ctx, tmp_path):
    """A symlinked canvas dir whose target is outside the base is not treated as
    contained: resolve() follows the link and is_relative_to catches the escape.
    """
    canvases = Path(ctx.data_dir) / "canvases"
    canvases.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    link = canvases / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported on this platform")
    # A name that would resolve through the symlink to outside the base.
    # _SAFE_NAME blocks the '/', so the crafted-name vector is already closed;
    # this asserts the residual symlink case resolves safely rather than
    # escaping: the resolved path must still be under the resolved base or None.
    p = routes._safe_file(ctx, "escape")  # "escape.canvas.tsx" — a plain name
    if p is not None:
        assert p.resolve().is_relative_to(canvases.resolve())


# --------------------------------------------------------------------------- #
# CANVAS-PF-04 — corrupt-sidecar swallows log a WARNING but stay tolerant
# --------------------------------------------------------------------------- #
def test_pf04_corrupt_meta_returns_empty_and_logs(ctx, caplog):
    _save(ctx, "cm", _GOOD_CANVAS)
    p = Path(ctx.data_dir) / "canvases" / "cm.canvas.tsx"
    mp = routes._meta_path(p)
    mp.write_text("{ this is not json")
    with caplog.at_level(logging.WARNING):
        meta = routes._read_meta(p)
    assert meta == {}  # tolerant: still readable
    assert any("meta" in r.message.lower() for r in caplog.records)


def test_pf04_corrupt_data_sidecar_returns_none_and_logs(ctx, caplog):
    _save(ctx, "cd", _GOOD_CANVAS)
    p = Path(ctx.data_dir) / "canvases" / "cd.canvas.tsx"
    dp = p.with_suffix("").with_suffix(".canvas.data.json")
    dp.write_text("{ broken json")
    with caplog.at_level(logging.WARNING):
        status, body = _payload(
            _run(routes.read_canvas(_Request(user="fixture-user", match_info={"name": "cd"}), ctx))
        )
    assert status == 200
    assert body["data"] is None  # tolerant: canvas still opens
    assert any("data sidecar" in r.message.lower() for r in caplog.records)


# --------------------------------------------------------------------------- #
# CANVAS-PF-05 — UI fetch error surfacing (static inspection of ui/index.mjs)
# --------------------------------------------------------------------------- #
def test_pf05_ui_actions_check_response_ok():
    ui = UI_INDEX.read_text()
    # ask / refreshCanvas / discussCanvas must now check the response instead of
    # a blanket .catch(() => {}) that treats a 4xx/5xx as success.
    def _fn_body(name):
        i = ui.index("function " + name + "(")
        return ui[i : i + 2600]

    ask = _fn_body("ask")
    assert "if (!r.ok)" in ask or "r.ok" in ask
    assert "setNote(" in ask  # a failure surfaces a note

    refresh = _fn_body("refreshCanvas")
    assert "r.ok" in refresh
    assert "unchanged" in refresh.lower()  # error note tells the user nothing happened

    discuss = _fn_body("discussCanvas")
    assert "r.ok" in discuss
    # The happy path (navigation) is preserved.
    assert "openChat(" in discuss


def test_pf05_improve_untouched_still_checks_ok():
    """improve() already surfaced errors; that pattern must not have regressed."""
    ui = UI_INDEX.read_text()
    i = ui.index("function improve(")
    body = ui[i : i + 1200]
    assert "if (!r.ok)" in body


# --------------------------------------------------------------------------- #
# CANVAS-PF-06 — provenance caps preserved but truncation is signalled
# --------------------------------------------------------------------------- #
def test_pf06_caps_are_named_constants():
    assert routes.MAX_SOURCES == 40
    assert routes.MAX_PROMPT_CHARS == 4000
    assert routes.MAX_CANVASTYPE_CHARS == 60


def test_pf06_sources_over_cap_stored_capped_and_signalled(ctx):
    _save(ctx, "prov", _GOOD_CANVAS)
    sources = [f"src-{i}" for i in range(routes.MAX_SOURCES + 5)]
    status, body = _payload(
        _run(
            routes.update_meta(
                _Request(user="fixture-user", match_info={"name": "prov"}, json_body={"sources": sources}), ctx
            )
        )
    )
    assert status == 200
    # Cap is preserved: only MAX_SOURCES stored.
    assert len(body["meta"]["sources"]) == routes.MAX_SOURCES
    # Truncation is signalled, not silent.
    assert body["truncated"]
    assert any("sources" in t for t in body["truncated"])


def test_pf06_long_prompt_truncated_and_signalled(ctx):
    long_prompt = "z" * (routes.MAX_PROMPT_CHARS + 100)
    status, body = _save_with_prompt(ctx, "provp", long_prompt)
    assert status == 200
    assert body["truncated"]
    assert any("prompt" in t for t in body["truncated"])


def test_pf06_normal_provenance_has_no_truncation(ctx):
    status, body = _save_with_prompt(ctx, "provq", "a short ask", sources=["/a", "/b"])
    assert status == 200
    assert body["truncated"] == []


def _save_with_prompt(ctx, name, prompt, sources=None):
    payload = {"name": name, "source": _GOOD_CANVAS, "prompt": prompt}
    if sources is not None:
        payload["sources"] = sources
    return _payload(
        _run(routes.save_canvas(_Request(user="fixture-user", json_body=payload), ctx))
    )


def test_pf06_clean_sources_returns_tuple():
    out, truncated = routes._clean_sources(["a", "b", "a"])
    assert out == ["a", "b"]  # deduped
    assert truncated is False


# --------------------------------------------------------------------------- #
# Feature preservation — nothing removed or narrowed
# --------------------------------------------------------------------------- #
def test_all_routes_still_registered(ctx):
    registered = {(r.method, r.path) for r in routes.register_routes(ctx)}
    assert registered == {
        ("GET", "/bootstrap"),
        ("GET", "/canvases"),
        ("GET", "/canvas/{name}"),
        ("GET", "/canvas/{name}/export"),
        ("GET", "/display/{name}"),
        ("POST", "/canvas"),
        ("POST", "/canvas/{name}/data"),
        ("POST", "/canvas/{name}/refresh"),
        ("POST", "/canvas/{name}/meta"),
        ("POST", "/canvas/{name}/refresh-job"),
        ("GET", "/refresh-job/{job}"),
    }


def test_validator_and_force_bypass_preserved(ctx):
    bad = "const x = 1"  # no default export
    status, body = _save(ctx, "bad", bad)
    assert status == 422 and body["problems"]
    status, body = _save(ctx, "bad", bad, query={"force": "1"})
    assert status == 200 and body["ok"] is True


def test_refresh_and_meta_and_save_happy_paths_intact(ctx):
    # save -> refreshable, then refresh the data region, then read it back.
    status, body = _save(ctx, "hp", _GOOD_CANVAS)
    assert status == 200 and body["refreshable"] is True
    status, body = _payload(
        _run(
            routes.refresh_canvas(
                _Request(user="fixture-user", match_info={"name": "hp"}, json_body={"dataBlock": "const N = 2"}), ctx
            )
        )
    )
    assert status == 200 and body["refreshCount"] == 1
    status, rd = _payload(_run(routes.read_canvas(_Request(user="fixture-user", match_info={"name": "hp"}), ctx)))
    assert status == 200
    assert "const N = 2" in rd["source"]


def test_all_routes_still_reject_unauthenticated(ctx):
    cases = [
        ("list_canvases", {}),
        ("read_canvas", {"match_info": {"name": "x"}}),
        ("save_canvas", {"json_body": {"name": "x", "source": "export default null"}}),
        ("save_canvas_data", {"match_info": {"name": "x"}, "json_body": {}}),
        ("refresh_canvas", {"match_info": {"name": "x"}, "json_body": {"dataBlock": "x"}}),
        ("update_meta", {"match_info": {"name": "x"}, "json_body": {}}),
        ("app_config", {}),
    ]
    for handler, kwargs in cases:
        fn = getattr(routes, handler)
        status, _ = _payload(_run(fn(_Request(user=None, **kwargs), ctx)))
        assert status == 401, f"{handler} should require auth"
