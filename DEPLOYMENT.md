# Docker Deployment & REST API Guide

This service packages **both** the interactive Web Workbench (`/`) and a versioned REST/SSE API (`/api/v1/*`, Swagger UI at `/docs`) inside a single lightweight Python 3.12 + V8 (`mini-racer`) Docker container.

---

## 1. Deploy with Docker Compose

```bash
# 1. Copy environment template and set a strong API_KEY
cp .env.example .env
nano .env

# 2. Create persistent data folder (stores facebook_cookies.json & doc_id cache)
mkdir -p data

# Optional: pre-seed your local doc_id cache so the server skips cold-cache discovery
# cp facebook_state.json data/facebook_state.json

# 3. Build and launch
docker compose up -d --build

# 4. Verify health
curl http://127.0.0.1:8765/health
```

- **Web Workbench (EN / AR):** `http://<server-ip>:8765/` and `http://<server-ip>:8765/ar`
- **Interactive Swagger / OpenAPI Docs:** `http://<server-ip>:8765/docs`
- **Persistent state:** `./data:/data` holds `accounts.json`, `facebook_cookies.json`, and `facebook_state.json` across container rebuilds.

> **Security tip:** On a public VPS, always set `API_KEY` in `.env` and put the container behind HTTPS (Caddy, Nginx, or Cloudflare Tunnel) with `BIND_HOST=127.0.0.1`.

---

## 2. Authentication Header

When `API_KEY` is set in `.env`, include one of:

```bash
-H "X-API-Key: YOUR_API_KEY"
# or
-H "Authorization: Bearer YOUR_API_KEY"
```

*(For browser SSE streams and download links, `?api_key=YOUR_API_KEY` is also supported; `/health` stays public for Docker/load-balancer checks.)*

---

## 3. Managing & Verifying Facebook Cookies (Single-User & Multi-User)

### Validate & Verify Cookies Live (`POST /api/v1/cookies/verify`)
Checks both format (accepts **Cookie-Editor JSON array**, **`{"c_user": "...", "xs": "..."}`**, or **raw `Cookie:` header string**) and sends one live check to Facebook to detect `valid`, `expired`, or `checkpoint`:

```bash
# Verify pasted cookies before using/saving them
curl -X POST "http://127.0.0.1:8765/api/v1/cookies/verify" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{"cookies": "c_user=100000000000001; xs=27%3A...; datr=...; sb=..."}'

# Or verify the server's currently stored cookies (empty body)
curl -X POST "http://127.0.0.1:8765/api/v1/cookies/verify" \
  -H "X-API-Key: YOUR_API_KEY"
```

### Multi-Account Cookie Manager & Auto-Rotate (`/api/v1/accounts`)
Save multiple Facebook cookie accounts (each with its own optional label, browser User-Agent, and dedicated proxy), switch between them, verify each one live, delete accounts individually, or enable **Auto-Rotate (`"auto"`)** for round-robin distribution + automatic failover when an account expires or gets rate-limited:

```bash
# List saved accounts (metadata & health only — raw cookies & proxy passwords are never returned)
curl -H "X-API-Key: YOUR_API_KEY" "http://127.0.0.1:8765/api/v1/accounts"

# Add or update a named account (accepts Cookie-Editor JSON array, dict, or raw Cookie header)
curl -X POST "http://127.0.0.1:8765/api/v1/accounts" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{
    "label": "Account 1",
    "proxy": "http://user:pass@proxy-host:port",
    "cookies": "c_user=100000000000001; xs=27%3A...; datr=...; sb=...",
    "set_active": true
  }'

# Enable round-robin Auto-Rotate + automatic failover (or pass a specific "acc_<uid>")
curl -X POST "http://127.0.0.1:8765/api/v1/accounts/active" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{"account_id": "auto"}'

# Verify a specific saved account live against Facebook
curl -X POST "http://127.0.0.1:8765/api/v1/accounts/acc_100000000000001/verify" \
  -H "X-API-Key: YOUR_API_KEY"

# Delete a specific saved account
curl -X DELETE "http://127.0.0.1:8765/api/v1/accounts/acc_100000000000001" \
  -H "X-API-Key: YOUR_API_KEY"
```

Pass `"account_id": "auto"` (or a specific `"acc_<uid>"`) on `POST /api/v1/scrape` or `POST /api/v1/jobs` to override the active account for a single request.

### Save Default Server Cookies (Legacy Shortcut — `POST /api/v1/cookies`)
```bash
curl -X POST "http://127.0.0.1:8765/api/v1/cookies" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d @facebook_cookies.json
```

### Multi-User / SaaS Usage (Per-Request Isolated Cookies)
Pass `cookies` directly inside `POST /api/v1/scrape` (or `POST /api/v1/jobs`). They stay **strictly in memory** for that request only—never written to disk, never mixed with another user's `fb_dtsg`, and scrubbed on completion:

```bash
curl -X POST "http://127.0.0.1:8765/api/v1/scrape" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{
    "input": "https://www.facebook.com/groups/YOUR_PRIVATE_GROUP_ID",
    "limit": 10,
    "delay_sec": 2.0,
    "proxy": "http://user:pass@residential-proxy:port",
    "cookies": "c_user=100000000000001; xs=27%3A...; datr=...; sb=..."
  }'
```

---

## 4. REST API Reference

### A. Synchronous Scrape — `POST /api/v1/scrape` (Best for n8n, scripts, backends)

Runs the scrape and returns metadata, items, and `next_cursor_state` in one JSON response.

#### Scrape a Facebook Group (with comments + pacing delay)
```bash
curl -X POST "http://127.0.0.1:8765/api/v1/scrape" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{
    "input": "https://www.facebook.com/groups/2781022932139267",
    "limit": 10,
    "comments_limit": 3,
    "include_replies": false,
    "delay_sec": 1.0,
    "use_cookies": true
  }'
```

#### Paginate to the Next Batch (Resume Cursor)
Pass `next_cursor_state` from the previous response back as `cursor_state`:
```bash
curl -X POST "http://127.0.0.1:8765/api/v1/scrape" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{
    "input": "https://www.facebook.com/groups/2781022932139267",
    "limit": 10,
    "cursor_state": { "...": "paste next_cursor_state from previous response" }
  }'
```

#### Scrape Marketplace Search
```bash
curl -X POST "http://127.0.0.1:8765/api/v1/scrape" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{
    "input": "iphone 15",
    "mode": "marketplace",
    "limit": 10,
    "marketplace_lat": 30.0444,
    "marketplace_lng": 31.2357,
    "marketplace_radius_km": 100,
    "marketplace_sort_by": "CREATION_TIME_DESCEND"
  }'
```

#### Scrape a Profile (About, Contacts, Posts & Followers)
```bash
curl -X POST "http://127.0.0.1:8765/api/v1/scrape" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{
    "input": "https://www.facebook.com/Ishowspeed",
    "limit": 5,
    "followers_limit": 0
  }'
```

---

### B. Async Jobs + Live SSE + CSV/JSON Export (Best for large scrapes)

1. **Start job:** `POST /api/v1/jobs` → returns `{"job_id": "...", "parsed": {...}}`
2. **Stream live events (SSE):** `GET /api/v1/jobs/{job_id}/stream`
3. **Poll status & results:** `GET /api/v1/jobs/{job_id}`
4. **Stop mid-run (keeps collected items):** `POST /api/v1/jobs/{job_id}/stop`
5. **Download results:**
   - JSON: `GET /api/v1/jobs/{job_id}/export?format=json`
   - Excel-ready UTF-8 CSV: `GET /api/v1/jobs/{job_id}/export?format=csv`
