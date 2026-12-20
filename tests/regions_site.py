"""Fake wellbeing-county hosts served from tests/fixtures/regions/{product}/{region}/ (PLAN.md §23).

Each folder has an `index.txt` (tab-separated: file, URL, HTTP status, Content-Type, note), the
format Terveyshamsteri saved its sample pages in. Meeting lists that were fetched with Tweb's POST
form (`URL [POST …kirjaamo=N…]`) are served for the GET `?+kirjaamo=N` that Kotihiiri uses, under
both script paths. Tweb agenda lists that were not saved are served as an empty list (the Lappi
Aluehallitus agenda list, which had no meetings); anything else not in the index is a 404.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from kunta.http import PoliteClient, RateLimiter

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "regions"
EMPTY_AGENDA_LIST = FIXTURES / "tweb" / "lappi" / "epj-02-meetings-aluehallitus.html"
UA = "KuntaDataBot/0.1 (+https://example.org/tietoa; test@example.org)"


def _key(path: str, query: str) -> str:
    return f"{path}?{query}" if query else path


class FakeHost:
    def __init__(self, folder: str | Path, robots: str = "User-agent: *\nAllow: /\n") -> None:
        self.dir = FIXTURES / folder
        self.robots = robots
        self.requests: list[str] = []
        self.files: dict[str, tuple[str, str]] = {}
        self.hosts: set[str] = set()
        for line in (self.dir / "index.txt").read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            name, url, _status, ctype, *_ = [*line.split("\t"), "", "", ""]
            if name == "-" or not (self.dir / name).exists():
                continue
            if m := re.match(r"(\S+) \[POST .*kirjaamo=(\d+)", url):
                parts = urlsplit(m.group(1))
                self.hosts.add(parts.netloc)
                self.files[_key(parts.path, f"+kirjaamo={m.group(2)}")] = (name, ctype)
                self.files[_key("/ktwebbin/dbisa.dll" + parts.path, f"+kirjaamo={m.group(2)}")] = (
                    name,
                    ctype,
                )
                continue
            parts = urlsplit(url)
            self.hosts.add(parts.netloc)
            self.files[_key(parts.path, parts.query)] = (name, ctype or "text/html")

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, query = request.url.path, request.url.query.decode()
        key = _key(path, query)
        self.requests.append(key)
        if path == "/robots.txt":
            return httpx.Response(200, text=self.robots)
        # attachment lists are linked as `?+id=` on agenda pages and `?id=` on minutes pages
        hit = (
            self.files.get(key)
            or self.files.get(key.replace("?+id=", "?id="))
            or self.files.get(key.replace("?id=", "?+id="))
        )
        if hit is None and path.endswith("epj_kokl_tweb.htm"):
            return httpx.Response(
                200, content=EMPTY_AGENDA_LIST.read_bytes(), headers={"Content-Type": "text/html"}
            )
        if hit is None:
            return httpx.Response(404)
        name, ctype = hit
        return httpx.Response(200, content=(self.dir / name).read_bytes(), headers={"Content-Type": ctype})


def client(site: FakeHost) -> PoliteClient:
    return PoliteClient(
        UA,
        transport=httpx.MockTransport(site),
        rate_limiter=RateLimiter(interval_s=0.0, sleep=lambda s: None),
        sleep=lambda s: None,
        allowed_hosts=site.hosts,
    )
