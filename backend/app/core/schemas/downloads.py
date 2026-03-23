import uuid
from datetime import datetime

from pydantic import BaseModel


class DownloadJobOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    paper_id: uuid.UUID
    status: str
    s3_key: str | None
    local_path: str | None
    error: str | None
    requested_at: datetime
    completed_at: datetime | None


class SyncManifestItem(BaseModel):
    download_job_id: uuid.UUID
    paper_id: uuid.UUID
    arxiv_id: str
    title: str
    presigned_url: str
    suggested_filename: str
    topic_name: str


class SyncConfirmRequest(BaseModel):
    download_job_id: uuid.UUID
    local_path: str
