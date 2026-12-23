from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from huntscout.core.config import Settings, get_settings
from huntscout.core.db import assert_rls_enforced, get_engine
from huntscout.core.errors import install_error_handlers
from huntscout.modules.catalog.router import router as catalog_router
from huntscout.modules.compliance.router import router as compliance_router
from huntscout.modules.identity import dev_auth
from huntscout.modules.identity.router import router as identity_router
from huntscout.modules.profitlab.router import router as profitlab_router
from huntscout.modules.providers.router import router as providers_router
from huntscout.modules.research import worker
from huntscout.modules.research.router import router as research_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    assert_rls_enforced(get_engine())
    # Research runs are worked on in this process unless workers are run separately.
    stop = worker.start_inline(get_settings()) if get_settings().worker == "inline" else None
    try:
        yield
    finally:
        if stop is not None:
            stop()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    docs = None if settings.env == "production" else "/docs"
    app = FastAPI(title="Hunt Scout Engine API", lifespan=lifespan, docs_url=docs, redoc_url=None)
    install_error_handlers(app)
    app.include_router(identity_router)
    app.include_router(profitlab_router)
    app.include_router(providers_router)
    app.include_router(catalog_router)
    app.include_router(research_router)
    app.include_router(compliance_router)
    if settings.auth_mode == "dev":
        app.include_router(dev_auth.router)

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready() -> dict[str, str]:
        with get_engine().connect() as conn:
            conn.execute(text("select 1"))
        return {"status": "ok"}

    return app
