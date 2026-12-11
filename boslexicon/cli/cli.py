from __future__ import annotations

import json
import os
import sys
from importlib.metadata import Distribution
from pathlib import Path

import click
from rich.table import Table

import boslexicon

from ..reconcile.lock import LockHeld, acquire
from ..reconcile.resolve import (
    FLAGS,
    default_data_file,
    default_state_dir,
    run_resolve,
)
from ..services.bt_parser import BTEntryParser
from ..services.entry_backfill import EntryBackfill
from ..settings import Settings
from .review_app import run_review
from .utils import console, print_error, print_info


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
@click.option("--quiet", "-q", is_flag=True, help="Suppress all output except errors")
@click.option(
    "--config-file", type=click.Path(exists=True), help="Custom configuration file path"
)
@click.option(
    "--output",
    type=click.Choice(["json", "table", "text"]),
    default="table",
    help="Output format",
)
@click.pass_context
def cli(
    ctx: click.Context, verbose: bool, quiet: bool, config_file: str | None, output: str
):
    """
    boslexicon command line interface.
    """  # noqa: D403
    # Ensure context object exists
    ctx.ensure_object(dict)

    # Store global options in context
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet
    ctx.obj["output"] = output
    ctx.obj["config_file"] = config_file

    if config_file:
        # This will be picked up by the Settings class's settings_customise_sources method
        os.environ["BOSLEXICON_CONFIG_FILE"] = config_file

    # Load settings
    try:
        settings = Settings()
        ctx.obj["settings"] = settings
    except Exception as e:  # noqa: BLE001
        print_error(f"Failed to load configuration: {e}")
        sys.exit(1)

    # Configure console based on quiet mode
    if quiet:
        console.quiet = True


@cli.command(name="version", help="Print some version info.")
def version() -> None:
    """
    Print the some version info of this package,
    """
    table = Table(title="boslexicon Version Info")
    table.add_column("Package", justify="left", style="cyan", no_wrap=True)
    table.add_column("Version", justify="left", style="yellow", no_wrap=True)

    table.add_row("boslexicon", str(boslexicon.__version__))
    table.add_row("click", str(Distribution.from_name("click").version))
    table.add_row("rich", str(Distribution.from_name("rich").version))
    table.add_row("pydantic", str(Distribution.from_name("pydantic").version))

    console.print(table)

@cli.command("settings")
@click.pass_context
def show_settings(ctx: click.Context):
    """
    Settings-related commands.
    """
    output_format = ctx.obj.get("output", "table")
    verbose = ctx.obj.get("verbose", False)
    settings = ctx.obj.get("settings")

    if output_format == "json":
        click.echo(json.dumps(settings.model_dump()))
    elif output_format == "table":
        table = Table(
            title="Settings", show_header=True, header_style="bold magenta"
        )
        table.add_column("Setting Name", style="cyan")
        table.add_column("Value", style="green")

        for setting_name, setting_value in settings.model_dump().items():
            table.add_row(setting_name, str(setting_value))

        console.print(table)
    else:  # text format
        for setting_name, setting_value in settings.model_dump().items():
            click.echo(f"{setting_name}: {setting_value}")
            click.echo()

    if verbose:
        print_info(f"Found {len(settings.model_dump())} settings")


@cli.group()
@click.option(
    "--user-agent",
    default=None,
    help="Override the bosworth_toller_user_agent setting for this invocation.",
)
@click.option(
    "--wait",
    "wait_seconds",
    type=float,
    default=None,
    help="Override the bosworth_toller_wait_seconds setting for this invocation.",
)
@click.option(
    "--cache-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="Override the bosworth_toller_cache_dir setting for this invocation.",
)
@click.pass_context
def reconcile(
    ctx: click.Context,
    user_agent: str | None,
    wait_seconds: float | None,
    cache_dir: Path | None,
) -> None:
    """
    Resolve or review OCR flags in ``data/oe_bt.txt`` against
    bosworthtoller.com.
    """
    ctx.ensure_object(dict)
    settings = ctx.obj.get("settings")
    if settings is None:
        settings = Settings()
        ctx.obj["settings"] = settings

    ctx.obj["user_agent"] = (
        user_agent if user_agent is not None else settings.bosworth_toller_user_agent
    )
    ctx.obj["wait_seconds"] = (
        wait_seconds
        if wait_seconds is not None
        else float(settings.bosworth_toller_wait_seconds)
    )
    ctx.obj["cache_dir"] = (
        cache_dir if cache_dir is not None else settings.bosworth_toller_cache_dir
    )


@reconcile.command("resolve")
@click.argument("flag", type=click.Choice(FLAGS))
@click.option(
    "--data-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=str(default_data_file()),
    show_default=True,
    help="The dictionary text file to walk and, on an agreement, edit.",
)
@click.option(
    "--state-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=str(default_state_dir()),
    show_default=True,
    help="Where ledger.json, run.json, and reconcile.lock live.",
)
@click.pass_context
def resolve(
    ctx: click.Context,
    flag: str,
    data_file: Path,
    state_dir: Path,
) -> None:
    """
    Walk every instance of FLAG in ``data/oe_bt.txt``, writing a gap
    only when bosworthtoller.com's copies agree, and recording every
    other case in the manual-fix ledger.
    """
    try:
        outcome = run_resolve(
            flag,
            data_file=data_file,
            state_dir=state_dir,
            cache_dir=ctx.obj["cache_dir"],
            wait_seconds=ctx.obj["wait_seconds"],
            user_agent=ctx.obj["user_agent"],
        )
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)

    if outcome.exited:
        sys.exit(1)


@reconcile.command("review")
@click.argument("flag", type=click.Choice(FLAGS))
@click.option(
    "--data-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=str(default_data_file()),
    show_default=True,
    help="The dictionary text file a save edits.",
)
@click.option(
    "--state-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=str(default_state_dir()),
    show_default=True,
    help="Where ledger.json, run.json, and reconcile.lock live.",
)
@click.pass_context
def review(
    ctx: click.Context,
    flag: str,
    data_file: Path,
    state_dir: Path,
) -> None:
    """
    Open the two-pane review screen over FLAG's manual-fix ledger rows.
    Edits a snippet of each line beside the parsed bosworthtoller.com
    entry. Fetches only when you press F5.
    """
    try:
        run_review(
            flag,
            data_file=data_file,
            state_dir=state_dir,
            cache_dir=ctx.obj["cache_dir"],
            wait_seconds=ctx.obj["wait_seconds"],
            user_agent=ctx.obj["user_agent"],
        )
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)


@reconcile.command("link-entries")
@click.argument("flag", type=click.Choice(FLAGS))
@click.option(
    "--state-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=str(default_state_dir()),
    show_default=True,
    help="Where ledger.json, run.json, and reconcile.lock live.",
)
@click.pass_context
def link_entries(
    ctx: click.Context,
    flag: str,
    state_dir: Path,
) -> None:
    """
    Fill in the entry ids of FLAG's ledger rows that have none, from the
    cached entry pages. Never opens the network.

    \f

    Args:
        ctx: The click context; its ``cache_dir`` names the page cache.
        flag: The flag whose ledger rows to link.
        state_dir: Where ``ledger.json`` and ``reconcile.lock`` live.

    Side Effects:
        Takes the reconcile lock, may rewrite ``ledger.json``, and prints
        one summary line.

    """  # noqa: D301 - click cuts the help at a real form feed, not at r"\f"
    backfill = EntryBackfill(
        BTEntryParser(), cache_dir=ctx.obj["cache_dir"], state_dir=state_dir
    )
    try:
        with acquire(state_dir):
            total = backfill.unlinked(flag)
            result = backfill.run(flag)
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)
    summary = f"linked {result.linked} of {total} rows"
    if result.unreadable:
        summary += f" ({result.unreadable} unreadable cached pages skipped)"
    console.print(summary)
