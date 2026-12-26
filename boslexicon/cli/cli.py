from __future__ import annotations

import json
import os
import sys
from importlib.metadata import Distribution
from pathlib import Path
from typing import TYPE_CHECKING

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
from ..services.abbreviation_index import LexiconDataError
from ..services.entry_backfill import EntryBackfill
from ..services.entry_split_run import EntrySplitRun
from ..services.entry_splitter import EntrySplitter, read_accepted
from ..services.l_stroke import LStrokeRestorer
from ..services.l_stroke_run import LStrokeRun
from ..services.lexicon_resources import LexiconResources
from ..services.thorn_fix import ThornFixer, read_thorn_rows
from ..services.thorn_fix_run import ThornFixRun
from ..settings import Settings
from .review_app import run_review
from .utils import console, print_error, print_info

if TYPE_CHECKING:
    from ..services.bt_parser import BTEntryParser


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
    "--abbreviations-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=None,
    help="Override the abbreviations_file setting for this invocation.",
)
@click.option(
    "--languages-file",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Override the abbreviation_languages_file setting for this invocation.",
)
@click.pass_context
def abbreviations(
    ctx: click.Context,
    abbreviations_file: Path | None,
    languages_file: Path | None,
) -> None:
    """
    Look up Bosworth-Toller's abbreviations.

    \f

    Args:
        ctx: The click context; gains ``lexicon``, the services to use.
        abbreviations_file: Overrides the abbreviations list setting.
        languages_file: Overrides the language-overrides setting.

    """  # noqa: D301 - click cuts the help at a real form feed, not at r"\f"
    ctx.ensure_object(dict)
    settings = ctx.obj.get("settings") or Settings()
    ctx.obj["lexicon"] = LexiconResources(
        settings,
        abbreviations_file=abbreviations_file,
        languages_file=languages_file,
    )


@abbreviations.command("expand")
@click.argument("abbreviation")
@click.pass_context
def expand(ctx: click.Context, abbreviation: str) -> None:
    """
    Print every record ABBREVIATION names, with the language of the work
    it cites, as JSON.

    \f

    Args:
        ctx: The click context; its ``lexicon`` builds the services.
        abbreviation: The abbreviation, in any printed variant.

    Side Effects:
        Prints JSON to stdout and any override warnings to stderr; prints
        an error to stderr and exits 1 when nothing matches or a data file
        is malformed.

    """  # noqa: D301 - click cuts the help at a real form feed, not at r"\f"
    lexicon: LexiconResources = ctx.obj["lexicon"]
    try:
        records = lexicon.abbreviations.lookup(abbreviation)
        classifier = lexicon.source_languages
    except LexiconDataError as exc:
        raise click.ClickException(str(exc)) from exc
    for warning in classifier.warnings:
        click.echo(f"warning: {warning}", err=True)
    if not records:
        click.echo(f"no abbreviation matches {abbreviation!r}", err=True)
        sys.exit(1)
    out = []
    for record in records:
        verdict = classifier.verdict(record)
        out.append(
            {
                "heading": record.heading,
                "spellings": list(record.spellings),
                "text": record.text,
                "described_language": verdict.language.value,
                "language_evidence": list(verdict.evidence),
                "resolved_via": verdict.resolved_via,
                "confidence": verdict.confidence,
            }
        )
    click.echo(
        json.dumps({"matches": len(out), "records": out}, ensure_ascii=False, indent=2)
    )


def _entry_parser(ctx: click.Context, data_file: Path) -> BTEntryParser:
    """
    Build the entry parser from the settings, as a clean error when a lexicon
    data file is malformed.

    Args:
        ctx: The click context; its ``settings`` locate the data files.
        data_file: The dictionary text file of the ``ge-`` stems.

    Raises:
        click.ClickException: A lexicon data file is missing or malformed.

    Returns:
        The parser.

    """
    try:
        return LexiconResources(ctx.obj["settings"]).entry_parser(data_file)
    except LexiconDataError as exc:
        raise click.ClickException(str(exc)) from exc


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
            parser=_entry_parser(ctx, data_file),
        )
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)


@reconcile.command("split-entries")
@click.option(
    "--data-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=str(default_data_file()),
    show_default=True,
    help="The dictionary text file to split.",
)
@click.option(
    "--state-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=str(default_state_dir()),
    show_default=True,
    help="Where ledger.json, run.json, and reconcile.lock live.",
)
@click.option(
    "--dry-run", is_flag=True, help="Report what would change; write nothing."
)
@click.option(
    "--include-review",
    is_flag=True,
    help="Also split the boundaries that have no join colon or entry cue.",
)
@click.option(
    "--review-file",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Write the boundaries left unsplit to this tab-separated file.",
)
@click.option(
    "--apply-review-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=None,
    help="Also split the boundaries listed in this edited --review-file.",
)
def split_entries(  # noqa: PLR0913, PLR0917
    data_file: Path,
    state_dir: Path,
    dry_run: bool,
    include_review: bool,
    review_file: Path | None,
    apply_review_file: Path | None,
) -> None:
    """
    Split lines that hold several Addenda entries into one entry per
    line, in key order, and re-key the ledger rows on them.

    \f

    Args:
        data_file: The dictionary text file to split.
        state_dir: Where ``ledger.json`` and ``reconcile.lock`` live.
        dry_run: Report only.
        include_review: Apply the boundaries that are left for review.
        review_file: Where to write the boundaries left unsplit.
        apply_review_file: An edited review file whose boundaries are split.

    Side Effects:
        Takes the reconcile lock, rewrites ``ledger.json`` and the data
        file unless `dry_run`, and prints one summary line.

    """  # noqa: D301 - click cuts the help at a real form feed, not at r"\f"
    accepted = read_accepted(apply_review_file) if apply_review_file else frozenset()
    run = EntrySplitRun(
        EntrySplitter(include_review=include_review, accepted=accepted),
        data_file=data_file,
        state_dir=state_dir,
    )
    try:
        with acquire(state_dir):
            report = run.run(dry_run=dry_run)
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)
    if review_file is not None:
        review_file.write_text(
            "".join(
                f"{r.line_number}\t{r.key}\t{r.headword}\t{r.occurrence}\t"
                f"{r.context!r}\n"
                for r in report.review
            ),
            encoding="utf-8",
        )
    verb = "would split" if dry_run else "split"
    summary = (
        f"{verb} {report.split_lines} lines, adding {report.new_entries} entries; "
        f"{len(report.review)} boundaries left for review"
    )
    if report.dropped_rows:
        summary += f"; dropped {report.dropped_rows} ledger rows"
    console.print(summary)
    if report.unmatched:
        shown = ", ".join(f"{a.key}/{a.headword}" for a in report.unmatched[:10])
        console.print(
            f"{len(report.unmatched)} rows of the review file matched no boundary "
            f"(already split, or a stale file?): {shown}",
            markup=False,
        )


@reconcile.command("restore-l-stroke")
@click.option(
    "--data-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=str(default_data_file()),
    show_default=True,
    help="The dictionary text file to restore.",
)
@click.option(
    "--state-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=str(default_state_dir()),
    show_default=True,
    help="Where ledger.json, run.json, and reconcile.lock live.",
)
@click.option(
    "--dry-run", is_flag=True, help="Report what would change; write nothing."
)
@click.option(
    "--changes-file",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Write every restored word, with its context, to this tab-separated file.",
)
def restore_l_stroke(
    data_file: Path, state_dir: Path, dry_run: bool, changes_file: Path | None
) -> None:
    """
    Restore the abbreviation ł where OCR read it as a one-letter ``l`` between
    two words, and re-key the ledger rows on the changed lines.

    \f

    Args:
        data_file: The dictionary text file to restore.
        state_dir: Where ``ledger.json`` and ``reconcile.lock`` live.
        dry_run: Report only.
        changes_file: Where to write each restored word.

    Side Effects:
        Takes the reconcile lock, rewrites ``ledger.json`` and the data
        file unless `dry_run`, and prints one summary line.

    """  # noqa: D301 - click cuts the help at a real form feed, not at r"\f"
    run = LStrokeRun(LStrokeRestorer(), data_file=data_file, state_dir=state_dir)
    try:
        with acquire(state_dir):
            report = run.run(dry_run=dry_run)
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)
    if changes_file is not None:
        changes_file.write_text(
            "".join(
                f"{c.line_number}\t{c.key}\t{c.context!r}\n" for c in report.changes
            ),
            encoding="utf-8",
        )
    summary = (
        f"{'would restore' if dry_run else 'restored'} ł on "
        f"{report.changed_lines} lines ({report.restored} words)"
    )
    if not dry_run:
        summary += f"; {report.rows_rekeyed} ledger rows re-keyed"
    console.print(summary)


@reconcile.command("fix-thorn")
@click.option(
    "--data-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=str(default_data_file()),
    show_default=True,
    help="The dictionary text file to correct.",
)
@click.option(
    "--state-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=str(default_state_dir()),
    show_default=True,
    help="Where ledger.json, run.json, and reconcile.lock live.",
)
@click.option(
    "--dry-run", is_flag=True, help="Report what would change; write nothing."
)
@click.option(
    "--apply-review-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="The reviewed thorn report (bin/thorn_report.py) whose rows to apply.",
)
def fix_thorn(
    data_file: Path, state_dir: Path, dry_run: bool, apply_review_file: Path
) -> None:
    """
    Restore þ in the words of a reviewed thorn report, move any line whose key
    changes into sorted place, and re-key the ledger rows on the changed lines.

    \f

    Args:
        data_file: The dictionary text file to correct.
        state_dir: Where ``ledger.json`` and ``reconcile.lock`` live.
        dry_run: Report only.
        apply_review_file: The reviewed thorn report.

    Side Effects:
        Takes the reconcile lock, rewrites ``ledger.json`` and the data
        file unless `dry_run`, and prints a summary.

    """  # noqa: D301 - click cuts the help at a real form feed, not at r"\f"
    run = ThornFixRun(ThornFixer(), data_file=data_file, state_dir=state_dir)
    try:
        with acquire(state_dir):
            report = run.run(read_thorn_rows(apply_review_file), dry_run=dry_run)
    except LockHeld as exc:
        print_error(str(exc))
        sys.exit(1)
    summary = (
        f"{'would fix' if dry_run else 'fixed'} þ on {report.fixed_lines} lines "
        f"({report.applied} rows), {report.moved_lines} moved"
    )
    if not dry_run:
        summary += f"; {report.rows_rekeyed} ledger rows re-keyed"
    console.print(summary)
    if report.unmatched:
        shown = ", ".join(f"{r.key}/{r.token}" for r in report.unmatched[:10])
        console.print(
            f"{len(report.unmatched)} rows of the review file matched nothing "
            f"(already applied, a changed line, or a case for a hand fix): {shown}",
            markup=False,
        )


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
    parser = _entry_parser(ctx, default_data_file())
    backfill = EntryBackfill(
        parser, cache_dir=ctx.obj["cache_dir"], state_dir=state_dir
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
