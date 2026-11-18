"""Export route uses isolated temp data and the real local compiler, never the gateway."""
import asyncio
import json
from pathlib import Path

import pytest

from test_post_sage_hardening import _Ctx, _Request, _load_routes

routes = _load_routes()
FIXTURE = Path(__file__).with_name('generic.canvas.tsx').read_text()


def run(tmp_path, *, user=True, name='sample', query=None):
    return asyncio.run(routes.export_canvas(
        _Request(user={} if user else None, match_info={'name': name}, query=query), _Ctx(tmp_path)))


def test_export_auth_names_missing_and_theme(tmp_path):
    assert run(tmp_path, user=False).status == 401
    assert run(tmp_path, name='../escape').status == 400
    assert run(tmp_path).status == 404
    assert run(tmp_path, query={'theme': 'host'}).status == 400


def test_real_export_is_attachment_and_keeps_source_unchanged(tmp_path):
    p = tmp_path / 'canvases' / 'sample.canvas.tsx'
    p.parent.mkdir()
    p.write_text(FIXTURE)
    state = p.with_suffix('').with_suffix('.canvas.data.json')
    state.write_text('{"count":4}')
    response = run(tmp_path)
    if response.status == 503:
        pytest.skip('Run npm ci in Canvas source for export integration tests')
    assert response.status == 200, response.text
    assert response.content_type == 'text/html'
    assert response.headers['Content-Disposition'] == 'attachment; filename="sample.html"'
    assert response.headers['Cache-Control'] == 'no-store'
    assert 'Standalone Canvas' in response.text
    assert p.read_text() == FIXTURE
    assert state.read_text() == '{"count":4}'
    assert len(list(p.parent.iterdir())) == 2


def test_export_missing_tooling_and_invalid_source(tmp_path, monkeypatch):
    p = tmp_path / 'canvases' / 'sample.canvas.tsx'
    p.parent.mkdir()
    p.write_text(FIXTURE)
    with monkeypatch.context() as m:
        m.setattr(routes.shutil, 'which', lambda name: None)
        assert run(tmp_path).status == 503
    p.write_text('import fs from "fs"; export default function C(){return null}')
    if not routes.shutil.which('node'):
        pytest.skip('Node not installed')
    response = run(tmp_path)
    assert response.status in (422, 503)
    assert p.read_text().startswith('import fs')


def test_export_timeout_kills_compiler_and_reaps_it(tmp_path, monkeypatch):
    p = tmp_path / 'canvases' / 'sample.canvas.tsx'
    p.parent.mkdir()
    p.write_text(FIXTURE)
    calls = []
    class Process:
        returncode = None
        def kill(self):
            calls.append('kill')
            self.returncode = -9
        async def communicate(self, payload=None):
            if self.returncode is None:
                await asyncio.sleep(1)
            calls.append('reap')
            return b'', b''
    async def spawn(*args, **kwargs):
        return Process()
    monkeypatch.setattr(routes.asyncio, 'create_subprocess_exec', spawn)
    monkeypatch.setattr(routes, 'EXPORT_TIMEOUT_SECONDS', .001)
    if not routes.shutil.which('node'):
        pytest.skip('Node not installed')
    response = run(tmp_path)
    if response.status == 503:
        pytest.skip('Run npm ci in Canvas source')
    assert response.status == 504
    assert calls == ['kill', 'reap']
