"""Single FastAPI owner, bounded FIFO executor and atomic immutable artifacts."""

import os, re, shutil, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from .data import LIMITS, encode, parse, require, room, sha, unpack, validate


def key(s):
    require(isinstance(s, str) and re.fullmatch("[a-z0-9-]{1,80}", s), "资源编号无效")
    return s


def write(p, x):
    tmp = p.with_suffix(".partial")
    with tmp.open("wb") as f:
        f.write(encode(x))
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(p)


def read(p):
    require(p.is_file(), "记录不存在")
    return parse(p.read_bytes())


def now():
    return time.time()


class Cancelled(Exception):
    pass


class Store:
    def __init__(self, root, worker):
        self.root = root
        self.worker = worker
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(1, thread_name_prefix="identify")
        self.active = set()
        self.cancelled = set()
        self.staging = root / "staging"
        self.tasks = root / "tasks"
        self.datasets = root / "datasets"
        self.assets = root / "assets"
        for f in [self.tasks, self.staging, self.datasets, self.assets]:
            f.mkdir(parents=True, exist_ok=True)
        for t in self.history():
            if t["status"] in ("queued", "running"):
                self.update(t["id"], status="failed", error="服务重启，任务中断")
        for p in self.staging.iterdir():
            if (
                re.fullmatch(
                    "(?:[0-9a-f]{32}|publish-[0-9a-f]{32}-[a-z0-9_]{8})", p.name
                )
                and p.is_dir()
                and not p.is_symlink()
            ):
                shutil.rmtree(p)

    def history(self):
        return sorted(
            [read(p) for p in self.tasks.glob("*.json")],
            key=lambda t: t["started"],
            reverse=True,
        )

    def task(self, id):
        return read(self.tasks / (key(id) + ".json"))

    def update(self, id, **kw):
        with self.lock:
            t = self.task(id)
            if t["status"] in ("completed", "failed", "cancelled"):
                return t
            t.update(kw, updated=now())
            if "stage" in kw and (not t["log"] or t["log"][-1][1] != kw["stage"]):
                t["log"].append([now(), kw["stage"]])
            write(self.tasks / (id + ".json"), t)
            return t

    def begin(self, kind, **kw):
        with self.lock:
            require(len(self.active) < LIMITS["queue"], "队列已满，请稍后重试")
            room(self.root, 1 << 20)
            id = uuid.uuid4().hex
            t = dict(
                id=id,
                kind=kind,
                started=now(),
                status="queued",
                stage="等待处理",
                log=[],
                **kw,
            )
            write(self.tasks / (id + ".json"), t)
            (self.staging / id).mkdir()
            self.active.add(id)
            return t

    def cancel(self, id):
        with self.lock:
            t = self.task(id)
            if id in self.active and t["status"] in ("queued", "running"):
                self.cancelled.add(id)
                return self.update(id, stage="取消中")
            return t

    def step(self, id, stage=None):
        if id in self.cancelled:
            raise Cancelled("已取消")
        if stage:
            self.update(id, status="running", stage=stage)

    def finish(self, id, exc=None):
        with self.lock:
            shutil.rmtree(self.staging / id, ignore_errors=True)
            self.active.discard(id)
            self.cancelled.discard(id)
            if exc is not None:
                self.update(
                    id,
                    status="cancelled" if isinstance(exc, Cancelled) else "failed",
                    error=str(exc)[:512] or type(exc).__name__,
                )

    def run(self, id, work):
        error = None
        try:
            start = time.monotonic()

            def step(s=None):
                require(time.monotonic() - start < LIMITS["timeout_s"], "任务超时")
                self.step(id, s)

            step("准备数据")
            folder = self.staging / id
            commit = work(folder, step)
            with self.lock:
                step()
                result = commit()
                self.update(id, stage="完成", status="completed", result=result)
        except Exception as e:
            error = e
        finally:
            self.finish(id, error)

    def dataset(self, id, version=1):
        p = self.datasets / key(id)
        item = read(p / "record.json")
        raw = (p / "manifest.json").read_bytes()
        require(
            item["id"] == id == "ds-" + sha(raw)
            and item["manifest_sha256"] == sha(raw)
            and version == item["version"] == 1,
            "数据集身份不一致",
        )
        m = parse(raw)
        validate("dataset", m)
        return p, m, item

    def ingest(self, folder, step):
        m, digest = unpack(folder / "upload.zip", folder, step)
        identity = sha(encode(m))
        item = dict(
            id="ds-" + identity,
            version=1,
            manifest_sha256=identity,
            name=m["name"],
            source=m["source"]["kind"],
            created=now(),
        )

        def commit():
            dst = self.datasets / item["id"]
            reused = dst.exists()
            if reused:
                self.dataset(item["id"])
            else:
                # Hard-link byte-identical files without conflating two manifests.
                from .data import records

                existing = {
                    s["file"]["sha256"]: p.parent / s["file"]["path"]
                    for p in self.datasets.glob("*/manifest.json")
                    for s in records(read(p))
                }
                for s in records(m):
                    info = s["file"]
                    src = existing.get(info["sha256"])
                    if src and sha(src.read_bytes()) == info["sha256"]:
                        dest = folder / info["path"]
                        dest.unlink()
                        os.link(src, dest)
                write(folder / "record.json", item)
                folder.rename(dst)
            return dict(dataset_id=item["id"], archive_sha256=digest, reused=reused)

        return commit
