"""Adapter registry keyed by the `adapter` value in config/cities.yaml."""

from __future__ import annotations

import datetime as dt

from ..config import CityConfig, require_enabled
from ..http import PoliteClient
from .base import Adapter, NotEnabled
from .casem import CasemAdapter
from .dynasty import DynastyAdapter
from .helsinki import HelsinkiAdapter
from .mfiles import MFilesAdapter
from .sources import MultiSourceAdapter, Source
from .turku import TurkuAdapter
from .tweb import TwebAdapter

ADAPTERS = {
    "helsinki": HelsinkiAdapter,
    "dynasty": DynastyAdapter,
    "casem": CasemAdapter,
    "tweb": TwebAdapter,
    "turku": TurkuAdapter,
    "mfiles": MFilesAdapter,
}


def adapter_for(city: str, client: PoliteClient) -> Adapter:
    """Build the adapter for an enabled city. Disabled cities raise before any fetch."""
    try:
        cfg = require_enabled(city)
    except Exception as exc:
        raise NotEnabled(str(exc)) from exc
    return build_adapter(city, cfg, client)


def build_adapter(city: str, cfg: CityConfig, client: PoliteClient) -> Adapter:
    """The adapter for one municipality's config, enabled or not. Only `adapter_for` (crawls) and
    the robots audit (listing pages of hosts that allow them) call this.

    A region (PLAN.md §23.2) builds one adapter per active source; a region that changed host
    gets a MultiSourceAdapter that gives each source its part of the time window."""
    sources = cfg.extra.get("sources")
    if not sources:
        return _one(city, cfg.adapter, cfg.base_urls[0], cfg.extra, client)
    built = [
        Source(
            adapter=_one(city, s["adapter"], s["base_url"], {**cfg.extra, **s}, client),
            base_url=s["base_url"],
            valid_from=dt.date.fromisoformat(s["valid_from"]) if s.get("valid_from") else None,
            valid_to=dt.date.fromisoformat(s["valid_to"]) if s.get("valid_to") else None,
        )
        for s in sources
    ]
    if len(built) == 1 and built[0].valid_from is None:
        return built[0].adapter
    return MultiSourceAdapter(city, built)


def _one(city: str, name: str, base_url: str, extra: dict, client: PoliteClient) -> Adapter:
    adapter = ADAPTERS[name](client, base_url)
    adapter.city = city
    if hasattr(adapter, "configure"):
        adapter.configure(extra)
    return adapter


__all__ = ["ADAPTERS", "Adapter", "NotEnabled", "adapter_for", "build_adapter"]
