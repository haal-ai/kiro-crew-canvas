"""Account-isolation regression tests for every named Canvas API surface."""
import asyncio
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from test_post_sage_hardening import _Ctx, _Request, _load_routes

routes = _load_routes()
SOURCE = Path(__file__).with_name('generic.canvas.tsx').read_text()
ALICE = 'account-alice'
BOB = 'account-bob'
NAME = 'account~personal-agi-history-history1-revision1'


def body(source=SOURCE, history='history1', revision='revision1'):
    return {
        'scope': 'account', 'name': f'account~personal-agi-history-{history}-{revision}',
        'source': source,
        'managed': {'kind': 'personal-agi-history', 'historyId': history, 'revision': revision,
                    'reportDigest': 'a' * 64,
                    'sourceDigest': hashlib.sha256(source.encode('utf-8')).hexdigest()},
        'prompt': 'immutable report', 'canvasType': 'freestyle', 'sources': [],
    }


def call(ctx, handler, user=ALICE, name=NAME, payload=None, query=None):
    return asyncio.run(handler(_Request(user=user, match_info={'name': name},
                                       query=query, json_body=payload), ctx))


def result(response):
    return json.loads(response.text)


def test_managed_publish_pins_idempotence_and_immutable_source(tmp_path):
    ctx = _Ctx(tmp_path)
    first = call(ctx, routes.save_canvas, payload=body())
    assert first.status == 200, first.text
    saved = result(first)
    assert saved['name'] == NAME + '.canvas.tsx'
    assert saved['scope'] == 'account' and saved['immutable'] and not saved['refreshable']
    assert saved['navigationUrl'] == '/apps/canvas?canvas=' + NAME + '.canvas.tsx'
    assert saved['readUrl'].endswith(saved['name'])
    assert saved['exportUrl'] == saved['readUrl'] + '/export'
    assert not saved['idempotent']
    read = result(call(ctx, routes.read_canvas))
    assert read['source'] == SOURCE
    assert read['managed'] == body()['managed']
    original_meta = read['meta']
    again = body()
    again['prompt'] = 'must not rewrite provenance'
    assert result(call(ctx, routes.save_canvas, payload=again))['idempotent']
    assert result(call(ctx, routes.read_canvas))['meta'] == original_meta
    changed = body(SOURCE + '\n// revised')
    assert call(ctx, routes.save_canvas, payload=changed).status == 409
    changed_pin = body()
    changed_pin['managed']['reportDigest'] = 'b' * 64
    assert call(ctx, routes.save_canvas, payload=changed_pin).status == 409
    assert call(ctx, routes.save_canvas, payload={'name': NAME, 'source': SOURCE}).status == 409
    assert call(ctx, routes.refresh_canvas, payload={'dataBlock': 'const rows=[]'}).status == 409
    assert call(ctx, routes.start_refresh_job, payload={}).status == 409
    assert call(ctx, routes.update_meta, payload={'prompt': 'overwrite'}).status == 409
    assert result(call(ctx, routes.read_canvas))['source'] == SOURCE


def test_other_account_cannot_list_read_export_modify_or_seed_state(tmp_path):
    ctx = _Ctx(tmp_path)
    assert call(ctx, routes.save_canvas, payload=body()).status == 200
    listed = result(call(ctx, routes.list_canvases))['canvases']
    assert len(listed) == 1 and listed[0]['name'] == NAME + '.canvas.tsx'
    assert listed[0]['immutable'] and not listed[0]['refreshable']
    assert result(call(ctx, routes.list_canvases, user=BOB))['canvases'] == []
    for handler, payload in [
        (routes.read_canvas, None), (routes.export_canvas, None),
        (routes.save_canvas_data, {'count': 99}),
        (routes.refresh_canvas, {'dataBlock': 'const rows=[]'}),
        (routes.start_refresh_job, {}),
        (routes.update_meta, {'prompt': 'hijack'}),
        (routes.save_canvas, {'name': NAME, 'source': SOURCE}),
    ]:
        response = call(ctx, handler, user=BOB, payload=payload)
        assert response.status == 404, (handler.__name__, response.text)
    assert call(ctx, routes.save_canvas_data, payload={'count': 9}).status == 200
    assert result(call(ctx, routes.read_canvas))['data'] == {'count': 9}
    # Same handle in another account creates a distinct immutable publication.
    bob_source = SOURCE + '\n// bob private'
    assert call(ctx, routes.save_canvas, user=BOB, payload=body(bob_source)).status == 200
    assert result(call(ctx, routes.read_canvas, user=BOB))['source'] == bob_source
    assert result(call(ctx, routes.read_canvas))['source'] == SOURCE
    assert result(call(ctx, routes.read_canvas, user=BOB))['data'] is None


def test_legacy_shared_canvas_cannot_alias_managed_storage(tmp_path):
    ctx = _Ctx(tmp_path)
    call(ctx, routes.save_canvas, payload=body())
    stripped = NAME.removeprefix('account~')
    assert call(ctx, routes.read_canvas, user=BOB, name=stripped).status == 404
    assert call(ctx, routes.save_canvas, user=BOB, payload={'name': stripped, 'source': SOURCE}).status == 200
    assert len(result(call(ctx, routes.list_canvases, user=BOB))['canvases']) == 1
    assert result(call(ctx, routes.read_canvas))['scope'] == 'account'
    assert call(ctx, routes.refresh_canvas, user=BOB, name=stripped, payload={'dataBlock': 'const rows=[]'}).status == 200
    assert result(call(ctx, routes.read_canvas))['source'] == SOURCE
    assert all(route.method != 'DELETE' for route in routes.register_routes(ctx))


def test_owner_fields_bad_hashes_force_and_traversal_are_refused(tmp_path):
    ctx = _Ctx(tmp_path)
    for key in ['owner', 'owner_id', 'accountId', 'user', 'userId']:
        publication = body()
        publication[key] = ALICE
        assert call(ctx, routes.save_canvas, user=BOB, payload=publication).status == 400
    publication = body()
    publication['managed']['owner'] = ALICE
    assert call(ctx, routes.save_canvas, payload=publication).status == 400
    publication = body()
    publication['managed']['sourceDigest'] = '0' * 64
    assert call(ctx, routes.save_canvas, payload=publication).status == 400
    publication = body()
    publication['managed']['historyId'] = '../alice'
    assert call(ctx, routes.save_canvas, payload=publication).status == 400
    assert call(ctx, routes.read_canvas, name='account~../alice').status == 400
    publication = body('export const bad = 1')
    assert call(ctx, routes.save_canvas, payload=publication, query={'force':'1'}).status == 422
    assert call(ctx, routes.save_canvas, user=None, payload=body()).status == 401
    assert result(call(ctx, routes.list_canvases))['canvases'] == []


def test_concurrent_publication_atomicity_and_revision_preservation(tmp_path):
    ctx = _Ctx(tmp_path)
    # Competing valid digests for one revision cannot partially overwrite it.
    publications = [body(), body(SOURCE + '\n// conflicting revision')]
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda item: call(ctx, routes.save_canvas, payload=item), publications))
    assert sorted(r.status for r in responses) == [200, 409]
    published = result(call(ctx, routes.read_canvas))
    assert hashlib.sha256(published['source'].encode()).hexdigest() == published['managed']['sourceDigest']
    assert call(ctx, routes.save_canvas, payload=body(revision='revision2')).status == 200
    assert len(result(call(ctx, routes.list_canvases))['canvases']) == 2
    assert not list(tmp_path.rglob('.publish-*'))


def test_managed_source_preserves_exact_utf8_and_newlines(tmp_path):
    ctx = _Ctx(tmp_path)
    source = SOURCE.replace('\n', '\r\n') + '\r\n// café'
    assert call(ctx, routes.save_canvas, payload=body(source)).status == 200
    read = result(call(ctx, routes.read_canvas))
    assert read['source'] == source
    assert result(call(ctx, routes.save_canvas, payload=body(source)))['idempotent']


def test_owner_real_export_and_foreign_export_denied(tmp_path):
    ctx = _Ctx(tmp_path)
    assert call(ctx, routes.save_canvas, payload=body()).status == 200
    response = call(ctx, routes.export_canvas)
    assert response.status == 200, response.text
    assert response.content_type == 'text/html'
    assert call(ctx, routes.export_canvas, user=BOB).status == 404


def test_failed_managed_transaction_exposes_no_partial_source(tmp_path, monkeypatch):
    ctx = _Ctx(tmp_path)
    def fail_meta(*args):
        raise OSError('simulated metadata write failure')
    monkeypatch.setattr(routes, '_write_meta', fail_meta)
    assert call(ctx, routes.save_canvas, payload=body()).status == 500
    assert result(call(ctx, routes.list_canvases))['canvases'] == []
    assert call(ctx, routes.read_canvas).status == 404
    assert not list(tmp_path.rglob('.publish-*'))
