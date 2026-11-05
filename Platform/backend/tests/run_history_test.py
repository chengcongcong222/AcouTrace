import asyncio
from pathlib import Path

import httpx
import pytest

from helpers import resource_catalog, event, observe, success_result
from ns3_factory_backend.api import BackendSettings, create_app
from ns3_factory_backend.catalog import InMemoryRunCatalog, CatalogError
from ns3_factory_backend.run_history import RunHistory


class Gateway:
    def __init__(self):
        self.calls = 0
        self.block = False
        self.release = asyncio.Event()

    async def run(self, command, callback):
        self.calls += 1
        if self.block:
            await self.release.wait()
        await observe(callback, [event(command.run_id, 1)])
        return success_result(command.run_id)

    async def shutdown(self):
        self.release.set()


def command(run_id):
    return resource_catalog().resolve_command(run_id, 'acceptance4-experiment', '1')


def test_restart_restores_result_events_manifest_and_delete_does_not_resurrect(tmp_path):
    async def check():
        settings = BackendSettings(Path('/missing/worker'), tmp_path / 'repo',
            authoring_workspace_root=tmp_path / 'workspace', persist_run_history=True)
        gateway = Gateway()
        app = create_app(settings, gateway=gateway, resource_catalog=resource_catalog())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            created = (await client.post('/runs', json={'experiment_id':'acceptance4-experiment','experiment_version':'1'})).json()
            rid = created['run_id']
            await app.state.catalog.wait_terminal(rid)
            # wait_terminal holds the same gate as terminal archive publication.
            await app.state.catalog.shutdown()
            paths = [f'/runs/{rid}', f'/runs/{rid}/results', f'/runs/{rid}/events', f'/runs/{rid}/definition-context', f'/runs/{rid}/acceptance-evidence']
            before = {p: (await client.get(p)).text for p in paths}
        restored_gateway = Gateway()
        restored = create_app(settings, gateway=restored_gateway, resource_catalog=resource_catalog())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restored), base_url='http://test') as client:
            for p in paths:
                response = await client.get(p)
                assert response.status_code == 200, response.text
                assert response.text == before[p]
            assert restored_gateway.calls == 0
            assert len((await client.get('/runs')).json()) == 1
            response = await client.post('/runs/delete', json={'run_ids':[rid]})
            assert response.status_code == 200, response.text
            assert (await client.get(f'/runs/{rid}/results')).status_code == 404
        again = create_app(settings, gateway=Gateway(), resource_catalog=resource_catalog())
        assert await again.state.catalog.list_runs() == ()
    asyncio.run(check())


def test_batch_delete_rejects_active_member_without_partial_deletion(tmp_path):
    async def check():
        gateway = Gateway()
        ids = iter(['finished', 'active'])
        catalog = InMemoryRunCatalog(gateway, id_factory=lambda:next(ids), history_path=tmp_path/'runs.db')
        await catalog.create(command)
        await catalog.wait_terminal('finished')
        gateway.block = True
        await catalog.create(command)
        with pytest.raises(CatalogError, match='未删除'):
            await catalog.delete(['finished','active'])
        assert len(await catalog.list_runs()) == 2
        assert len(RunHistory(tmp_path/'runs.db').load()) == 2
        gateway.release.set()
        await catalog.wait_terminal('active')
        await catalog.delete(['finished','active'])
        assert await catalog.list_runs() == ()
    asyncio.run(check())


def test_interrupted_admission_is_not_reexecuted_or_reported_completed(tmp_path):
    async def check():
        path = tmp_path/'runs.db'
        history = RunHistory(path)
        history.save_many([dict(command=command('interrupted').model_dump(mode='json'),catalog_sequence=1,
            lifecycle='Running',events=[],terminal_run=None,result=None,failure=None,metadata={})])
        gateway = Gateway()
        catalog = InMemoryRunCatalog(gateway, history_path=path)
        run = await catalog.get('interrupted')
        assert run.lifecycle == 'Failed' and run.failure.code == 'Interrupted'
        assert not run.result_available and run.event_stream_complete is None
        assert gateway.calls == 0
    asyncio.run(check())


def test_archive_failure_preserves_physical_result_and_retry_saves(tmp_path, monkeypatch):
    async def check():
        gateway = Gateway()
        gateway.block = True
        catalog = InMemoryRunCatalog(gateway, id_factory=lambda:'saved-later', history_path=tmp_path/'runs.db')
        await catalog.create(command)
        original = catalog.history.save_many
        def fail(_): raise OSError('disk full')
        monkeypatch.setattr(catalog.history, 'save_many', fail)
        gateway.release.set()
        await catalog.wait_terminal('saved-later')
        run = await catalog.get('saved-later')
        assert run.lifecycle == 'Completed' and run.result_available and run.history_error
        monkeypatch.setattr(catalog.history, 'save_many', original)
        await catalog.retry_archive('saved-later')
        restored = InMemoryRunCatalog(Gateway(), history_path=tmp_path/'runs.db')
        assert (await restored.get('saved-later')).result_available
    asyncio.run(check())


def test_corrupt_event_identity_is_rejected(tmp_path):
    async def check():
        path = tmp_path/'runs.db'
        catalog = InMemoryRunCatalog(Gateway(), id_factory=lambda:'checked', history_path=path)
        await catalog.create(command)
        await catalog.wait_terminal('checked')
        rows = catalog.history.load()
        rows[0]['events'][0]['run_id'] = 'different-run'
        catalog.history.save_many(rows)
        with pytest.raises(ValueError, match='events'):
            InMemoryRunCatalog(Gateway(), history_path=path)
    asyncio.run(check())
