"""Wall-display view: read-only access to a shared canvas without a dashboard session."""
from __future__ import annotations

import asyncio
import json

from test_post_sage_hardening import _Ctx, _Request, _load_routes

routes = _load_routes()
SOURCE = "export default function Board() {\n  return null;\n}\n"
KEY = "lobby-screen-7f3a"


def _seed(tmp_path, name="sales-board"):
    ctx = _Ctx(tmp_path)
    d = routes._canvas_dir(ctx)
    (d / f"{name}.canvas.tsx").write_text(SOURCE)
    (d / f"{name}.canvas.data.json").write_text(json.dumps({"tab": "q3"}))
    return ctx


def _get(ctx, name, user=None, query=None):
    req = _Request(user=user, match_info={"name": name}, query=query)
    return asyncio.run(routes.display_canvas(req, ctx))


def test_display_key_opens_a_shared_canvas(tmp_path, monkeypatch):
    monkeypatch.setenv(routes.DISPLAY_KEY_ENV, KEY)
    ctx = _seed(tmp_path)
    r = _get(ctx, "sales-board", query={"key": KEY})
    assert r.status == 200, r.text
    body = json.loads(r.text)
    assert body["name"] == "sales-board.canvas.tsx"
    assert body["source"] == SOURCE and body["data"] == {"tab": "q3"}
    assert r.headers["Cache-Control"] == "no-store"


def test_signed_in_user_needs_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv(routes.DISPLAY_KEY_ENV, KEY)
    ctx = _seed(tmp_path)
    assert _get(ctx, "sales-board.canvas.tsx", user="account-a").status == 200


def test_missing_or_wrong_key_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv(routes.DISPLAY_KEY_ENV, KEY)
    ctx = _seed(tmp_path)
    assert _get(ctx, "sales-board").status == 401
    assert _get(ctx, "sales-board", query={"key": KEY + "x"}).status == 401
    assert _get(ctx, "sales-board", query={"key": ""}).status == 401


def test_account_canvases_and_bad_names_are_not_served(tmp_path, monkeypatch):
    monkeypatch.setenv(routes.DISPLAY_KEY_ENV, KEY)
    ctx = _seed(tmp_path)
    q = {"key": KEY}
    assert _get(ctx, "account~personal-agi-history-h1-r1", query=q).status == 404
    assert _get(ctx, "../secrets", query=q).status == 400
    assert _get(ctx, "no-such-board", query=q).status == 404
