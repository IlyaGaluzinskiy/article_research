"""
ARQ worker entry point.
Run with: python -m app.queue.worker
"""
import logging

from arq import run_worker
from arq.connections import RedisSettings

from app.config import get_settings
from app.queue.jobs.download import fetch_and_upload_pdf
from app.queue.jobs.ingest import ingest_topic
from app.queue.jobs.score import embed_paper, score_paper

logger = logging.getLogger(__name__)


async def startup(ctx: dict) -> None:
    logger.info("ARQ worker starting up")


async def shutdown(ctx: dict) -> None:
    logger.info("ARQ worker shutting down")


def _make_redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url)


class WorkerSettings:
    functions = [ingest_topic, embed_paper, score_paper, fetch_and_upload_pdf]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = _make_redis_settings()
    max_jobs = 10
    job_timeout = 600  # 10 minutes max per job


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_worker(WorkerSettings)  # type: ignore[arg-type]
