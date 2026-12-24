"""Command-line interface. Everything here is read-only."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import typer
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn
from rich.table import Table

from .icloud import DEFAULT_LIBRARY, scan_library
from .matching import match
from .models import MediaAsset
from .summary import Bucket, LibrarySummary, human_bytes, summarize
from .takeout.scanner import scan_takeout

app = typer.Typer(help="Match iCloud Photos against Google Photos (read-only).", no_args_is_help=True)
icloud_app = typer.Typer(help="Inspect the local iCloud Photos library.", no_args_is_help=True)
app.add_typer(icloud_app, name="icloud")
takeout_app = typer.Typer(help="Inspect a Google Takeout export.", no_args_is_help=True)
app.add_typer(takeout_app, name="takeout")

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
    print_summary_table(f"iCloud Photos library — {library.name}", s, show_downloaded=True)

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


@takeout_app.command("summary")
def takeout_summary(
    folder: Path = typer.Argument(..., help="Folder containing the takeout-*.zip files."),
) -> None:
    """Print counts and sizes for a Google Takeout export, read straight from the zips."""
    try:
        with console.status("Reading Takeout zips…"):
            assets, skipped = scan_takeout(folder)
    except FileNotFoundError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)

    s = summarize(assets)
    print_summary_table(f"Google Takeout — {folder.name}", s, show_downloaded=False)
    no_date = sum(a.date_taken is None for a in assets)
    console.print(
        f"Live Photos: {s.live_photos:,}   No date taken: {no_date:,}   Skipped (not photo/video): {len(skipped):,}"
    )


@app.command("match")
def match_cmd(
    takeout: Path = typer.Argument(..., help="Folder containing the takeout-*.zip files."),
    library: Path = typer.Option(DEFAULT_LIBRARY, "--library", "-l", help="Path to the .photoslibrary bundle."),
) -> None:
    """Match iCloud against Google: what's in both, iCloud only, Google only."""
    try:
        with console.status("Reading iCloud library…"):
            icloud = scan_library(library)
        with console.status("Reading Takeout zips…"):
            google, _ = scan_takeout(takeout)
    except FileNotFoundError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)

    r = match(icloud, google)

    def gb(items: list[MediaAsset]) -> str:
        return human_bytes(sum(a.total_size_bytes or 0 for a in items))

    table = Table(title="iCloud ↔ Google Photos")
    table.add_column("")
    table.add_column("Items", justify="right")
    table.add_column("Size", justify="right")
    table.add_row("In both", f"{len(r.matches):,}", gb([m.icloud for m in r.matches]))
    table.add_row("iCloud only", f"{len(r.icloud_only):,}", gb(r.icloud_only), style="bold yellow")
    table.add_row("Google only", f"{len(r.google_only):,}", gb(r.google_only))
    console.print(table)

    conf = Counter(m.confidence for m in r.matches)
    console.print(f"Match confidence: high {conf['high']:,}   medium {conf['medium']:,}   low {conf['low']:,}")
    console.print("[yellow]iCloud only = not backed up in Google Photos.[/yellow] Sizes use iCloud's recorded sizes.")


def print_summary_table(title: str, s: LibrarySummary, *, show_downloaded: bool) -> None:
    table = Table(title=title)
    table.add_column("")
    for col in ("Count", "Size", "Size unknown") + (("Downloaded",) if show_downloaded else ()):
        table.add_column(col, justify="right")

    def row(label: str, b: Bucket, style: str | None = None) -> None:
        cells = [f"{b.count:,}", human_bytes(b.known_bytes), f"{b.unknown_size:,}"]
        table.add_row(label, *cells, *([f"{b.local:,}"] if show_downloaded else []), style=style)

    row("Photos", s.photos)
    row("Videos", s.videos)
    table.add_section()
    row("Total", s.total, style="bold")
    console.print(table)


if __name__ == "__main__":
    app()
