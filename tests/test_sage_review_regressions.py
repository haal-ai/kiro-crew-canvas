"""Regression tests for the two blocking Sage-review findings on the Canvas app.

Finding 1 — auth on GET /config
    ``app_config`` disclosed server-side filesystem paths without requiring an
    authenticated principal, unlike every sibling route. These tests pin that
    an unauthenticated caller now gets 401, and that an authenticated caller
    still receives the same body shape and the same path VALUES as before
    (the UI bootstrap must be unaffected).

Finding 2 — security-boundary mislabeling
    The save validator was described as if it were the security control. It is
    a loader/renderability LINT that is intentionally bypassable with
    ``?force=1``; the runtime security boundary is the sandboxed opaque-origin
    iframe under the dashboard CSP. These tests assert the documentation and
    the validator docstring say so, and guard against the old mislabeling
    creeping back — so a future edit that recasts the lint as the boundary,
    or drops the sandbox/CSP framing, fails here.

The route handlers are plain ``async def (request, ctx)`` functions that read
only ``request.get("user")``, ``request.match_info``, ``request.query`` and
``await request.json()``, so they are exercised directly with small fakes
rather than a full aiohttp test server. This keeps the regression coverage
fast and free of transport wiring that is not what the findings were about.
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
SKILL = APP_ROOT / "skills" / "canvas-author" / "SKILL.md"
VALIDATE_PY = BACKEND / "validate.py"


# --------------------------------------------------------------------------- #
# Load backend/routes.py by path. It imports ``.validate`` package-relative
# with a direct-path ``import validate`` fallback, so putting backend/ on
# sys.path lets the fallback resolve without installing the app as a package.
# --------------------------------------------------------------------------- #
def _load_routes():
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    spec = importlib.util.spec_from_file_location("canvas_routes", BACKEND / "routes.py")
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

    def __init__(self, user=None, match_info=None, query=None, json_body=None):
        self._user = user
        self.match_info = match_info or {}
        self.query = query or {}
        self._json_body = json_body

    def get(self, key, default=None):
        if key == "user":
            return self._user
        return default

    async def json(self):
        if self._json_body is None:
            raise ValueError("no json body")
        return self._json_body


def _run(coro):
    return asyncio.run(coro)


def _payload(response):
    """Status + decoded JSON body from an aiohttp Response the handler built."""
    body = response.body
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8")
    return response.status, json.loads(body)


@pytest.fixture()
def ctx(tmp_path):
    return _Ctx(tmp_path)


# --------------------------------------------------------------------------- #
# Finding 1 — GET /config requires an authenticated principal
# --------------------------------------------------------------------------- #
def test_config_unauthenticated_is_401(ctx):
    status, body = _payload(_run(routes.app_config(_Request(user=None), ctx)))
    assert status == 401
    assert body == {"error": "unauthorized"}


def test_config_authenticated_returns_paths(ctx):
    status, body = _payload(_run(routes.app_config(_Request(user="fixture-user"), ctx)))
    assert status == 200
    # Existing paths plus explicit support flags for safe private publishing.
    assert set(body) == {"canvasDir", "appDir", "capabilities"}
    assert body["capabilities"] == {"managedPublications": True, "standaloneHtmlExport": True}
    # Same path VALUES: canvasDir is <data_dir>/canvases, appDir its grandparent.
    assert body["canvasDir"] == str(Path(ctx.data_dir) / "canvases")
    assert body["appDir"] == str(Path(ctx.data_dir).parent)


def test_config_authed_body_matches_direct_construction(ctx):
    """Existing paths remain stable while API support is explicit."""
    _, body = _payload(_run(routes.app_config(_Request(user="fixture-user"), ctx)))
    expected = {
        "canvasDir": str(routes._canvas_dir(ctx)),
        "appDir": str(Path(ctx.data_dir).parent),
        "capabilities": {"managedPublications": True, "standaloneHtmlExport": True},
    }
    assert body == expected


def test_config_handler_gates_on_user_like_siblings(ctx):
    """Any falsy/absent principal is rejected, matching the sibling routes."""
    for absent in (None,):
        status, _ = _payload(_run(routes.app_config(_Request(user=absent), ctx)))
        assert status == 401


# --------------------------------------------------------------------------- #
# Every mutating/reading data route already gated — confirm none regressed to
# open access while we were touching this file.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "handler,kwargs",
    [
        ("list_canvases", {}),
        ("read_canvas", {"match_info": {"name": "x"}}),
        ("save_canvas", {"json_body": {"name": "x", "source": "export default null"}}),
        ("save_canvas_data", {"match_info": {"name": "x"}, "json_body": {}}),
        ("refresh_canvas", {"match_info": {"name": "x"}, "json_body": {"dataBlock": "x"}}),
        ("update_meta", {"match_info": {"name": "x"}, "json_body": {}}),
        ("app_config", {}),
    ],
)
def test_all_routes_reject_unauthenticated(ctx, handler, kwargs):
    fn = getattr(routes, handler)
    status, _ = _payload(_run(fn(_Request(user=None, **kwargs), ctx)))
    assert status == 401, f"{handler} should require auth"


# --------------------------------------------------------------------------- #
# Finding 2 — the security boundary is the sandbox + CSP, NOT the save lint,
# and the lint is intentionally bypassable with ?force=1.
# --------------------------------------------------------------------------- #
def test_validator_docstring_names_the_real_boundary():
    doc = VALIDATE_PY.read_text()
    lowered = doc.lower()
    # It must say it is NOT a security control...
    assert "not a security control" in lowered
    # ...and name the actual boundary: sandboxed opaque-origin iframe + CSP.
    assert "opaque origin" in lowered
    assert "content-security-policy" in lowered or "csp" in lowered
    assert "sandbox" in lowered
    # ...and that the lint is intentionally bypassable.
    assert "?force=1" in doc


def test_skill_doc_labels_lint_not_boundary():
    doc = SKILL.read_text()
    lowered = doc.lower()
    # The skill must present save validation as a lint, not the security control.
    assert "not a security control" in lowered
    assert "renderability" in lowered or "loader" in lowered
    # It must identify the runtime boundary as the sandbox + CSP.
    assert "opaque origin" in lowered
    assert "content-security-policy" in lowered or "csp" in lowered
    assert "sandbox" in lowered
    # And say the lint is bypassable with ?force=1.
    assert "?force=1" in doc


def test_no_unauthenticated_config_language_survives():
    """Guard against the exact mislabeled docstring returning verbatim."""
    routes_src = (BACKEND / "routes.py").read_text().lower()
    # The old docstring literally called the endpoint 'unauthenticated'.
    assert "unauthenticated config" not in routes_src


def test_force_mode_still_documented_and_bypassable():
    """Force mode must remain a documented, real feature — not silently removed."""
    routes_src = (BACKEND / "routes.py").read_text()
    # save_canvas still honours ?force=1 to skip validation.
    assert 'request.query.get("force")' in routes_src
    assert SKILL.read_text().count("?force=1") >= 1


# --------------------------------------------------------------------------- #
# Feature-preservation: the fixes must not have removed any route.
# --------------------------------------------------------------------------- #
def test_all_routes_still_registered(ctx):
    registered = {(r.method, r.path) for r in routes.register_routes(ctx)}
    expected = {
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
    assert registered == expected


def test_validator_and_force_bypass_preserved(ctx):
    """A canvas that fails the lint is refused (422), and ?force=1 stores it."""
    bad = "const x = 1"  # no default export -> a real renderability problem
    # Without force: refused.
    status, body = _payload(
        _run(routes.save_canvas(_Request(user="fixture-user", json_body={"name": "bad", "source": bad}), ctx))
    )
    assert status == 422
    assert body["problems"]
    # With force: stored anyway (the lint is bypassable, the sandbox still confines it).
    status, body = _payload(
        _run(
            routes.save_canvas(
                _Request(user="fixture-user", query={"force": "1"}, json_body={"name": "bad", "source": bad}),
                ctx,
            )
        )
    )
    assert status == 200
    assert body["ok"] is True
