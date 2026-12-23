# Facebook GQL Scraper Sandbox

Local sandbox for trying [`XD-MHLOO/facebook-gql-scraper`](https://github.com/XD-MHLOO/facebook-gql-scraper).

## Setup

This workspace is managed with `uv` (Python 3.12) and pins `facebook-gql-scraper==0.13.0` because `v0.14.0` currently has an upstream `ImportError` (`CaptchaSolvingFailedError` was renamed to `CaptchaFailedToSolveError` in `exceptions.py` without updating `facebookGraphql.py`).

## Web Workbench & REST API (Recommended)

Start locally:

```powershell
uv run python app.py
```

- **Web Workbench:** http://127.0.0.1:8765
- **OpenAPI / Swagger Docs:** http://127.0.0.1:8765/docs
- **Docker & Server API Deployment:** see [DEPLOYMENT.md](DEPLOYMENT.md)

Supports Groups, Profiles/Pages (with About/Contacts & Followers/Followees), Posts/Reels, Search, Ad Library, and Marketplace — with live SSE streaming, Stop/Resume ("Load More") pagination, keyword/lead filtering, runtime Cookies modal, delay/proxy controls, and JSON/CSV export.

## CLI Quick Usage

### 1. Anonymous test (public profiles)

```powershell
uv run python demo.py profile Ishowspeed --limit 5 --out output/profile_sample.json
```

### 2. Group scraping (requires cookies)

Facebook restricts group GraphQL endpoints to authenticated sessions (`LoginRequiredError` in anonymous mode).

1. Export your Facebook session cookies as JSON (for example via **Cookie-Editor** or **EditThisCookie V3**) and save them as `facebook_cookies.json` in this folder (already listed in `.gitignore`).
2. Run:

```powershell
# By group ID or groupname
uv run python demo.py group 2781022932139267 --cookies facebook_cookies.json --limit 10 --out output/group_sample.json

# Include sample comments and members
uv run python demo.py group workingmemes --cookies facebook_cookies.json --limit 5 --comments 3 --members 5 --out output/group_sample.json
```

### 3. Search & Ad Library

```powershell
uv run python demo.py search "python" --type group --cookies facebook_cookies.json --limit 5
uv run python demo.py ads "iphone" --country ALL --status ACTIVE --limit 5
```

> **Note on first-run speed:** The first time a GraphQL operation runs, `facebook-gql-scraper` scans Facebook's JS bundles via `mini-racer` (V8) to discover the latest `doc_id` and caches it in `facebook_state.json`. `demo.py` uses `FastOperationDiscovery` (concurrent bundle fetching + target-only V8 collection) so even large operations (~2,000 bundles) finish much faster on a cold cache, and subsequent runs reuse `facebook_state.json` directly.
