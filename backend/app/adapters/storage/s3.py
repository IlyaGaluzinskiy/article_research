"""
Storage adapter — S3 / MinIO backend for PDF storage.
Uses boto3; works identically with AWS S3 and MinIO.
"""
import io
import re
from functools import lru_cache

import boto3
import httpx
from botocore.client import Config

from app.config import get_settings


class StorageAdapter:
    def __init__(self) -> None:
        settings = get_settings()
        self._bucket = settings.s3_bucket
        self._expiry = settings.s3_presigned_expiry
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4"),
        )
        # Client for presigning: use external URL so sync client (on host) can resolve the hostname.
        # When backend runs in Docker with S3_ENDPOINT_URL=http://minio:9000, presigned URLs would
        # contain "minio" which the host cannot resolve. S3_EXTERNAL_ENDPOINT_URL=http://localhost:9000
        # fixes this.
        presign_endpoint = settings.s3_external_endpoint_url or settings.s3_endpoint_url
        self._presign_client = boto3.client(
            "s3",
            endpoint_url=presign_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4"),
        )

    def _safe_key(self, raw: str) -> str:
        return re.sub(r"[^\w\-./]", "_", raw)

    def upload_pdf(self, arxiv_id: str, topic_name: str, pdf_url: str) -> str:
        """
        Download a PDF from arXiv and upload it to S3/MinIO.
        Returns the S3 key.
        """
        safe_topic = self._safe_key(topic_name.lower().replace(" ", "_"))
        safe_id = self._safe_key(arxiv_id)
        s3_key = f"papers/{safe_topic}/{safe_id}.pdf"

        # Stream download from arXiv
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            resp = client.get(pdf_url)
            resp.raise_for_status()
            pdf_bytes = resp.content

        self._client.put_object(
            Bucket=self._bucket,
            Key=s3_key,
            Body=io.BytesIO(pdf_bytes),
            ContentType="application/pdf",
        )
        return s3_key

    def generate_presigned_url(self, s3_key: str) -> str:
        """Generate a presigned GET URL valid for `expiry` seconds.
        Uses presign client (external endpoint) so URLs are reachable from sync client on host.
        """
        return self._presign_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": s3_key},
            ExpiresIn=self._expiry,
        )

    def ensure_bucket(self) -> None:
        """Create bucket if it doesn't exist (idempotent)."""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except Exception:
            self._client.create_bucket(Bucket=self._bucket)


@lru_cache(maxsize=1)
def get_storage_adapter() -> StorageAdapter:
    return StorageAdapter()
