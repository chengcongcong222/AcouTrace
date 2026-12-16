"""Exercise actual publication on a disposable copy; no service or live repo writes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

from ns3_factory_backend.identification import assets
from ns3_factory_backend.identification.storage import Store, read

worker = Path(os.environ["PLATFORM_SIM_WORKER_PATH"])


def hashes(folder):
    return {p.relative_to(folder): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def child(loc, timing):
    root = Path(loc)
    assert (root.parent / ".disposable").is_file()
    db = Store(root, worker)
    asset = next(read(p) for p in db.assets.glob("*/2/manifest.json"))
    job = asset["job_id"]
    r = assets.candidate(db, job)[0]
    req = dict(job_id=job, report_sha256=assets.sha(assets.encode(r)),
               capability=r["usage"]["capability"], name=asset["name"])
    rename = Path.rename

    def cut(p, dest):
        if p.parent != db.staging or not p.name.startswith("publish-"):
            return rename(p, dest)
        if timing == "after":
            rename(p, dest)
        os._exit(73)

    with patch.object(Path, "rename", cut):
        assets.publish(db, req)
    raise AssertionError("publication fault point missed")


def main():
    path = Path(os.environ["G6_HOME"])
    assert (path / ".channel-rc").is_file()
    for timing in ("before", "after"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "identification"
            (root.parent / ".disposable").touch()
            shutil.copytree(path / "workspace/identification", root)
            before = hashes(root / "assets")
            res = subprocess.run([sys.executable, __file__, str(root), timing], timeout=30)
            assert res.returncode == 73
            db = Store(root, worker)
            after = hashes(db.assets)
            assert before.items() <= after.items() and not list(db.staging.iterdir())
            versions = []
            for p in db.assets.glob("*/*/manifest.json"):
                asset = read(p)
                assets.checked(db, asset["asset_id"], asset["version"])
                versions.append(asset["version"])
            assert len(versions) == 3 + (timing == "after")
            print(json.dumps(dict(crash=timing, child_exit=res.returncode,
                                  original_files_identical=len(before),
                                  versions_checked=sorted(versions), staging_empty=True)))
            db.executor.shutdown()


if __name__ == "__main__":
    main() if len(sys.argv) == 1 else child(*sys.argv[1:])
