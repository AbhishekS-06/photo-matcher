"""Command-line interface. Everything here is read-only."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn
from rich.table import Table

from .icloud import DEFAULT_LIBRARY, scan_library
from .summary import Bucket, human_bytes, summarize

app = typer.Typer(help="Match iCloud Photos against Google Photos (read-only).", no_args_is_help=True)
icloud_app = typer.Typer(help="Inspect the local iCloud Photos library.", no_args_is_help=True)
app.add_typer(icloud_app, name="icloud")

console = Console()


@icloud_app.command("summary")
def icloud_summary(
    library: Path = typer.Option(DEFAULT_LIBRARY, "--library", "-l", help="Path to the .photoslibrary bundle."),
    include_hidden: bool = typer.Option(True, help="Include assets in the Hidden album."),
) -> None:
    """Print counts and sizes for the Photos library: photos vs videos, local vs cloud-only."""
    try:
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Reading Photos library…", total=None)

            def on_progress(done: int, total: int) -> None:
                progress.update(task, completed=done, total=total)

            assets = scan_library(library, include_hidden=include_hidden, on_progress=on_progress)
    except FileNotFoundError as e:
        console.print(f"[red]{e}[/red]")
        console.print("Pass --library, and make sure your terminal has Full Disk Access.")
        raise typer.Exit(1)

    s = summarize(assets)

    table = Table(title=f"iCloud Photos library — {library.name}")
    table.add_column("")
    table.add_column("Count", justify="right")
    table.add_column("Size", justify="right")
    table.add_column("Size unknown", justify="right")
    table.add_column("Downloaded", justify="right")

    def row(label: str, b: Bucket, style: str | None = None) -> None:
        table.add_row(
            label, f"{b.count:,}", human_bytes(b.known_bytes), f"{b.unknown_size:,}", f"{b.local:,}", style=style
        )

    row("Photos", s.photos)
    row("Videos", s.videos)
    table.add_section()
    row("Total", s.total, style="bold")
    console.print(table)

    hours = s.video_seconds / 3600
    console.print(
        f"Live Photos: {s.live_photos:,}   Screenshots: {s.screenshots:,}   "
        f"Burst frames: {s.burst_frames:,}   Video length: {hours:.1f} h"
    )
    if s.total.unknown_size:
        console.print(
            f"[yellow]{s.total.unknown_size:,} assets have no recorded size (usually cloud-only originals "
            f"under 'Optimize Mac Storage'), so the size total is a lower bound.[/yellow]"
        )


if __name__ == "__main__":
    app()
