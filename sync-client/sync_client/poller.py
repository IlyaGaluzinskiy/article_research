"""Polls the /api/v1/sync/manifest endpoint and confirms completed downloads."""
from __future__ import annotations

from dataclasses import dataclass

import httpx


@dataclass
class ManifestItem:
    download_job_id: str
    paper_id: str
    arxiv_id: str
    title: str
    presigned_url: str
    suggested_filename: str
    topic_name: str


class SyncPoller:
    def __init__(self, api_url: str, api_key: str) -> None:
        self._base = api_url.rstrip("/")
        self._headers = {"X-Sync-Api-Key": api_key}

    def fetch_manifest(self) -> list[ManifestItem]:
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(
                f"{self._base}/api/v1/sync/manifest", headers=self._headers
            )
            resp.raise_for_status()
        return [ManifestItem(**item) for item in resp.json()]

    def confirm(self, download_job_id: str, local_path: str) -> None:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self._base}/api/v1/sync/confirm",
                json={"download_job_id": download_job_id, "local_path": local_path},
                headers=self._headers,
            )
            resp.raise_for_status()
