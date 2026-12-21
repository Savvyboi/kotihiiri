# Kotihiiri

What the city councils of Finland's six largest cities decide, how members vote and what they
say. A static site on Cloudflare R2 (kotihiiri.eu), fed by a polite weekly scraper. Inspired by
[mijnkamer.be](https://mijnkamer.be/), adapted from the Belgian parliament to Finnish city
councils (kaupunginvaltuusto), boards and committees.

**The build spec is [PLAN.md](PLAN.md).** Hard constraints are in §2; milestones in §15.

## Status

| Milestone | State |
|---|---|
| M0 Skeleton: package, polite HTTP client, models, IDs, deterministic JSON, CI | done |
| Basic site: Astro, city themes, Finnish i18n, city/body/meeting/item pages, search | done (ahead of M7) |
| M1 Helsinki adapter, weekly crawl | done; live since 2026-10-12 |
| Swedish and English UI, vote cards, members, city arms and photos | done |
| M2 Espoo adapter (Dynasty pages, Cloudmeeting vote PDFs) | live since 2026-10-13 |
| M3 Tampere adapter (CaseM pages, inline votes) | live since 2026-10-13 |
| M4 Vantaa … M8 operations | not started |
| AI briefs of meetings, items and votes (PLAN.md §20) | `kunta briefs`, run from `scripts/crawl_local.py` |
| Council initiatives with authors and signers (PLAN.md §21) | `kunta council-initiatives` + `kunta council-signers`, weekly after `kunta people` |

Oulu and the robots-blocked registry municipalities are crawled under the robots override in `config/project.yaml` (PLAN.md §2.1 rule 1b). Turku is in the override too and is read through the public JSON API behind paatokset.turku.fi. Its hosts do not answer GitHub's servers, so the weekly workflow skips it and `python scripts/crawl_local.py turku` crawls it from a home connection and pushes the data.

## Layout

```
config/          project settings, cities, per-city body overrides, takedowns
kunta/           Python package (scraper + CLI); adapters are stubs until their milestone
data/            canonical committed JSON (empty until M1)
site/            Astro site; reads ../config and ../data at build time
site/demo-data/  fictional dataset for previews and CI (marked with a DEMO file)
tests/           pytest suite
```

## Python

```sh
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
pytest && ruff check .
kunta stats
kunta validate
```

`kunta crawl` refuses to run until `site_domain` and `contact_email` are set in
`config/project.yaml`, because both go into the User-Agent (PLAN.md §2.1).

## Site

```sh
cd site
npm ci
npm run dev                            # uses ../data (empty pages until M1)
KUNTA_DATA_DIR=demo-data npm run dev   # fictional demo data, with a banner saying so
npm run build                          # static build + Pagefind index in site/dist
```

Regenerate the demo data with `python scripts/make_demo_data.py`.

### Languages

The interface is in Finnish (site root), Swedish (`/sv/`) and English (`/en/`); city documents are
shown as the city publishes them. UI strings live in `site/src/i18n/{fi,sv,en}.ts` (the `Dict` type
forces the same keys). Pages live under `site/src/pages/[...lang]/` and are built once per locale,
except item pages: there are thousands of them, so they are built once at the Finnish path and
translated client-side when opened with `?lang=sv` or `?lang=en` (`SharedI18n.astro`). Without
JavaScript they stay in Finnish.

### City themes

Each city page sets `data-city` on `<html>`; its colours and header drawing are the koti look
(`site/KOTI.md`, `site/src/lib/koti.ts`), served per municipality as `/koti/<id>.css`. Coats of arms and hero photos come from Wikimedia Commons:
`config/images.yaml` names them, `.github/workflows/city-images.yml` runs
`scripts/fetch_city_images.py` on the branch that changes the config and commits the files to
`site/public/images/cities/` with source, author and licence in `site/src/data/city-images.json`
(also listed on `/tietoa/`). Arms come from each city's Wikidata item; photos are pinned files
whose Commons licence is public domain or CC0.

| City | Palette | Photo |
|---|---|---|
| Helsinki | blue `#0000bf`, gold | Helsinki Cathedral |
| Espoo | forest green `#00664a`, amber | Dipoli, Otaniemi |
| Tampere | brick red `#8c2318`, navy | Tammerkoski |
| Vantaa | river teal `#006b7a`, coral | St Lawrence's Church |
| Oulu | tar navy `#1b2a41`, aurora green | Market square |
| Turku | crimson `#9e1b32`, gold | Aura river, Martinsilta and the Cathedral |

### Votes, members and parties

`/{city}/aanestykset/` shows every vote as a card (one page per year, filterable by body and
result). Body pages list who sits on the body and the party presence. Until the roster scraper
lands (PLAN.md §8, M5) both are derived from vote records in `site/src/lib/people.ts`: council
seats per group come from the latest council vote, and the members are the people who took part in
the most votes of the current term; other bodies list everyone seen in their votes, with the
council group where the person is a councillor.

## Deployment

`.github/workflows/pages.yml` builds `site/` and uploads it to the R2 bucket `kotihiiri-site`, served at
https://kotihiiri.eu/, on every push to `main`. GitHub Pages (source "GitHub Actions") only serves a
redirect from the old `savvyboi.github.io/kotihiiri/` addresses to the same path on kotihiiri.eu.

## Installable app (PWA)

The site installs as an app (`site/public/site.webmanifest`: standalone window, shortcuts to
meetings, votes, map and search) and works offline through a service worker (`site/public/sw.js`,
registered by production builds only). Nothing is downloaded ahead of time except the offline page
`/ei-yhteytta/` and the files it needs: pages are fetched from the network first and kept as the
reader opens them (the latest 80), content-hashed files are served from the cache, images are
refreshed in the background. JSON, CSV and feeds always go to the network. Offline, a page the reader
has opened comes from the cache and any other shows the offline page, which lists the saved ones.
`site/scripts/sw.mjs` writes the offline page's files and a version hash into `dist/sw.js` after the
build, so a changed worker or offline page replaces the old caches, and an unchanged build writes the
same file.

## Search engines and AI search

Every page names its canonical URL on `https://{site_domain}/` (config/project.yaml), whichever host
the build is for; builds for any other origin (GitHub Pages, previews) are `noindex`. Pages carry
`hreflang` alternates, Open Graph tags and schema.org JSON-LD (`site/src/lib/seo.ts`): Organization
and WebSite on the home page, BreadcrumbList on every page with a breadcrumb, GovernmentOrganization
for municipalities and bodies, Event for meetings, Article for agenda items, Person for officials
and Dataset on `/data/`. `/robots.txt` welcomes all crawlers including named AI crawlers,
`/llms.txt` describes the site for language models, and `site/scripts/sitemaps.mjs` writes one
sitemap per municipality plus `/sitemap-index.xml` after the Astro build.

## Licence

Normalized data: CC BY 4.0, attributing the cities as source (PLAN.md §17). Code licence not yet chosen.
