"""Optional CPU science dependencies are isolated from legacy deployments."""

from fastapi import Request
from fastapi.responses import JSONResponse
from uuid import uuid4


def attach(app, root, settings):
    try:
        import scipy  # noqa: F401 - test optional runtime before installing routes
        from .routes import install
    except ModuleNotFoundError as e:
        if e.name not in ("numpy", "scipy", "jsonschema"):
            raise

        @app.get("/channel-identification/capabilities")
        def unavailable():
            return dict(available=False, message="未安装信道辨识依赖")

        return None
    return install(app, root / "identification", settings)


def error(request: Request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "code": "ChannelInvalid",
            "message": str(exc)[:512],
            "request_id": uuid4().hex,
        },
    )
