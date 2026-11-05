"""Record management is independent of receiver performance and raw byte support."""
import asyncio
from copy import deepcopy

import httpx
import pytest
from fastapi import FastAPI

from ns3_factory_backend.catalog import CatalogError
from ns3_factory_backend.file_experiments import attach_file_routes
from ns3_factory_backend.run_groups import RunGroups
from run_batch_catalog_test import SerialGateway, catalog


def record(i):
    return {"schema": "ns3-factory-run-group-v1", "group_id": f"group-{i:03}",
            "request_key": f"history-{i}", "archived": True,
            "created_at": f"2026-10-22T00:{i:02}:00+00:00",
            "common_snapshot": {"family": "CFileTransfer", "request": {
                "name": f"记录{i}", "filename": "sample.txt"}, "plan": {}},
            "members": [{"member": "C01", "run_id": f"run-{i}", "state": "Completed",
                "command": {"fixture": True}, "failure": None,
                "definition": {"recorded_channel": {"manifest": {
                    "asset_id": "blue" if i % 2 else "yellow", "name": "测试信道"},
                    "noise": {"mode": "None"}, "start_sample": "0"}},
                "result": {"file_report": {"status": "Verified" if i % 2 else "Incomplete"},
                           "file_frames": [[1, 2, 3]]}}]}


def test_history_pagination_filters_trash_restart_and_legacy_bytes(tmp_path):
    async def check():
        groups = RunGroups(catalog(SerialGateway()), tmp_path / "groups")
        # Insert out of date order, then reload: ordering must not depend on UUID/insertion.
        for i in reversed(range(17)):
            groups.store.save(record(i))
        app = FastAPI()
        attach_file_routes(app, tmp_path, groups, {})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            first = (await c.get("/file-experiments/history")).json()
            assert first["total"] == 17 and len(first["items"]) == 15
            assert first["items"][0]["group_id"] == "group-016"
            assert (await c.get("/file-experiments/history?page=2")).json()["items"][0]["group_id"] == "group-001"
            assert (await c.get("/file-experiments/history?channel=blue&outcome=verified")).json()["total"] == 8
            assert (await c.get("/file-experiments/history?q=不存在")).json()["total"] == 0
            assert (await c.get("/file-experiments/history?page_size=51")).status_code == 422
            before = deepcopy(groups.store.get("group-016"))
            assert (await c.delete("/file-experiments/group-016")).status_code == 200
            assert (await c.get("/file-experiments/history")).json()["total"] == 16
            assert (await c.get("/file-experiments/history?deleted=true")).json()["total"] == 1
            assert groups.store.get("group-016")["members"] == before["members"]
        restored = RunGroups(catalog(SerialGateway()), tmp_path / "groups")
        assert restored.store.get("group-016")["deleted"]
        await restored.trash_file("group-016", False)
        assert not restored.store.get("group-016")["deleted"]
        assert restored.store.get("group-016")["members"] == before["members"]
        # Active records and unarchived results cannot be removed.
        active = record(20)
        active["members"][0]["state"] = "Running"
        restored.store.save(active)
        with pytest.raises(CatalogError, match="等待实验结束"):
            await restored.trash_file("group-020", True)
        restored.archive_errors["group-016"] = {"code": "ArchiveWriteFailed"}
        with pytest.raises(CatalogError, match="等待实验结束"):
            await restored.trash_file("group-016", True)
    asyncio.run(check())
