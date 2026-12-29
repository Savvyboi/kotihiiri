"""Operations status: one snapshot of how the pipeline and the site are doing (PLAN.md §25).

`kunta ops` gathers, in one JSON document (`status.json`) and one self-contained page (`index.html`,
kunta/ops_page.py):

- crawls: the latest runs of every workflow, the weekly crawl's jobs and the municipalities its
  annotations name as failed or layout-alarmed, and the home crawl (scripts/crawl_local.py), from the
  run record it leaves in R2 (`ops/local-run.json`) or, failing that, its last data commit;
- places: per municipality and wellbeing services county, meetings, the latest meeting, crawl state
  (`needs_refetch`, `missing`), AI briefs still to write and when its data last changed;
- deploy: what kotihiiri.eu serves (`/build.json`, written by pages.yml), how far main and the R2
  data have moved since, whether the site answers and how long its certificate has left;
- usage: the R2 buckets, the git repository, the six cities' data in git, the Actions cache and the
  open-data exports;
- dependencies: outdated and vulnerable Python and npm packages, GitHub Actions and rclone behind
  their latest release;
- open pull requests and issues, and the Terveyshamsteri repository it imports from;
- risks: the findings above that need a person, most urgent first.

Every section is collected on its own: one that fails (no token, no rclone, no network) records its
error and the others still go through, so the command also runs on a laptop with nothing set up.
Nothing here writes to the data, R2 or GitHub; `.github/workflows/ops.yml` publishes the result.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import DATA_DIR, ROOT, load_places, load_project

REPO = "savvyboi/kotihiiri"
OTHER_REPOS = ("savvyboi/terveyshamsteri",)
API = "https://api.github.com"
SIX = ("helsinki", "espoo", "tampere", "vantaa", "oulu", "turku")
LOCAL_RUN_KEY = "ops/local-run.json"
PLACES_KEY = "ops/places.json"  # per-place counts, written by pages.yml from the data it deployed
DATA_BUCKET = "r2:kotihiiri-data"
SITE_BUCKET = "r2:kotihiiri-site"

# Thresholds for the risk list. Days unless named otherwise.
WEEKLY_MAX_AGE = 8  # the weekly crawl runs every Saturday; one missed week is a risk
LOCAL_MAX_AGE = 8  # so does the home crawl (Task Scheduler, Saturdays 08:00)
CRAWL_TIMEOUT_MIN = 330  # weekly.yml crawl job timeout-minutes
CRAWL_BUDGET_SHARE = 0.85  # a job using more of its timeout than this is close to losing places
R2_FREE_BYTES = 10 * 1000**3  # R2 free tier: 10 GB-month of storage
REPO_SOFT_BYTES = 1 * 1000**3  # GitHub recommends repositories stay under 1 GB (hard warnings at 5)
CACHE_LIMIT_BYTES = 10 * 1000**3  # Actions cache per repository
BRIEFS_BACKLOG_WARN = 300  # meetings
TLS_WARN_DAYS, TLS_CRIT_DAYS = 21, 7
PR_STALE_DAYS = 14
QUIET_DAYS = 75  # no meeting stored for this long in a place that has meetings at all


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(microsecond=0)


def iso(t: dt.datetime | None) -> str | None:
    return t.astimezone(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z") if t else None


def parse_time(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def age_days(s: str | None, at: dt.datetime) -> float | None:
    t = parse_time(s)
    return None if t is None else (at - t).total_seconds() / 86400


# --------------------------------------------------------------------------------------------- GitHub


class GitHub:
    """A small REST client. Without a token it still reads public data, at 60 requests an hour."""

    def __init__(self, token: str | None = None, transport: httpx.BaseTransport | None = None) -> None:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.http = httpx.Client(base_url=API, headers=headers, timeout=30, transport=transport)

    def get(self, path: str, **params: Any) -> Any:
        r = self.http.get(path, params=params or None)
        r.raise_for_status()
        return r.json()


def _run_summary(run: dict[str, Any]) -> dict[str, Any]:
    start, end = (
        parse_time(run.get("run_started_at") or run.get("created_at")),
        parse_time(run.get("updated_at")),
    )
    return {
        "id": run["id"],
        "event": run.get("event"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "branch": run.get("head_branch"),
        "sha": run.get("head_sha"),
        "started": iso(start),
        "updated": iso(end),
        "minutes": round((end - start).total_seconds() / 60, 1) if start and end else None,
        "url": run.get("html_url"),
        "title": run.get("display_title"),
    }


def collect_workflows(gh: GitHub, repo: str = REPO, per: int = 6) -> list[dict[str, Any]]:
    """Each active workflow with its latest runs on any branch, and its latest run on main."""
    out = []
    for wf in gh.get(f"/repos/{repo}/actions/workflows", per_page=100)["workflows"]:
        if wf.get("state") != "active":
            continue
        runs = gh.get(f"/repos/{repo}/actions/workflows/{wf['id']}/runs", per_page=per)["workflow_runs"]
        main = [r for r in runs if r.get("head_branch") == "main"]
        if not main:
            main = gh.get(f"/repos/{repo}/actions/workflows/{wf['id']}/runs", per_page=1, branch="main")[
                "workflow_runs"
            ]
        out.append(
            {
                "file": Path(wf["path"]).name,
                "name": wf["name"],
                "url": wf.get("html_url"),
                "runs": [_run_summary(r) for r in runs],
                "main": _run_summary(main[0]) if main else None,
            }
        )
    return out


_JOB_GROUP = re.compile(r"\(([^,)]+)")
_FAILED = re.compile(r"^([a-z0-9-]+): (crawl exited with (\d+)|upload to R2 failed|validation failed)")
_OUT_OF_TIME = re.compile(r"out of time before ([a-z0-9-]+)")


def collect_weekly(gh: GitHub, repo: str = REPO) -> dict[str, Any] | None:
    """The latest weekly crawl that ran its crawl jobs (backup runs skip themselves), with each
    matrix job and the places its annotations name."""
    runs = gh.get(f"/repos/{repo}/actions/workflows/weekly.yml/runs", per_page=20, branch="main")[
        "workflow_runs"
    ]
    # A run dispatched by hand often crawls one group only; the Saturday run crawls them all.
    runs = [r for r in runs if r.get("event") == "schedule"] + [
        r for r in runs if r.get("event") != "schedule"
    ]
    for run in runs:
        jobs = gh.get(f"/repos/{repo}/actions/runs/{run['id']}/jobs", per_page=100)["jobs"]
        crawl = [j for j in jobs if j["name"].startswith("crawl")]
        if run.get("status") == "completed" and all(j.get("conclusion") == "skipped" for j in crawl):
            continue
        out_jobs = []
        for j in crawl:
            start, end = parse_time(j.get("started_at")), parse_time(j.get("completed_at"))
            m = _JOB_GROUP.search(j["name"])
            job = {
                "name": j["name"],
                "group": m.group(1).strip() if m else j["name"],
                "status": j.get("status"),
                "conclusion": j.get("conclusion"),
                "minutes": round((end - start).total_seconds() / 60, 1) if start and end else None,
                "url": j.get("html_url"),
                "failed": [],
                "out_of_time": [],
            }
            if j.get("conclusion") not in (None, "success", "skipped"):
                try:
                    notes = gh.get(f"/repos/{repo}/check-runs/{j['id']}/annotations", per_page=100)
                except httpx.HTTPError:
                    notes = []
                for n in notes:
                    msg = (n.get("message") or "").strip()
                    if fm := _FAILED.match(msg):
                        code = fm.group(3)
                        why = "layout alarm" if code == "2" else (fm.group(2) if not code else f"exit {code}")
                        job["failed"].append({"place": fm.group(1), "why": why})
                    for om in _OUT_OF_TIME.finditer(msg):
                        job["out_of_time"].append(om.group(1))
            out_jobs.append(job)
        other = {j["name"]: j.get("conclusion") for j in jobs if not j["name"].startswith("crawl")}
        later = [
            _run_summary(r)
            for r in runs
            if r.get("event") != "schedule" and (r.get("created_at") or "") > (run.get("created_at") or "")
        ][:5]
        # A group that failed on Saturday and was crawled again by hand since: newest rerun wins.
        for lr in sorted(later, key=lambda r: r["started"] or ""):
            if lr["status"] != "completed":
                continue
            for j in gh.get(f"/repos/{repo}/actions/runs/{lr['id']}/jobs", per_page=100)["jobs"]:
                m = _JOB_GROUP.search(j["name"])
                group = m.group(1).strip() if m else None
                if not j["name"].startswith("crawl") or j.get("conclusion") in (None, "skipped"):
                    continue
                for job in out_jobs:
                    if job["group"] == group:
                        job["rerun"] = {
                            "conclusion": j["conclusion"],
                            "url": j.get("html_url"),
                            "started": j.get("started_at"),
                        }
        return {"run": _run_summary(run), "jobs": out_jobs, "other_jobs": other, "later_manual_runs": later}
    return None


def collect_repo(gh: GitHub, repo: str = REPO) -> dict[str, Any]:
    info = gh.get(f"/repos/{repo}")
    pulls = gh.get(f"/repos/{repo}/pulls", state="open", per_page=100)
    issues = [
        i for i in gh.get(f"/repos/{repo}/issues", state="open", per_page=100) if "pull_request" not in i
    ]
    head = gh.get(f"/repos/{repo}/commits/{info['default_branch']}")
    out: dict[str, Any] = {
        "repo": repo,
        "size_bytes": int(info.get("size", 0)) * 1024,
        "default_branch": info["default_branch"],
        "head": {
            "sha": head["sha"],
            "date": head["commit"]["committer"]["date"],
            "message": head["commit"]["message"].splitlines()[0],
            "url": head.get("html_url"),
        },
        "pulls": [
            {
                "number": p["number"],
                "title": p["title"],
                "draft": p.get("draft", False),
                "updated": p["updated_at"],
                "created": p["created_at"],
                "branch": p["head"]["ref"],
                "url": p["html_url"],
            }
            for p in pulls
        ],
        "issues": [
            {
                "number": i["number"],
                "title": i["title"],
                "updated": i["updated_at"],
                "labels": [lb["name"] for lb in i.get("labels", [])],
                "url": i["html_url"],
            }
            for i in issues
        ],
    }
    with contextlib.suppress(httpx.HTTPError):
        out["actions_cache"] = gh.get(f"/repos/{repo}/actions/cache/usage")
    return out


def collect_other_repo(gh: GitHub, repo: str) -> dict[str, Any]:
    r = collect_repo(gh, repo)
    try:
        r["workflows"] = collect_workflows(gh, repo, per=3)
    except httpx.HTTPError as e:
        r["workflows_error"] = str(e)
    r.pop("issues", None)
    return r


# ------------------------------------------------------------------------------------------------ git


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def git_last_change(path: str) -> str | None:
    try:
        return git("log", "-1", "--format=%cI", "--", path) or None
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def last_local_commit() -> dict[str, Any] | None:
    """The newest commit the home crawl made (`data: local crawl …` or `data: AI briefs`)."""
    try:
        line = git(
            "log",
            "-1",
            "--format=%H%x09%cI%x09%s",
            "--extended-regexp",
            "--grep=^data: (local crawl|AI briefs$)",
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    if not line:
        return None
    sha, date, subject = line.split("\t", 2)
    return {"sha": sha, "date": date, "message": subject}


def commits_since(sha: str, paths: tuple[str, ...] = ()) -> list[dict[str, str]] | None:
    """Commits on HEAD after `sha` (touching `paths`, if given); None when `sha` isn't in history."""
    try:
        git("cat-file", "-e", f"{sha}^{{commit}}")
        out = git("log", "--format=%H%x09%cI%x09%s", f"{sha}..HEAD", "--", *paths)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    rows = []
    for line in out.splitlines():
        h, date, subject = line.split("\t", 2)
        rows.append({"sha": h, "date": date, "message": subject})
    return rows


# --------------------------------------------------------------------------------------------- rclone


def rclone_ready() -> bool:
    if not shutil.which("rclone"):
        return False
    remotes = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True).stdout.split()
    return "r2:" in remotes or bool(os.environ.get("RCLONE_CONFIG_R2_TYPE"))


def rclone_json(*args: str) -> Any:
    r = subprocess.run(
        ["rclone", *args, "--s3-no-check-bucket"], capture_output=True, text=True, check=True, timeout=1800
    )
    return json.loads(r.stdout)


def bucket_size(bucket: str) -> dict[str, int]:
    s = rclone_json("size", bucket, "--json", "--fast-list")
    return {"bytes": int(s.get("bytes", 0)), "objects": int(s.get("count", 0))}


def r2_place_uploads(bucket: str = DATA_BUCKET) -> dict[str, dict[str, Any]]:
    """Per place in R2 (data/{slug}/…): when a file of it was last uploaded, and how much it holds.
    One listing of the bucket, about one list request per 1,000 objects."""
    rows = rclone_json(
        "lsjson",
        f"{bucket}/data",
        "-R",
        "--files-only",
        "--fast-list",
        "--use-server-modtime",
        "--no-mimetype",
    )
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        slug, _, rest = r["Path"].partition("/")
        if not rest or slug == "state":
            continue
        o = out.setdefault(slug, {"bytes": 0, "objects": 0, "last_upload": None})
        o["bytes"] += int(r.get("Size", 0))
        o["objects"] += 1
        t = iso(parse_time(r.get("ModTime")))
        if t and (o["last_upload"] is None or t > o["last_upload"]):
            o["last_upload"] = t
    return out


def merge_places(
    rows: list[dict[str, Any]],
    snapshot: list[dict[str, Any]] | None,
    uploads: dict[str, dict[str, Any]] | None,
    as_of: str | None = None,
) -> list[dict[str, Any]]:
    """Places counted here (the six cities, in git) plus, for places whose data is only in R2, the
    counts pages.yml took from the data it deployed, with the newest upload from the R2 listing."""
    snap = {r["slug"]: r for r in snapshot or []}
    out = []
    for row in rows:
        if row.get("storage") == "r2" and not row.get("present") and row["slug"] in snap:
            keep = {k: row[k] for k in ("needs_refetch", "missing") if k in row}
            row = {**snap[row["slug"]], **keep, "counted_at": as_of}
        if row.get("storage") == "r2" and uploads is not None:
            u = uploads.get(row["slug"])
            row["bytes"] = u["bytes"] if u else 0
            row["last_change"] = u["last_upload"] if u else None
        out.append(row)
    return out


def read_r2_json(key: str) -> Any:
    r = subprocess.run(
        ["rclone", "cat", f"{DATA_BUCKET}/{key}", "--s3-no-check-bucket"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None


def read_local_run() -> dict[str, Any] | None:
    """The run record scripts/crawl_local.py leaves in R2 (absent until its first run with it)."""
    r = subprocess.run(
        ["rclone", "cat", f"{DATA_BUCKET}/{LOCAL_RUN_KEY}", "--s3-no-check-bucket"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return json.loads(r.stdout)


# --------------------------------------------------------------------------------------------- places


def _dir_stats(path: Path) -> tuple[int, float]:
    size, newest = 0, 0.0
    for p in path.rglob("*"):
        if p.is_file():
            st = p.stat()
            size += st.st_size
            newest = max(newest, st.st_mtime)
    return size, newest


def collect_places(data_dir: Path = DATA_DIR, briefs: bool = True) -> list[dict[str, Any]]:
    """Per enabled place: what its stored data holds. Registry municipalities and counties count
    only if their data was fetched from R2 into data/ first (ops.yml does)."""
    from . import jsonio
    from .briefs import find_pending

    out = []
    for slug, cfg in load_places(kind="all").items():
        if not cfg.enabled:
            continue
        in_git = not cfg.is_region and int(cfg.extra.get("rank", 99)) <= 6
        row: dict[str, Any] = {
            "slug": slug,
            "name": cfg.name_fi,
            "kind": cfg.kind,
            "adapter": cfg.adapter,
            "provider": cfg.extra.get("provider"),
            "crawl_from": cfg.extra.get("crawl_from") or "github",
            "storage": "git" if in_git else "r2",
            "rank": cfg.extra.get("rank"),
        }
        state = data_dir / "state" / f"{slug}.json"
        if state.exists():
            try:
                st = json.loads(state.read_text(encoding="utf-8"))
                row["needs_refetch"] = len(st.get("needs_refetch") or [])
                row["missing"] = sum(
                    len(v) if isinstance(v, list | dict) else 1 for v in (st.get("missing") or {}).values()
                )
            except (ValueError, OSError):
                pass
        root = data_dir / slug
        meetings = root / "meetings"
        if not meetings.is_dir():
            row["present"] = False
            out.append(row)
            continue
        row["present"] = True
        n = items = votes = 0
        latest = latest_minutes = None
        for p in meetings.glob("*/*.json"):
            try:
                f = jsonio.read(p)
            except Exception:  # noqa: BLE001 - one unreadable file must not hide the rest
                continue
            m = f.get("meeting", {})
            n += 1
            items += len(f.get("items", []))
            votes += sum(len(it.get("votes", [])) for it in f.get("items", []))
            d = m.get("date")
            if d and (latest is None or d > latest):
                latest = d
            if d and m.get("stage") == "minutes" and (latest_minutes is None or d > latest_minutes):
                latest_minutes = d
        row.update(meetings=n, items=items, votes=votes, latest_meeting=latest, latest_minutes=latest_minutes)
        size, newest = _dir_stats(root)
        row["bytes"] = size
        if in_git:
            row["last_change"] = git_last_change(f"data/{slug}")
        elif newest:
            row["last_change"] = iso(dt.datetime.fromtimestamp(newest, dt.UTC))
        if briefs:
            try:
                pending = find_pending([slug], data_dir)
                row["briefs_pending"] = len(pending)
                row["briefs_oldest_pending"] = min((p.date for p in pending), default=None)
            except Exception as e:  # noqa: BLE001
                row["briefs_error"] = str(e)
        out.append(row)
    return out


# ---------------------------------------------------------------------------------------- live site


def tls_days_left(host: str, port: int = 443) -> float:
    ctx = ssl.create_default_context()
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        # Behind an HTTP proxy (a sandbox), tunnel with CONNECT.
        pu = urlparse(proxy)
        sock = socket.create_connection((pu.hostname, pu.port or 80), timeout=15)
        sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
        if b" 200" not in sock.recv(4096).split(b"\r\n", 1)[0]:
            raise OSError("proxy refused CONNECT")
    else:
        sock = socket.create_connection((host, port), timeout=15)
    with ctx.wrap_socket(sock, server_hostname=host) as s:
        cert = s.getpeercert()
    end = dt.datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=dt.UTC)
    return round((end - now()).total_seconds() / 86400, 1)


def collect_live(domain: str, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    base = f"https://{domain}"
    out: dict[str, Any] = {"url": base + "/", "checks": []}
    with httpx.Client(
        timeout=30, follow_redirects=True, transport=transport, headers={"User-Agent": "kotihiiri-ops/1"}
    ) as c:
        for path in ("/", "/build.json", "/data/files/manifest.json", "/helsinki/", "/robots.txt"):
            t0 = time.monotonic()
            try:
                r = c.get(base + path, params={"ops": int(time.time())} if path.endswith(".json") else None)
                check = {
                    "path": path,
                    "status": r.status_code,
                    "ms": round((time.monotonic() - t0) * 1000),
                    "bytes": len(r.content),
                    "cache": r.headers.get("cf-cache-status"),
                }
                if path == "/build.json" and r.status_code == 200:
                    out["build"] = r.json()
                if path == "/data/files/manifest.json" and r.status_code == 200:
                    m = r.json()
                    out["exports"] = {
                        "tables": {
                            k: {
                                "rows": v.get("rows"),
                                "csv_bytes": v.get("csv_bytes"),
                                "parquet_bytes": v.get("parquet_bytes"),
                            }
                            for k, v in (m.get("tables") or {}).items()
                        },
                        "zip_bytes": m.get("zip_bytes"),
                    }
            except (httpx.HTTPError, ValueError) as e:
                check = {"path": path, "status": None, "error": str(e)}
            out["checks"].append(check)
    try:
        out["tls_days_left"] = tls_days_left(domain)
    except (OSError, ssl.SSLError, ValueError) as e:
        out["tls_error"] = str(e)
    return out


# --------------------------------------------------------------------------------------- dependencies


def _cmd_json(args: list[str], cwd: Path) -> Any:
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=900)
    text = r.stdout.strip()
    if not text:
        raise RuntimeError(f"{' '.join(args)}: no output ({r.stderr.strip()[:300]})")
    return json.loads(text)


def _major(v: str | None) -> str:
    m = re.match(r"v?(\d+)", v or "")
    return m.group(1) if m else ""


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def project_closure(root: str = "kunta", extras: tuple[str, ...] = ("dev",)) -> set[str]:
    """Installed distributions kunta needs, directly or not: what pip-audit's findings are cut to,
    so tools installed beside it (pip-audit itself) don't count."""
    from importlib import metadata

    from packaging.requirements import Requirement

    seen: set[str] = set()
    todo: list[tuple[str, tuple[str, ...]]] = [(root, extras)]
    while todo:
        name, ex = todo.pop()
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        seen.add(_norm(name))
        for spec in dist.requires or []:
            req = Requirement(spec)
            if req.marker and not any(req.marker.evaluate({"extra": e}) for e in ("", *ex)):
                continue
            if _norm(req.name) not in seen:
                todo.append((req.name, tuple(req.extras)))
    return seen


def collect_python_deps() -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        closure = project_closure()
    except Exception:  # noqa: BLE001 - without it, report everything installed
        closure = None
    try:
        rows = _cmd_json(["python", "-m", "pip", "list", "--outdated", "--format=json"], ROOT)
        out["outdated"] = [
            {
                "name": r["name"],
                "current": r["version"],
                "latest": r["latest_version"],
                "major": _major(r["version"]) != _major(r["latest_version"]),
            }
            for r in rows
            if r["name"] not in ("pip", "setuptools", "wheel", "kunta")
            and (closure is None or _norm(r["name"]) in closure)
        ]
    except Exception as e:  # noqa: BLE001
        out["outdated_error"] = str(e)
    if shutil.which("pip-audit"):
        try:
            rep = _cmd_json(["pip-audit", "-f", "json", "--progress-spinner", "off"], ROOT)
            deps = rep.get("dependencies", rep) if isinstance(rep, dict) else rep
            seen: set[tuple[str, str]] = set()
            out["vulns"] = []
            for d in deps:
                if closure is not None and _norm(d["name"]) not in closure:
                    continue
                for v in d.get("vulns", []):
                    if (d["name"], v["id"]) in seen:
                        continue
                    seen.add((d["name"], v["id"]))
                    out["vulns"].append(
                        {
                            "name": d["name"],
                            "version": d["version"],
                            "id": v["id"],
                            "fix": ", ".join(v.get("fix_versions") or []),
                            "aliases": v.get("aliases", []),
                        }
                    )
        except Exception as e:  # noqa: BLE001
            out["vulns_error"] = str(e)
    else:
        out["vulns_error"] = "pip-audit is not installed"
    return out


def collect_node_deps(site: Path = ROOT / "site") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if not shutil.which("npm"):
        return {"error": "npm is not installed"}
    try:
        rows = _cmd_json(["npm", "outdated", "--json"], site)
        out["outdated"] = [
            {
                "name": k,
                "current": v.get("current") or v.get("wanted"),
                "wanted": v.get("wanted"),
                "latest": v.get("latest"),
                "major": _major(v.get("current") or v.get("wanted")) != _major(v.get("latest")),
            }
            for k, v in sorted(rows.items())
        ]
    except Exception as e:  # noqa: BLE001
        out["outdated_error"] = str(e)
    try:
        rep = _cmd_json(["npm", "audit", "--json", "--omit=dev"], site)
        out["audit_counts"] = (rep.get("metadata") or {}).get("vulnerabilities", {})
        out["vulns"] = [
            {
                "name": k,
                "severity": v.get("severity"),
                "range": v.get("range"),
                "fix": bool(v.get("fixAvailable")),
                "via": sorted(
                    {x["title"] for x in v.get("via", []) if isinstance(x, dict) and x.get("title")}
                ),
            }
            for k, v in sorted((rep.get("vulnerabilities") or {}).items())
        ]
    except Exception as e:  # noqa: BLE001
        out["vulns_error"] = str(e)
    return out


_USES = re.compile(r"uses:\s*([\w.-]+/[\w.-]+)(?:/[\w./-]+)?@([\w.-]+)")
_RCLONE = re.compile(r"rclone/(v\d+\.\d+\.\d+)/")


def collect_actions(gh: GitHub, workflows_dir: Path = ROOT / ".github" / "workflows") -> dict[str, Any]:
    """Actions and the rclone release the workflows pin, against their latest releases."""
    used: dict[str, set[str]] = {}
    files: dict[str, set[str]] = {}
    rclone: set[str] = set()
    for f in sorted(workflows_dir.glob("*.yml")):
        text = f.read_text(encoding="utf-8")
        for repo, ref in _USES.findall(text):
            used.setdefault(repo, set()).add(ref)
            files.setdefault(repo, set()).add(f.name)
        rclone.update(_RCLONE.findall(text))
    actions = []
    for repo, refs in sorted(used.items()):
        try:
            latest = gh.get(f"/repos/{repo}/releases/latest")["tag_name"]
        except httpx.HTTPError:
            latest = None
        pinned = sorted(refs)
        actions.append(
            {
                "action": repo,
                "pinned": pinned,
                "latest": latest,
                "files": sorted(files[repo]),
                "behind": bool(latest) and any(_major(p) != _major(latest) for p in pinned),
            }
        )
    out: dict[str, Any] = {"actions": actions}
    if rclone:
        try:
            latest = gh.get("/repos/rclone/rclone/releases/latest")["tag_name"]
        except httpx.HTTPError:
            latest = None
        out["rclone"] = {"pinned": sorted(rclone), "latest": latest}
    return out


# ------------------------------------------------------------------------------------------------ risks


def _risk(level: str, area: str, title: str, detail: str = "", link: str | None = None) -> dict[str, Any]:
    return {"level": level, "area": area, "title": title, "detail": detail, "link": link}


LEVELS = {"critical": 0, "warning": 1, "info": 2}


def briefs_category(p: dict[str, Any]) -> str:
    """Which briefs job writes a place's briefs: briefs.yml does the six cities and the counties;
    the home crawl does those too, then the registry municipalities it crawled itself. Registry
    municipalities crawled on GitHub are in no briefs job (PLAN.md §20)."""
    if p.get("storage") == "git":
        return "six cities"
    if p.get("kind") == "region":
        return "counties"
    return (
        "home-crawled municipalities" if p.get("crawl_from") == "local" else "GitHub-crawled municipalities"
    )


def briefs_breakdown(places: list[dict[str, Any]]) -> str:
    by: dict[str, int] = {}
    for p in places:
        if p.get("briefs_pending"):
            c = briefs_category(p)
            by[c] = by.get(c, 0) + p["briefs_pending"]
    parts = [f"{c} {n:,}" for c, n in sorted(by.items(), key=lambda x: -x[1])]
    note = (
        " GitHub-crawled municipalities are in no briefs job, so theirs are never written."
        if by.get("GitHub-crawled municipalities")
        else ""
    )
    return "By group: " + ", ".join(parts) + "." + note


def local_last_crawl(local: dict[str, Any]) -> str | None:
    """When the home crawl last finished a crawl (not a briefs-only run): from its run record, else
    from its last data commit."""
    rec = local.get("last_run") or {}
    last = rec.get("last_crawl_finished") or (rec.get("finished") if rec.get("mode") == "crawl" else None)
    if not last and local.get("last_commit"):
        last = local["last_commit"]["date"]
    return last


def assess(s: dict[str, Any], at: dt.datetime) -> list[dict[str, Any]]:
    """The findings in a snapshot that need a person, most urgent first."""
    risks: list[dict[str, Any]] = []
    sec = s.get("sections", {})

    def data(name: str) -> Any:
        v = sec.get(name) or {}
        return v.get("data") if "data" in v else None

    for name, v in sec.items():
        if v.get("error"):
            risks.append(_risk("info", "dashboard", f"Couldn't collect {name}", v["error"][:300]))

    # Weekly crawl on GitHub
    hb = s.get("heartbeat")
    a = age_days(hb, at)
    if a is not None and a > WEEKLY_MAX_AGE:
        risks.append(
            _risk(
                "critical",
                "crawls",
                f"The weekly crawl last committed {a:.0f} days ago",
                "data/state/heartbeat.json is older than a week: the Saturday crawl did not finish.",
            )
        )
    weekly = data("weekly")
    if weekly:
        run = weekly["run"]
        for j in weekly["jobs"]:
            fixed = (j.get("rerun") or {}).get("conclusion") == "success"
            if j["conclusion"] not in (None, "success", "skipped") and not fixed:
                places = ", ".join(f"{f['place']} ({f['why']})" for f in j["failed"]) or "see the job log"
                risks.append(
                    _risk(
                        "warning",
                        "crawls",
                        f"Weekly crawl job {j['group']} {j['conclusion']}",
                        places,
                        j.get("url"),
                    )
                )
            if j.get("out_of_time"):
                risks.append(
                    _risk(
                        "warning",
                        "crawls",
                        f"Weekly crawl {j['group']} ran out of time",
                        "Not crawled this week: " + ", ".join(j["out_of_time"]),
                        j.get("url"),
                    )
                )
            if j.get("minutes") and j["minutes"] > CRAWL_TIMEOUT_MIN * CRAWL_BUDGET_SHARE:
                risks.append(
                    _risk(
                        "warning",
                        "crawls",
                        f"Weekly crawl {j['group']} is near its time limit",
                        f"{j['minutes']:.0f} of {CRAWL_TIMEOUT_MIN} minutes.",
                        j.get("url"),
                    )
                )
        if run.get("conclusion") == "failure" and not any(
            j["conclusion"] == "failure" for j in weekly["jobs"]
        ):
            risks.append(
                _risk(
                    "critical",
                    "crawls",
                    "The weekly crawl run failed outside its crawl jobs",
                    json.dumps(weekly.get("other_jobs", {})),
                    run.get("url"),
                )
            )

    # Home crawl
    local = data("local") or {}
    rec = local.get("last_run")
    last_crawl = local_last_crawl(local)
    a = age_days(last_crawl, at)
    n_local = local.get("municipalities", 0)
    if n_local and (a is None or a > LOCAL_MAX_AGE):
        when = f"{a:.0f} days ago" if a is not None else "never, as far as R2 and git show"
        risks.append(
            _risk(
                "critical",
                "crawls",
                f"The home crawl last ran {when}",
                f"{n_local} places are crawled only from Savvas's computer (Task Scheduler, "
                "Saturdays 08:00). Check that the computer was on and the task ran.",
            )
        )
    if rec:
        if rec.get("failed"):
            risks.append(_risk("warning", "crawls", "Home crawl: places left out", ", ".join(rec["failed"])))
        if rec.get("out_of_time"):
            risks.append(
                _risk(
                    "warning",
                    "crawls",
                    "Home crawl ran out of time",
                    "Not crawled: " + ", ".join(rec["out_of_time"]),
                )
            )
        if rec.get("exit_code") not in (0, None) and not rec.get("failed"):
            risks.append(
                _risk(
                    "warning",
                    "crawls",
                    f"Home crawl exited with {rec['exit_code']}",
                    rec.get("error") or "See the Task Scheduler log on the computer.",
                )
            )

    # Workflows: the latest run on main of each scheduled or data-writing workflow
    for wf in data("workflows") or []:
        m = wf.get("main")
        if m and m.get("conclusion") in ("failure", "timed_out", "startup_failure"):
            lvl = "critical" if wf["file"] in ("pages.yml", "weekly.yml", "ci.yml") else "warning"
            risks.append(
                _risk(
                    lvl,
                    "workflows",
                    f"{wf['name']} failed on main",
                    f"{m.get('title') or ''} · {m.get('started') or ''}",
                    m.get("url"),
                )
            )

    # Deploy
    dep = data("deploy") or {}
    if dep.get("data_commits_waiting"):
        n = len(dep["data_commits_waiting"])
        risks.append(
            _risk(
                "warning",
                "deploy",
                f"{n} data commit{'s' if n != 1 else ''} on main not live yet",
                "Committed after the deployed build; the next deploy (pages.yml) brings them.",
                "https://github.com/savvyboi/kotihiiri/actions/workflows/pages.yml",
            )
        )
    if dep.get("r2_changed_since_deploy"):
        names = dep["r2_changed_since_deploy"]
        risks.append(
            _risk(
                "warning",
                "deploy",
                f"R2 data of {len(names)} places changed after the last deploy",
                ", ".join(names[:20])
                + (" …" if len(names) > 20 else "")
                + ". Uploaded after the build fetched its data; live with the next deploy.",
                "https://github.com/savvyboi/kotihiiri/actions/workflows/pages.yml",
            )
        )
    live = data("live") or {}
    for c in live.get("checks", []):
        if c.get("status") != 200 and c["path"] != "/build.json":
            risks.append(
                _risk(
                    "critical",
                    "site",
                    f"kotihiiri.eu{c['path']} answers {c.get('status')}",
                    c.get("error") or "",
                )
            )
    if live and not live.get("build"):
        risks.append(
            _risk(
                "info",
                "deploy",
                "The live site has no /build.json yet",
                "Deploys from this change on write it; until then the deployed version is taken from "
                "the last successful pages.yml run.",
            )
        )
    t = live.get("tls_days_left")
    if t is not None and t < TLS_WARN_DAYS:
        risks.append(
            _risk(
                "critical" if t < TLS_CRIT_DAYS else "warning",
                "site",
                f"TLS certificate expires in {t:.0f} days",
                "Cloudflare normally renews it on its own.",
            )
        )

    # Places
    places = data("places") or []
    failed_places = {
        f["place"]: f["why"]
        for j in (weekly or {}).get("jobs", [])
        for f in j["failed"]
        if (j.get("rerun") or {}).get("conclusion") != "success"
    }
    alarms = sorted(p for p, why in failed_places.items() if why == "layout alarm")
    if alarms:
        risks.append(
            _risk(
                "warning",
                "crawls",
                f"Layout alarm in {len(alarms)} place(s)",
                ", ".join(alarms) + ": the source page changed shape; their data was not updated.",
            )
        )
    pending = sum(p.get("briefs_pending") or 0 for p in places)
    if pending > BRIEFS_BACKLOG_WARN:
        top = sorted(places, key=lambda p: -(p.get("briefs_pending") or 0))[:5]
        risks.append(
            _risk(
                "warning",
                "briefs",
                f"{pending:,} meetings wait for AI briefs",
                briefs_breakdown(places)
                + " Most: "
                + ", ".join(f"{p['name']} {p['briefs_pending']}" for p in top)
                + ". About 950 requests a day (GitHub and home runs, 475 each).",
            )
        )
    quiet = [
        p
        for p in places
        if p.get("latest_meeting")
        and (age_days(p["latest_meeting"] + "T00:00:00+00:00", at) or 0) > QUIET_DAYS
    ]
    if quiet:
        risks.append(
            _risk(
                "info",
                "places",
                f"{len(quiet)} places have no meeting in {QUIET_DAYS} days",
                ", ".join(f"{p['name']} ({p['latest_meeting']})" for p in quiet[:25]),
            )
        )
    absent = [
        p["name"] for p in places if p.get("present") is False and (s.get("r2_data") or p["storage"] == "git")
    ]
    if absent:
        risks.append(
            _risk(
                "info",
                "places",
                f"{len(absent)} enabled places have no stored meetings",
                ", ".join(absent[:30]),
            )
        )
    refetch = [(p["name"], p["needs_refetch"]) for p in places if p.get("needs_refetch")]
    if sum(n for _, n in refetch) > 50:
        risks.append(
            _risk(
                "info",
                "places",
                f"{sum(n for _, n in refetch)} agenda items wait to be refetched",
                ", ".join(f"{n} {c}" for n, c in sorted(refetch, key=lambda x: -x[1])[:10]),
            )
        )

    # Usage
    use = data("usage") or {}
    r2 = use.get("r2") or {}
    total = sum(b.get("bytes", 0) for b in r2.values())
    if total > R2_FREE_BYTES * 0.8:
        risks.append(
            _risk(
                "critical" if total > R2_FREE_BYTES else "warning",
                "usage",
                f"R2 holds {total / 1e9:.1f} GB of the 10 GB free tier",
                "Storage past 10 GB-month is billed at $0.015 per GB-month.",
            )
        )
    repo = data("repo") or {}
    if repo.get("size_bytes", 0) > REPO_SOFT_BYTES:
        risks.append(
            _risk(
                "warning",
                "usage",
                f"The git repository is {repo['size_bytes'] / 1e9:.2f} GB",
                "GitHub recommends staying under 1 GB and warns at 5 GB.",
            )
        )
    cache = (repo.get("actions_cache") or {}).get("active_caches_size_in_bytes", 0)
    if cache > CACHE_LIMIT_BYTES * 0.8:
        risks.append(
            _risk(
                "info",
                "usage",
                f"Actions cache at {cache / 1e9:.1f} of 10 GB",
                "GitHub evicts the oldest caches past 10 GB; crawls then refetch raw pages.",
            )
        )

    # Dependencies
    deps = data("deps") or {}
    py, node, act = deps.get("python") or {}, deps.get("node") or {}, deps.get("actions") or {}
    accepted = {
        (_norm(a["package"]), i): a
        for a in s.get("accepted_advisories") or []
        if str(a.get("review_by") or "9999") >= at.date().isoformat()
        for i in a.get("ids", [])
    }
    by_pkg: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for v in py.get("vulns") or []:
        by_pkg.setdefault((v["name"], v["version"]), []).append(v)
    for (name, version), vs in sorted(by_pkg.items()):
        fixes = sorted({v["fix"] for v in vs if v["fix"]})
        ok = [accepted.get((_norm(name), v["id"])) for v in vs]
        if all(ok) and not fixes:
            risks.append(
                _risk(
                    "info",
                    "dependencies",
                    f"Python {name} {version}: {len(vs)} known vulnerabilit{'y' if len(vs) == 1 else 'ies'}, "
                    f"assessed until {ok[0].get('review_by')}",
                    ok[0].get("reason", ""),
                    f"https://osv.dev/vulnerability/{vs[0]['id']}",
                )
            )
            continue
        risks.append(
            _risk(
                "warning",
                "dependencies",
                f"Python {name} {version}: {len(vs)} known vulnerabilit{'y' if len(vs) == 1 else 'ies'}",
                ", ".join(v["id"] for v in vs)
                + ". "
                + (f"Fixed in {', '.join(fixes)}." if fixes else "No fixed release listed yet."),
                f"https://osv.dev/vulnerability/{vs[0]['id']}",
            )
        )
    nv = node.get("vulns") or []
    if nv:
        sev = ["critical", "high", "moderate", "low", "info"]
        worst = min((sev.index(v["severity"]) for v in nv if v["severity"] in sev), default=4)
        groups = [
            f"{s_}: " + ", ".join(v["name"] for v in nv if v["severity"] == s_)
            for s_ in sev
            if any(v["severity"] == s_ for v in nv)
        ]
        risks.append(
            _risk(
                "warning" if worst <= 2 else "info",
                "dependencies",
                f"{len(nv)} vulnerable npm packages in the site build ({sev[worst]} at worst)",
                "; ".join(groups) + ". These run at build time for a static site; "
                f"{sum(1 for v in nv if v['fix'])} have a fix available (npm audit fix).",
            )
        )
    majors = [d["name"] for d in (py.get("outdated") or []) + (node.get("outdated") or []) if d.get("major")]
    if majors:
        risks.append(
            _risk(
                "info",
                "dependencies",
                f"{len(majors)} packages are a major version behind",
                ", ".join(majors[:20]),
            )
        )
    behind = [
        f"{a['action']} {'/'.join(a['pinned'])} → {a['latest']}"
        for a in act.get("actions", [])
        if a.get("behind")
    ]
    if behind:
        risks.append(
            _risk(
                "info",
                "dependencies",
                f"{len(behind)} GitHub Actions have a newer major version",
                "; ".join(behind),
            )
        )
    rc = act.get("rclone") or {}
    if rc.get("latest") and rc["latest"] not in rc.get("pinned", []):
        risks.append(
            _risk("info", "dependencies", f"rclone {', '.join(rc['pinned'])} pinned; {rc['latest']} is out")
        )

    # Pull requests
    stale = [p for p in repo.get("pulls", []) if (age_days(p["updated"], at) or 0) > PR_STALE_DAYS]
    if stale:
        risks.append(
            _risk(
                "info",
                "github",
                f"{len(stale)} open pull requests untouched for {PR_STALE_DAYS}+ days",
                ", ".join(f"#{p['number']}" for p in stale),
            )
        )

    risks.sort(key=lambda r: (LEVELS[r["level"]], r["area"]))
    return risks


# ------------------------------------------------------------------------------------------------- main


def _section(fn: Callable[[], Any]) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        return {"data": fn(), "seconds": round(time.monotonic() - t0, 1)}
    except Exception as e:  # noqa: BLE001 - every section is best effort
        return {"error": f"{type(e).__name__}: {e}"[:500], "seconds": round(time.monotonic() - t0, 1)}


def collect(
    *,
    github: bool = True,
    r2: bool = True,
    live: bool = True,
    deps: bool = True,
    places: bool = True,
    briefs: bool = True,
    progress: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    at = now()
    project = load_project()
    gh = GitHub() if github else None
    sections: dict[str, dict[str, Any]] = {}

    def run(name: str, fn: Callable[[], Any]) -> None:
        progress(name)
        sections[name] = _section(fn)

    try:
        hb = json.loads((DATA_DIR / "state" / "heartbeat.json").read_text())["last_run"]
    except (OSError, ValueError, KeyError):
        hb = None
    try:
        head = git("rev-parse", "HEAD")
    except (subprocess.CalledProcessError, FileNotFoundError):
        head = None

    if gh:
        run("repo", lambda: collect_repo(gh))
        run("workflows", lambda: collect_workflows(gh))
        run("weekly", lambda: collect_weekly(gh))
        for other in OTHER_REPOS:
            run(other.split("/")[1], lambda other=other: collect_other_repo(gh, other))
    use_r2 = r2 and rclone_ready()

    def local() -> dict[str, Any]:
        places_all = load_places(kind="all")
        names = sorted(s for s, c in places_all.items() if c.enabled and c.extra.get("crawl_from") == "local")
        out = {
            "municipalities": len(names),
            "places": names,
            "last_run": read_local_run() if use_r2 else None,
            "last_commit": last_local_commit(),
        }
        out["last_crawl"] = local_last_crawl(out)
        return out

    run("local", local)
    if places:

        def place_rows() -> list[dict[str, Any]]:
            rows = collect_places(briefs=briefs)
            if not use_r2:
                return rows
            snap = read_r2_json(PLACES_KEY)
            return merge_places(
                rows, (snap or {}).get("places"), r2_place_uploads(), as_of=(snap or {}).get("generated_at")
            )

        run("places", place_rows)
    if live and project.site_domain:
        run("live", lambda: collect_live(project.site_domain))

    def deploy() -> dict[str, Any]:
        out: dict[str, Any] = {}
        build = ((sections.get("live") or {}).get("data") or {}).get("build") or {}
        pages = next(
            (w for w in (sections.get("workflows") or {}).get("data") or [] if w["file"] == "pages.yml"), None
        )
        last_ok = next(
            (
                r
                for r in (pages or {}).get("runs", [])
                if r.get("conclusion") == "success" and r.get("branch") == "main"
            ),
            None,
        )
        out["pages_last_success"] = last_ok
        sha = build.get("sha") or (last_ok or {}).get("sha")
        fetched = build.get("data_fetched_at") or (last_ok or {}).get("started")
        out["deployed_sha"], out["data_fetched_at"], out["from_build_json"] = sha, fetched, bool(build)
        out["built_at"] = build.get("built_at")
        if sha:
            behind = commits_since(sha)
            out["commits_behind"] = len(behind) if behind is not None else None
            waiting = commits_since(sha, ("data", "config/bodies"))
            out["data_commits_waiting"] = waiting or []
        if fetched:
            t = parse_time(fetched)
            out["r2_changed_since_deploy"] = sorted(
                p["slug"]
                for p in (sections.get("places") or {}).get("data") or []
                if p.get("storage") == "r2"
                and p.get("last_change")
                and t
                and parse_time(p["last_change"]) > t
            )
        return out

    run("deploy", deploy)

    def usage() -> dict[str, Any]:
        out: dict[str, Any] = {}
        if use_r2:
            out["r2"] = {
                "kotihiiri-data": bucket_size(DATA_BUCKET),
                "kotihiiri-site": bucket_size(SITE_BUCKET),
            }
        rows = (sections.get("places") or {}).get("data") or []
        out["data_git_bytes"] = {p["slug"]: p.get("bytes", 0) for p in rows if p.get("storage") == "git"}
        out["data_r2_local_bytes"] = sum(p.get("bytes", 0) for p in rows if p.get("storage") == "r2")
        return out

    run("usage", usage)
    if deps:

        def dep() -> dict[str, Any]:
            out: dict[str, Any] = {"python": collect_python_deps(), "node": collect_node_deps()}
            if gh:
                out["actions"] = collect_actions(gh)
            return out

        run("deps", dep)

    try:
        import yaml

        accepted = (yaml.safe_load((ROOT / "config" / "ops.yaml").read_text(encoding="utf-8")) or {}).get(
            "accepted_advisories"
        ) or []
    except OSError:
        accepted = []
    snap: dict[str, Any] = {
        "schema": 1,
        "accepted_advisories": json.loads(json.dumps(accepted, default=str)),
        "generated_at": iso(at),
        "repo": REPO,
        "head": head,
        "heartbeat": hb,
        "site": f"https://{project.site_domain}/" if project.site_domain else None,
        "run_url": (
            f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
            if os.environ.get("GITHUB_RUN_ID")
            else None
        ),
        "sections": sections,
    }
    # Whether registry and county data was fetched from R2 into data/ before this ran (ops.yml does).
    snap["r2_data"] = any(
        p.get("present") and p.get("storage") == "r2"
        for p in (sections.get("places") or {}).get("data") or []
    )
    snap["risks"] = assess(snap, at)
    return snap


def write(snap: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    from .ops_page import render

    out_dir.mkdir(parents=True, exist_ok=True)
    js, html = out_dir / "status.json", out_dir / "index.html"
    js.write_text(json.dumps(snap, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    html.write_text(render(snap), encoding="utf-8")
    return js, html
