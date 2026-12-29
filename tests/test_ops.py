"""The operations dashboard (PLAN.md §25): risk rules, merging R2 counts, the weekly-run reader and
the page's escaping. No network: GitHub answers come from a mock transport."""

import datetime as dt
import json

import httpx

from kunta import ops
from kunta.ops_page import render

AT = dt.datetime(2026, 12, 28, 21, 0, tzinfo=dt.UTC)


def snap(**sections):
    return {
        "generated_at": "2026-12-28T21:00:00Z",
        "repo": ops.REPO,
        "heartbeat": "2026-12-28T17:02:48+00:00",
        "sections": {k: {"data": v} for k, v in sections.items()},
    }


def titles(risks, level=None):
    return [r["title"] for r in risks if level is None or r["level"] == level]


def test_home_crawl_that_did_not_run_is_critical():
    local = {"municipalities": 27, "last_run": None, "last_commit": {"date": "2026-12-19T10:00:00+02:00"}}
    local["last_crawl"] = ops.local_last_crawl(local)
    risks = ops.assess(snap(local=local), AT)
    assert any("The home crawl last ran 10 days ago" in t for t in titles(risks, "critical"))


def test_briefs_only_run_does_not_hide_a_missed_crawl():
    rec = {
        "mode": "briefs-only",
        "finished": "2026-12-28T06:00:00Z",
        "last_crawl_finished": "2026-12-12T12:00:00Z",
    }
    local = {"municipalities": 27, "last_run": rec}
    assert ops.local_last_crawl(local) == "2026-12-12T12:00:00Z"
    local["last_crawl"] = ops.local_last_crawl(local)
    assert any("home crawl" in t for t in titles(ops.assess(snap(local=local), AT), "critical"))


def test_recent_home_crawl_with_left_out_places():
    rec = {"mode": "crawl", "finished": "2026-12-26T12:00:00Z", "failed": ["seinajoki"], "exit_code": 1}
    local = {"municipalities": 27, "last_run": rec}
    local["last_crawl"] = ops.local_last_crawl(local)
    risks = ops.assess(snap(local=local), AT)
    assert not titles(risks, "critical")
    assert "Home crawl: places left out" in titles(risks, "warning")


def test_failed_weekly_job_and_layout_alarm_unless_rerun_succeeded():
    job = {
        "group": "dynastyjulkaisu.pohjoiskarjala.net",
        "conclusion": "failure",
        "minutes": 11.0,
        "url": None,
        "failed": [{"place": "pohjois-karjala", "why": "layout alarm"}],
        "out_of_time": [],
    }
    weekly = {"run": {"conclusion": "failure", "url": None}, "jobs": [job]}
    got = titles(ops.assess(snap(weekly=weekly), AT), "warning")
    assert "Layout alarm in 1 place(s)" in got
    assert any(t.startswith("Weekly crawl job dynastyjulkaisu") for t in got)
    job["rerun"] = {"conclusion": "success"}
    got = titles(ops.assess(snap(weekly=weekly), AT))
    assert not any("dynastyjulkaisu" in t or "Layout alarm" in t for t in got)


def test_crawl_job_near_its_timeout():
    job = {
        "group": "oncloudos.com",
        "conclusion": "success",
        "minutes": 300.0,
        "failed": [],
        "out_of_time": [],
    }
    weekly = {"run": {"conclusion": "success"}, "jobs": [job]}
    assert "Weekly crawl oncloudos.com is near its time limit" in titles(ops.assess(snap(weekly=weekly), AT))


def test_data_not_live_yet():
    deploy = {
        "data_commits_waiting": [{"sha": "a", "date": "x", "message": "data: AI briefs"}],
        "r2_changed_since_deploy": ["nokia", "rauma"],
    }
    got = titles(ops.assess(snap(deploy=deploy), AT), "warning")
    assert "1 data commit on main not live yet" in got
    assert "R2 data of 2 places changed after the last deploy" in got


def test_briefs_backlog_and_usage():
    places = [{"slug": "pirkanmaa", "name": "Pirkanmaa", "storage": "r2", "briefs_pending": 2250}]
    usage = {"r2": {"kotihiiri-data": {"bytes": 6e9}, "kotihiiri-site": {"bytes": 3e9}}}
    got = titles(ops.assess(snap(places=places, usage=usage), AT), "warning")
    assert "2,250 meetings wait for AI briefs" in got
    assert "R2 holds 9.0 GB of the 10 GB free tier" in got


def test_dependency_findings_are_grouped():
    deps = {
        "python": {
            "vulns": [
                {"name": "orjson", "version": "3.13.0", "id": "A", "fix": ""},
                {"name": "orjson", "version": "3.13.0", "id": "B", "fix": "3.13.1"},
            ]
        },
        "node": {
            "vulns": [
                {"name": "vite", "severity": "critical", "fix": True, "via": ["x"]},
                {"name": "yaml", "severity": "moderate", "fix": False, "via": []},
            ]
        },
    }
    got = titles(ops.assess(snap(deps=deps), AT))
    assert "Python orjson 3.13.0: 2 known vulnerabilities" in got
    assert "2 vulnerable npm packages in the site build (critical at worst)" in got


def test_risks_are_sorted_by_level():
    local = {"municipalities": 1, "last_run": None, "last_commit": None, "last_crawl": None}
    deps = {"python": {"outdated": [{"name": "x", "major": True}]}}
    risks = ops.assess(snap(local=local, deps=deps), AT)
    assert [r["level"] for r in risks] == sorted((r["level"] for r in risks), key=ops.LEVELS.get)


def test_merge_places_takes_r2_counts_and_uploads():
    rows = [
        {"slug": "helsinki", "storage": "git", "present": True, "meetings": 600},
        {"slug": "nokia", "storage": "r2", "present": False, "needs_refetch": 3},
        {"slug": "akaa", "storage": "r2", "present": False},
    ]
    snapshot = [{"slug": "nokia", "storage": "r2", "present": True, "meetings": 80, "needs_refetch": 0}]
    uploads = {"nokia": {"bytes": 10, "objects": 2, "last_upload": "2026-12-27T08:00:00Z"}}
    out = {r["slug"]: r for r in ops.merge_places(rows, snapshot, uploads, as_of="2026-12-28T19:40:00Z")}
    assert out["helsinki"]["meetings"] == 600
    assert out["nokia"]["meetings"] == 80 and out["nokia"]["needs_refetch"] == 3
    assert out["nokia"]["last_change"] == "2026-12-27T08:00:00Z" and out["nokia"]["counted_at"]
    assert out["akaa"]["present"] is False and out["akaa"]["bytes"] == 0


def test_weekly_reader_prefers_the_saturday_run_and_reads_annotations():
    def handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p.endswith("/workflows/weekly.yml/runs"):
            return httpx.Response(
                200,
                json={
                    "workflow_runs": [
                        {
                            "id": 2,
                            "event": "workflow_dispatch",
                            "status": "completed",
                            "conclusion": "success",
                            "created_at": "2026-12-28T16:56:00Z",
                            "run_started_at": "2026-12-28T16:56:00Z",
                            "updated_at": "2026-12-28T17:50:00Z",
                            "head_branch": "main",
                        },
                        {
                            "id": 1,
                            "event": "schedule",
                            "status": "completed",
                            "conclusion": "failure",
                            "created_at": "2026-12-26T10:14:00Z",
                            "run_started_at": "2026-12-26T10:14:00Z",
                            "updated_at": "2026-12-26T12:14:00Z",
                            "head_branch": "main",
                        },
                    ]
                },
            )
        if p.endswith("/runs/1/jobs"):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 11,
                            "name": "crawl (helsinki, helsinki, git)",
                            "conclusion": "success",
                            "started_at": "2026-12-26T10:15:00Z",
                            "completed_at": "2026-12-26T10:35:00Z",
                        },
                        {
                            "id": 12,
                            "name": "crawl (tweb.fi, akaa,nokia, r2)",
                            "conclusion": "failure",
                            "started_at": "2026-12-26T10:15:00Z",
                            "completed_at": "2026-12-26T11:15:00Z",
                        },
                        {"id": 13, "name": "commit", "conclusion": "success"},
                    ]
                },
            )
        if p.endswith("/check-runs/12/annotations"):
            return httpx.Response(
                200,
                json=[
                    {"message": "nokia: crawl exited with 2 (2 = layout-change alarm) or validation failed"},
                    {"message": "out of time before akaa; it continues next run"},
                    {"message": "failed: nokia"},
                ],
            )
        if p.endswith("/runs/2/jobs"):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 21,
                            "name": "crawl (helsinki, helsinki, git)",
                            "conclusion": "success",
                            "started_at": "2026-12-28T16:57:00Z",
                        },
                    ]
                },
            )
        return httpx.Response(404)

    gh = ops.GitHub(token="x", transport=httpx.MockTransport(handler))
    w = ops.collect_weekly(gh)
    assert w["run"]["id"] == 1 and w["run"]["minutes"] == 120.0
    jobs = {j["group"]: j for j in w["jobs"]}
    assert jobs["tweb.fi"]["failed"] == [{"place": "nokia", "why": "layout alarm"}]
    assert jobs["tweb.fi"]["out_of_time"] == ["akaa"]
    assert jobs["helsinki"]["rerun"]["conclusion"] == "success"
    assert "rerun" not in jobs["tweb.fi"]
    assert [r["id"] for r in w["later_manual_runs"]] == [2]


def test_page_inlines_the_snapshot_safely():
    s = snap(
        repo={
            "pulls": [
                {
                    "number": 1,
                    "title": "</script><script>alert(1)</script>",
                    "updated": "x",
                    "branch": "b",
                    "url": "https://github.com/x",
                }
            ]
        }
    )
    s["risks"] = []
    html = render(s)
    assert html.startswith("<!DOCTYPE html>")
    assert "</script><script>alert(1)" not in html
    inline = html.split('<script type="application/json" id="status">', 1)[1].split("</script>", 1)[0]
    assert json.loads(inline)["sections"]["repo"]["data"]["pulls"][0]["title"].startswith("</script>")


def test_assessed_advisory_is_info_until_its_review_date():
    deps = {"python": {"vulns": [{"name": "orjson", "version": "3.13.0", "id": "A", "fix": ""}]}}
    s = snap(deps=deps)
    s["accepted_advisories"] = [
        {"package": "orjson", "ids": ["A"], "reason": "not reachable", "review_by": "2027-02-28"}
    ]
    assert any(t.startswith("Python orjson 3.13.0") for t in titles(ops.assess(s, AT), "info"))
    s["accepted_advisories"][0]["review_by"] = "2026-12-01"
    assert any(t.startswith("Python orjson 3.13.0") for t in titles(ops.assess(s, AT), "warning"))


def test_briefs_backlog_is_split_by_which_job_writes_them():
    places = [
        {"slug": "pirkanmaa", "name": "Pirkanmaa", "kind": "region", "storage": "r2", "briefs_pending": 200},
        {
            "slug": "kuopio",
            "name": "Kuopio",
            "kind": "municipality",
            "storage": "r2",
            "crawl_from": "github",
            "briefs_pending": 150,
        },
        {
            "slug": "nokia",
            "name": "Nokia",
            "kind": "municipality",
            "storage": "r2",
            "crawl_from": "local",
            "briefs_pending": 50,
        },
    ]
    r = next(r for r in ops.assess(snap(places=places), AT) if r["area"] == "briefs")
    assert "counties 200, GitHub-crawled municipalities 150, home-crawled municipalities 50" in r["detail"]
    assert "in no briefs job" in r["detail"]
