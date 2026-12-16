"""Fault injection is scoped to each test's temporary repository."""

from test_data import api, demo
from test_assets import request, publish, base
from test_solver import solve
from ns3_factory_backend.identification.storage import Store
import hashlib, shutil
from types import SimpleNamespace


def fingerprint(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def test_recovery(api, monkeypatch):
    task, q = solve(api, demo("bellhop"))
    b = request(api, task)
    a = publish(api, b)
    db = api.db
    before = fingerprint(db.assets)
    with monkeypatch.context() as m:
        m.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
        res = api.post(base + "/publish", json=b)
        assert res.status_code == 422 and "暂存空间不足" in res.text
        assert (
            api.post(
                "/channel-datasets/imports",
                headers={"Content-Type": "application/zip"},
                content=b"data",
            ).status_code
            == 422
        )
    assert before == fingerprint(db.assets)
    pending = db.begin("import")["id"]
    active = db.begin("solve")["id"]
    db.step(active, "计算中")
    marker = db.staging / "user.txt"
    marker.write_text("keep")
    outside = db.root / "untouched"
    outside.mkdir()
    (db.staging / ("c" * 32)).symlink_to(outside, target_is_directory=True)
    temp = db.staging / "publish-0123456789abcdef0123456789abcdef-1234abcd"
    temp.mkdir()
    new = Store(db.root, db.worker)
    try:
        for id in (pending, active):
            assert new.task(id)["status"] == "failed" and not (db.staging / id).exists()
        assert marker.exists() and outside.is_dir() and not temp.exists()
        assert before == fingerprint(new.assets)
        print(
            "restart: import/solve interrupted, unrelated files preserved. DISK_FULL unchanged:",
            before,
        )
    finally:
        new.executor.shutdown()
        assert api.get(base + "/" + a["id"] + "/1").is_success
