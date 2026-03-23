from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure S3 bucket exists on startup
    from app.adapters.storage.s3 import get_storage_adapter
    try:
        get_storage_adapter().ensure_bucket()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("S3 bucket check failed: %s", exc)
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="arXiv Monitor",
        description="Monitor arXiv papers by topic with relevance scoring and local sync.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
