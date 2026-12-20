"""`kunta region-data …`: the region-only sources of PLAN.md §23.4 (see kunta/regions/__init__.py)."""

from __future__ import annotations

import datetime as dt
import logging
import os
from pathlib import Path

import typer

from ..config import DATA_DIR, ConfigError, load_project
from . import Region, load_regions, select

app = typer.Typer(no_args_is_help=True, help="Region-only data of the wellbeing services counties (§23.4).")
log = logging.getLogger("kunta.regions")

REGIONS_OPT = typer.Option("all", "--regions", help="comma-separated region ids, or `all`")


def _fail(msg: str) -> None:
    typer.secho(msg, fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


def _regions(spec: str) -> dict[str, Region]:
    try:
        return select(load_regions(), spec)
    except KeyError as exc:
        _fail(f"unknown regions: {exc.args[0]}")
        raise


def _client(hosts: set[str] | None, need_exception: str | None = None):
    from ..http import PoliteClient

    try:
        project = load_project()
    except ConfigError as exc:
        _fail(str(exc))
        raise
    if need_exception and need_exception not in project.robots_exceptions:
        _fail(f"{need_exception}: robots.txt disallows us and robots_exceptions has no entry")
    return PoliteClient(project.user_agent, allowed_hosts=hosts, robots_exceptions=project.robots_exceptions)


def _report(status: dict) -> None:
    for k, v in status.items():
        typer.echo(f"{k}: {v}")


@app.command()
def funding(regions: str = REGIONS_OPT) -> None:
    """Campaign funding of elected councillors and deputies → data/{region}/funding.json.
    Needs data/{region}/people.json with 2025 election results (who is elected or a deputy)."""
    from .funding import HOST, fetch_funding

    with _client({HOST}) as client:
        _report(fetch_funding(client, _regions(regions)))


@app.command()
def indicators() -> None:
    """THL Sotkanet indicators per region → data/alueet/indicators.json (about 16 requests, 5 s apart)."""
    from .indicators import HOST, fetch_indicators

    with _client({HOST}, need_exception=HOST) as client:
        _report(fetch_indicators(client, load_regions(), dt.date.today().year))


@app.command()
def procurement(regions: str = REGIONS_OPT) -> None:
    """Hilma notices (TED when Hilma has none) matched to items → data/{region}/procurement.json.
    Reads HILMA_API_KEY; without it Hilma is skipped and last run's Hilma notices are kept."""
    from .procurement import HOSTS, fetch_procurement

    key = os.environ.get("HILMA_API_KEY", "").strip()
    if not key:
        log.warning("HILMA_API_KEY not set: Hilma skipped, TED only for regions with no notices yet")
    with _client(HOSTS) as client:
        _report(fetch_procurement(client, _regions(regions), key, dt.date.today().isoformat()))


@app.command()
def relink(regions: str = REGIONS_OPT) -> None:
    """Re-match stored procurement notices to agenda items (no requests)."""
    from .procurement import relink as run

    _report(run(_regions(regions)))


@app.command()
def invoices(regions: str = REGIONS_OPT) -> None:
    """Purchase invoice summaries from avoindata.fi → data/{region}/invoices.json.
    Run from a home connection: avoindata.fi answers 403 to GitHub's servers."""
    from .invoices import HOST, fetch_invoices

    # Resource files can sit on another host; those follow their own robots.txt.
    with _client(None, need_exception=HOST) as client:
        _report(fetch_invoices(client, _regions(regions)))


@app.command()
def finances(regions: str = REGIONS_OPT) -> None:
    """State Treasury: budgets (HTAS) → data/talous/{region}.json + items-alueet.json; forecasts and
    quarterly accounts (HTPE, HHKNR) → data/{region}/finances.json."""
    from .finances import HOSTS, fetch_finances

    with _client(HOSTS) as client:
        _report(fetch_finances(client, _regions(regions)))


@app.command()
def population() -> None:
    """Residents per region from Statistics Finland (11ra) → data/alueet/population.json."""
    from .finances import POPULATION_HOST, fetch_population

    with _client({POPULATION_HOST}) as client:
        typer.echo(f"{fetch_population(client, load_regions())} regions")


@app.command("import-terveyshamsteri")
def import_terveyshamsteri(
    source_dir: str = typer.Argument(..., help="a checkout of Terveyshamsteri's data branch"),
    out_dir: str = typer.Option(str(DATA_DIR), "--out", help="data directory to write (default data/)"),
) -> None:
    """Bootstrap: convert Terveyshamsteri's funding, indicators, procurement, invoices and finances."""
    from .bootstrap import run

    source, out = Path(source_dir), Path(out_dir)
    if not (source / "funding").is_dir():
        _fail(f"{source} does not look like Terveyshamsteri's data branch")
    for name, counts in run(source, out, load_regions()).items():
        n = sum(counts.values()) if isinstance(counts, dict) else counts
        typer.echo(f"{name}: {n}")
