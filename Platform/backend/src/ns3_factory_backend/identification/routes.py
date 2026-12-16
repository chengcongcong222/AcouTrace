import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from . import error
from .storage import Store, read, Cancelled
from .data import HERE, LIMITS, room, require, preview


class Checked(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def run(request):
            try:
                return await handler(request)
            except (ValueError, OSError, KeyError, TypeError, OverflowError) as exc:
                return error(request, exc)

        return run


def install(app, root, settings):
    db = Store(root, settings.worker_executable)
    router = APIRouter(route_class=Checked)

    @router.get("/channel-identification/capabilities")
    def capabilities():
        return dict(
            available=True,
            revision=getattr(settings, "source_revision", None),
            limits=LIMITS,
            schema="acoutrace.channel_dataset/v1",
        )

    @router.get("/channel-datasets/demo/{name}")
    def demo(name: str):
        require(name in ("green", "bellhop"), "无此示例")
        return FileResponse(
            HERE / "demos" / (name + ".channel.zip"),
            media_type="application/zip",
            filename=name + ".channel.zip",
        )

    @router.get("/channel-datasets/schema")
    def contract():
        return FileResponse(HERE / "contracts/dataset.schema.json")

    @router.post("/channel-datasets/imports", status_code=202)
    async def upload(request: Request):
        require(
            request.headers.get("content-type") == "application/zip", "请上传标准 ZIP"
        )
        t = db.begin("import")
        id = t["id"]
        try:
            n = 0
            with (db.staging / id / "upload.zip").open("xb") as f:
                async with asyncio.timeout(120):
                    async for b in request.stream():
                        n += len(b)
                        require(n <= LIMITS["upload"], "上传文件超限")
                        room(root, len(b))
                        await run_in_threadpool(f.write, b)
            db.executor.submit(db.run, id, db.ingest)
            return t
        except BaseException as exc:
            db.finish(
                id,
                Cancelled("上传中断")
                if type(exc).__name__ in ("CancelledError", "ClientDisconnect")
                else exc,
            )
            raise

    @router.get("/channel-identification/jobs")
    def jobs(dataset_id: str = "", kind: str = "", offset: int = 0, limit: int = 100):
        require(0 <= offset and 1 <= limit <= 500, "分页无效")
        return [
            t
            for t in db.history()
            if (not kind or t["kind"] == kind)
            and (not dataset_id or t.get("dataset_id") == dataset_id)
        ][offset : offset + limit]

    @router.get("/channel-datasets/imports/{id}")
    @router.get("/channel-identification/jobs/{id}")
    def status(id: str):
        return db.task(id)

    @router.post("/channel-datasets/imports/{id}/cancel")
    @router.post("/channel-identification/jobs/{id}/cancel")
    def cancel(id: str):
        return db.cancel(id)

    @router.get("/channel-datasets")
    def datasets(q: str = "", offset: int = 0, limit: int = 100):
        require(0 <= offset and 1 <= limit <= 500, "分页无效")
        items = [read(p) for p in db.datasets.glob("*/record.json")]
        return sorted(
            [i for i in items if q in i["name"] or q in i["source"]],
            key=lambda i: -i["created"],
        )[offset : offset + limit]

    @router.get("/channel-datasets/{id}/{version}")
    def dataset(id: str, version: int):
        _, m, d = db.dataset(id, version)
        return dict(**d, manifest=m)

    @router.get("/channel-datasets/{id}/{version}/preview")
    def signals(id: str, version: int, pair: int = 0, limit: int = 4096):
        return preview(*db.dataset(id, version)[:2], pair, limit)

    from . import solver

    solver.install(router, db)
    from . import assets

    assets.install(router, db)
    app.include_router(router)
    return db
