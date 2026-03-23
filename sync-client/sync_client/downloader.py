"""Downloads a single PDF from a presigned S3 URL to a local path."""
import re
from pathlib import Path

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential


@retry(wait=wait_exponential(min=2, max=20), stop=stop_after_attempt(3), reraise=True)
def download_pdf(presigned_url: str, dest_path: Path) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120.0, follow_redirects=True) as client:
        with client.stream("GET", presigned_url) as resp:
            resp.raise_for_status()
            with open(dest_path, "wb") as f:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    f.write(chunk)


def make_local_path(base_dir: Path, topic_name: str, filename: str) -> Path:
    safe_topic = re.sub(r"[^\w\-]", "_", topic_name.lower())
    return base_dir / safe_topic / filename
