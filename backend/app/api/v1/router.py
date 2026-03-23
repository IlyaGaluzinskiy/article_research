from fastapi import APIRouter

from app.api.v1 import audit, downloads, papers, reviews, sync, topics

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(topics.router)
api_router.include_router(papers.router)
api_router.include_router(reviews.router)
api_router.include_router(downloads.router)
api_router.include_router(sync.router)
api_router.include_router(audit.router)
