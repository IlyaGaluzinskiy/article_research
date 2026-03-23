"""
arXiv Sync Client — downloads approved papers to a local folder.

Usage:
    arxiv-sync run --api-url http://localhost:8000 --api-key sync-api-key-change-me
    arxiv-sync run --once          # single pass, then exit
    arxiv-sync run --interval 300  # poll every 5 minutes (default)
"""
from __future__ import annotations

import time
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from sync_client.downloader import download_pdf, make_local_path
from sync_client.poller import SyncPoller

app = typer.Typer(help="arXiv Sync Client — downloads approved PDFs to your local machine.")
console = Console()


@app.command()
def run(
    api_url: str = typer.Option(
        "http://localhost:8000",
        envvar="ARXIV_SYNC_API_URL",
        help="Base URL of the arXiv Monitor API.",
    ),
    api_key: str = typer.Option(
        ...,
        envvar="ARXIV_SYNC_API_KEY",
        help="Sync API key (SYNC_API_KEY on the server).",
    ),
    output_dir: Path = typer.Option(
        Path.home() / "Documents/Learning/articles",
        envvar="ARXIV_SYNC_OUTPUT_DIR",
        help="Directory where PDFs are saved.",
    ),
    interval: int = typer.Option(
        300,
        help="Polling interval in seconds.",
    ),
    once: bool = typer.Option(
        False,
        "--once",
        help="Run a single pass and exit.",
    ),
) -> None:
    poller = SyncPoller(api_url=api_url, api_key=api_key)
    output_dir = output_dir.expanduser().resolve()

    console.print(f"[bold green]arXiv Sync[/] → [cyan]{api_url}[/]")
    console.print(f"Output dir: [cyan]{output_dir}[/]")

    while True:
        _run_pass(poller, output_dir)
        if once:
            break
        console.print(f"[dim]Sleeping {interval}s…[/]")
        time.sleep(interval)


def _run_pass(poller: SyncPoller, output_dir: Path) -> None:
    try:
        items = poller.fetch_manifest()
        console.print(f"[green]Found {len(items)} items to download[/]")
    except Exception as exc:
        console.print(f"[red]Manifest fetch failed:[/] {exc}")
        return

    if not items:
        console.print("[dim]Nothing to download.[/]")
        return

    table = Table(title=f"Downloading {len(items)} paper(s)")
    table.add_column("arXiv ID")
    table.add_column("Topic")
    table.add_column("Status")

    for item in items:
        dest = make_local_path(output_dir, item.topic_name, item.suggested_filename)
        try:
            if dest.exists():
                # Already on disk — just confirm
                poller.confirm(item.download_job_id, str(dest))
                table.add_row(item.arxiv_id, item.topic_name, "[yellow]already exists[/]")
                continue

            download_pdf(item.presigned_url, dest)
            poller.confirm(item.download_job_id, str(dest))
            table.add_row(item.arxiv_id, item.topic_name, "[green]✓ saved[/]")
        except Exception as exc:
            table.add_row(item.arxiv_id, item.topic_name, f"[red]✗ {exc}[/]")

    console.print(table)


@app.command()
def status(
    api_url: str = typer.Option("http://localhost:8000", envvar="ARXIV_SYNC_API_URL"),
    api_key: str = typer.Option(..., envvar="ARXIV_SYNC_API_KEY"),
) -> None:
    """Show items currently in the manifest (ready to download)."""
    poller = SyncPoller(api_url=api_url, api_key=api_key)
    try:
        items = poller.fetch_manifest()
    except Exception as exc:
        console.print(f"[red]Error:[/] {exc}")
        raise typer.Exit(1)

    if not items:
        console.print("[dim]No items pending.[/]")
        return

    table = Table(title="Pending downloads")
    table.add_column("Job ID")
    table.add_column("arXiv ID")
    table.add_column("Topic")
    table.add_column("Filename")
    for item in items:
        table.add_row(
            item.download_job_id[:8] + "…",
            item.arxiv_id,
            item.topic_name,
            item.suggested_filename,
        )
    console.print(table)


if __name__ == "__main__":
    app()
