"""Loading of config/*.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / ".cache" / "raw"


class ConfigError(RuntimeError):
    pass


MUNICIPALITY = "municipality"
REGION = "region"  # wellbeing services county (hyvinvointialue), PLAN.md §23
REGION_SINCE = "2025-06-01"  # start of the 2025–2029 regional council term (§23.1)


@dataclass(frozen=True)
class CityConfig:
    """One place: a municipality (config/municipalities.yaml) or a wellbeing services county
    (config/regions.yaml, `kind == "region"`). "City" keeps meaning any place (§5.1, §23.2)."""

    id: str
    name_fi: str
    enabled: bool
    adapter: str
    base_urls: list[str]
    name_sv: str | None = None
    reason: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    kind: str = MUNICIPALITY

    @property
    def is_region(self) -> bool:
        return self.kind == REGION


@dataclass(frozen=True)
class RobotsOverride:
    """Municipalities crawled although their robots.txt disallows us (PLAN.md §2.1 rule 1b).

    Off unless `enabled` is true in config/project.yaml. It only overrides Allow/Disallow rules in
    a robots.txt the host served: a host that answers 401/403, errors on robots.txt or refuses us
    during the run is never crawled. Hosts under it get `min_interval_s` between requests (or the
    host's Crawl-delay, if longer) instead of the usual 1 second.
    """

    enabled: bool = False
    municipalities: tuple[str, ...] = ()
    min_interval_s: float = 5.0
    approved_by: str | None = None
    approved_on: str | None = None

    def applies_to(self, slug: str) -> bool:
        return self.enabled and slug in self.municipalities


@dataclass(frozen=True)
class ProjectConfig:
    site_name: str
    site_domain: str | None
    contact_email: str | None
    user_agent_template: str
    since: str
    features: dict[str, bool]
    # host → path prefixes Savvas has allowed despite robots.txt (PLAN.md §2.1 rule 1, §17); each
    # entry in config/project.yaml names who approved it and when. Only commands that pass these
    # to the client use them.
    robots_exceptions: dict[str, tuple[str, ...]] = field(default_factory=dict)
    robots_override: RobotsOverride = field(default_factory=RobotsOverride)
    # OpenRouter models for `kunta briefs`, tried in order (PLAN.md §20)
    briefs_models: tuple[str, ...] = ()

    @property
    def user_agent(self) -> str:
        """The crawler User-Agent. Raises if the placeholders are unset (§2.1 rule 3)."""
        if not self.site_domain or not self.contact_email:
            raise ConfigError("config/project.yaml: set site_domain and contact_email before crawling")
        return self.user_agent_template.format(site_domain=self.site_domain, contact_email=self.contact_email)


_PARSED: dict[Path, tuple[float, dict[str, Any]]] = {}


def _load(name: str, config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    # Parsed once per file version: body scope checks read the 96-entry registry per body.
    path = config_dir / name
    mtime = path.stat().st_mtime
    hit = _PARSED.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    _PARSED[path] = (mtime, data)
    return data


def load_project(config_dir: Path = CONFIG_DIR) -> ProjectConfig:
    raw = _load("project.yaml", config_dir)
    return ProjectConfig(
        site_name=raw.get("site_name", ""),
        site_domain=raw.get("site_domain"),
        contact_email=raw.get("contact_email"),
        user_agent_template=raw["user_agent_template"],
        since=str(raw.get("since", "2025-01-01")),
        features=dict(raw.get("features") or {}),
        robots_exceptions=_robots_exceptions(raw.get("robots_exceptions") or []),
        robots_override=_robots_override(raw.get("robots_override") or {}),
        briefs_models=tuple(str(m) for m in raw.get("briefs_models") or ()),
    )


def _robots_override(raw: dict[str, Any]) -> RobotsOverride:
    if not raw:
        return RobotsOverride()
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError("config/project.yaml robots_override.enabled must be true or false")
    slugs = tuple(str(s) for s in raw.get("municipalities") or [])
    if len(set(slugs)) != len(slugs):
        raise ConfigError("config/project.yaml robots_override.municipalities lists a slug twice")
    interval = float(raw.get("min_interval_s", 5.0))
    if interval < 1.0:
        # Never faster than the normal crawl (§2.1 rule 4).
        raise ConfigError("config/project.yaml robots_override.min_interval_s must be at least 1")
    if enabled and not (raw.get("approved_by") and raw.get("approved_on")):
        raise ConfigError(
            "config/project.yaml robots_override needs approved_by and approved_on to be enabled"
        )
    return RobotsOverride(
        enabled=enabled,
        municipalities=slugs,
        min_interval_s=interval,
        approved_by=raw.get("approved_by"),
        approved_on=str(raw["approved_on"]) if raw.get("approved_on") else None,
    )


def _robots_exceptions(entries: list[dict[str, Any]]) -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {}
    for e in entries:
        if not (e.get("host") and e.get("paths") and e.get("approved_by") and e.get("approved_on")):
            raise ConfigError(
                "config/project.yaml robots_exceptions: each entry needs host, paths, "
                "approved_by and approved_on"
            )
        out[str(e["host"])] = tuple(str(p) for p in e["paths"])
    return out


_KNOWN = {"name_fi", "name_sv", "enabled", "adapter", "base_urls", "reason"}


def load_cities(config_dir: Path = CONFIG_DIR) -> dict[str, CityConfig]:
    """All 96 municipalities from config/municipalities.yaml (generated by `kunta registry` from
    config/cities.yaml and the registry, PLAN.md §18.1), in rank order."""
    raw = _load("municipalities.yaml", config_dir)["municipalities"]
    return {
        cid: CityConfig(
            id=cid,
            name_fi=c["name_fi"],
            name_sv=c.get("name_sv"),
            enabled=bool(c["enabled"]),
            adapter=c["adapter"],
            base_urls=list(c.get("base_urls") or []),
            reason=c.get("reason"),
            extra={k: v for k, v in c.items() if k not in _KNOWN},
        )
        for cid, c in raw.items()
    }


_REGION_KNOWN = {"kind", "name_fi", "name_sv", "enabled", "sources", "reason"}


def _iso(value: Any) -> str | None:
    return str(value) if value not in (None, "") else None


def active_sources(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """A region's publishing systems that hold meetings inside its window: not switched off
    (`enabled: false`, e.g. Pohjanmaa's Swedish duplicate host, §1) and not retired before the
    region's `since` (Pohjois-Pohjanmaa's Tweb, valid to 2025-05-31). Dates as ISO strings."""
    since = str(raw.get("since") or REGION_SINCE)
    out = []
    for src in raw.get("sources") or []:
        if src.get("enabled") is False:
            continue
        valid_to = _iso(src.get("valid_to"))
        if valid_to and valid_to < since:
            continue
        out.append(
            {
                **{k: v for k, v in src.items() if k not in ("valid_from", "valid_to")},
                "valid_from": _iso(src.get("valid_from")),
                "valid_to": valid_to,
            }
        )
    return out


def load_regions(config_dir: Path = CONFIG_DIR) -> dict[str, CityConfig]:
    """The 21 wellbeing services counties from config/regions.yaml (PLAN.md §23.2). `adapter` is the
    current source's (the one with no `valid_to`); `base_urls` lists every active source's host;
    `extra["sources"]` keeps the sources with their windows for the adapter (kunta.adapters)."""
    if not (config_dir / "regions.yaml").exists():
        return {}
    from .registry import host_of, provider_of

    raw = _load("regions.yaml", config_dir).get("regions") or {}
    out: dict[str, CityConfig] = {}
    for rid, r in raw.items():
        sources = active_sources(r)
        current = next((s for s in sources if not s["valid_to"]), sources[0] if sources else None)
        extra = {k: v for k, v in r.items() if k not in _REGION_KNOWN}
        extra["since"] = str(r.get("since") or REGION_SINCE)
        extra["sources"] = sources
        if current:
            extra["provider"] = provider_of(host_of(current["base_url"]))
        out[rid] = CityConfig(
            id=rid,
            name_fi=r["name_fi"],
            name_sv=r.get("name_sv"),
            enabled=bool(r.get("enabled", True)) and current is not None,
            adapter=current["adapter"] if current else "none",
            base_urls=[s["base_url"] for s in sources],
            reason=r.get("reason") or (None if current else "no_source"),
            extra=extra,
            kind=REGION,
        )
    return out


def load_places(config_dir: Path = CONFIG_DIR, kind: str = MUNICIPALITY) -> dict[str, CityConfig]:
    """Places of one kind (`municipality`, `region`) or `all` (municipalities first). The default
    stays municipalities, so code that iterates places is unchanged by the regions (§23.2)."""
    if kind == MUNICIPALITY:
        return load_cities(config_dir)
    if kind == REGION:
        return load_regions(config_dir)
    if kind != "all":
        raise ConfigError(f"unknown place kind {kind!r} (municipality, region or all)")
    municipalities, regions = load_cities(config_dir), load_regions(config_dir)
    clash = sorted(set(municipalities) & set(regions))
    if clash:
        raise ConfigError(f"config/regions.yaml reuses municipality ids: {', '.join(clash)}")
    return {**municipalities, **regions}


def load_place(city: str, config_dir: Path = CONFIG_DIR) -> CityConfig | None:
    """A municipality or a region by id, or None."""
    return load_cities(config_dir).get(city) or load_regions(config_dir).get(city)


def require_enabled(city: str, config_dir: Path = CONFIG_DIR) -> CityConfig:
    cfg = load_place(city, config_dir)
    if cfg is None:
        raise ConfigError(f"unknown city {city!r}")
    if not cfg.enabled:
        where = "config/regions.yaml" if cfg.is_region else "config/municipalities.yaml"
        raise ConfigError(f"{city} is disabled ({cfg.reason}); see {where}")
    return cfg
