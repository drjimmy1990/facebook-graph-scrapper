"""FastAPI REST API + SSE Web Workbench for facebook-gql-scraper.

Local run:
    uv run python app.py
    -> http://127.0.0.1:8765  (Web UI)
    -> http://127.0.0.1:8765/docs  (OpenAPI / Swagger)

Docker / Server env vars:
    HOST=0.0.0.0
    PORT=8000
    DATA_DIR=/data
    API_KEY=<optional secret key protecting /api/*>
    CORS_ORIGINS=*
    DEFAULT_PROXY=<optional http/socks proxy>
    FACEBOOK_COOKIES_JSON=<optional initial cookies JSON array>
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import hmac
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Literal
import uuid

import anyio
import facebook_gql_scraper as fgs
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.security import APIKeyHeader, APIKeyQuery, HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from accounts_store import (
    DEFAULT_ACCOUNTS_FILE,
    add_or_update_account,
    delete_account,
    list_accounts,
    set_active_account,
    verify_stored_account,
)
from scraper_core import (
    DEFAULT_COOKIES_FILE,
    DEFAULT_STATE_FILE,
    ScrapeCancelled,
    delete_cookies_file,
    export_items_to_csv,
    get_stored_user_agent,
    get_workspace_status,
    parse_target,
    run_scrape,
    save_cookies_payload,
    verify_cookies_live,
)


BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"


def _data_dir() -> Path:
    raw = (os.getenv("DATA_DIR") or "").strip()
    return Path(raw).resolve() if raw else BASE_DIR


def cookies_path() -> Path:
    return _data_dir() / DEFAULT_COOKIES_FILE.name


def accounts_path() -> Path:
    return _data_dir() / DEFAULT_ACCOUNTS_FILE.name


def state_path() -> Path:
    return _data_dir() / DEFAULT_STATE_FILE.name


def configured_api_key() -> str:
    return (os.getenv("API_KEY") or "").strip()


api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False, scheme_name="X-API-Key")
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")
api_key_query_scheme = APIKeyQuery(name="api_key", auto_error=False, scheme_name="ApiKeyQuery")


def require_api_key(
    x_api_key: str | None = Security(api_key_header_scheme),
    bearer: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    api_key: str | None = Security(api_key_query_scheme),
) -> None:
    expected = configured_api_key()
    if not expected:
        return
    token = x_api_key or (bearer.credentials.strip() if bearer and bearer.credentials else None) or api_key
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key. Provide 'X-API-Key' header or 'Authorization: Bearer <key>'.",
        )


class ParseRequest(BaseModel):
    input: str = Field(default="", description="Facebook URL, ID, username, or search keyword.")
    mode: str | None = Field(default=None, description="Optional override: auto|group|profile|post|search|ads|marketplace")


class ScrapeRequest(BaseModel):
    input: str = Field(..., description="Facebook URL, ID, username, or search query.")
    mode: Literal["auto", "group", "profile", "post", "search", "ads", "marketplace"] = Field(
        default="auto",
        description="Target mode. Leave as 'auto' to infer from the URL.",
    )
    use_cookies: bool = Field(
        default=True,
        description="Authenticate with saved cookie accounts (ignored when per-request `cookies` is provided).",
    )
    account_id: str | None = Field(
        default=None,
        description="Optional saved account ID from GET /api/v1/accounts, 'auto' for round-robin + failover, or omit to use the active account.",
    )
    cookies: Any | None = Field(
        default=None,
        description=(
            "Optional per-request Facebook cookies for multi-user / SaaS usage (isolated in RAM, never saved to disk). "
            "Accepts Cookie-Editor JSON array, {\"c_user\": \"...\", \"xs\": \"...\"} dict, or raw Cookie header string."
        ),
    )
    limit: int = Field(default=10, ge=0, le=200, description="Max primary items to fetch (posts/results/ads/listings).")
    comments_limit: int = Field(default=0, ge=0, le=100, description="Max comments per post (or for single-post mode).")
    include_replies: bool = Field(default=False, description="Fetch up to 3 replies per comment.")
    members_limit: int = Field(default=0, ge=0, le=200, description="Max group members to fetch (group mode).")
    reactors_limit: int = Field(default=0, ge=0, le=200, description="Max post reactors to fetch (post mode).")
    followers_limit: int = Field(default=0, ge=0, le=200, description="Max profile followers to fetch (profile mode).")
    followees_limit: int = Field(default=0, ge=0, le=200, description="Max profile followees to fetch (profile mode).")
    full_metadata: bool = Field(default=False, description="Fetch full per-item metadata (extra GraphQL call per item).")
    feed_kind: Literal["posts", "photos", "videos"] = Field(default="posts", description="Feed tab for groups/profiles.")
    filter_type: Literal["group", "profile", "page", "post", "all"] = Field(
        default="group",
        description="Filter type for general Facebook search.",
    )
    exact_match: bool = Field(default=False, description="Exact match toggle for general search.")
    country: str = Field(default="ALL", description="ISO country code (e.g. EG, US, SA) or ALL for Ad Library.")
    status: Literal["ALL", "ACTIVE", "INACTIVE"] = Field(default="ACTIVE", description="Ad Library status filter.")
    page_id: str = Field(default="0", description="Specific Facebook Page ID for Ad Library ('0' = all pages).")
    marketplace_lat: float | None = Field(default=30.0444, description="Marketplace search center latitude.")
    marketplace_lng: float | None = Field(default=31.2357, description="Marketplace search center longitude.")
    marketplace_radius_km: int = Field(default=100, ge=1, le=1000, description="Marketplace search radius in km.")
    marketplace_price_min: int = Field(default=0, ge=0, description="Marketplace min price.")
    marketplace_price_max: int | None = Field(default=None, ge=0, description="Marketplace max price.")
    marketplace_condition: str | None = Field(
        default=None,
        description="Optional Marketplace condition: new | used_like_new | used_good | used_fair",
    )
    marketplace_last_n_days: int | None = Field(default=None, ge=1, le=365, description="Marketplace recency window.")
    marketplace_sort_by: str | None = Field(
        default=None,
        description="CREATION_TIME_DESCEND | PRICE_ASCEND | PRICE_DESCEND | DISTANCE_ASCEND",
    )
    delay_sec: float = Field(
        default=0.0,
        ge=0.0,
        le=30.0,
        description="Optional pacing delay in seconds between GraphQL requests (randomized with ±35% jitter).",
    )
    proxy: str | None = Field(default=None, description="Optional proxy URL (e.g. http://user:pass@host:port).")
    user_agent: str | None = Field(
        default=None,
        description="Optional browser User-Agent matching the cookie session (auto-uses stored browser UA if omitted).",
    )
    cursor_state: dict[str, Any] | None = Field(
        default=None,
        description="Opaque pagination cursor from previous response's next_cursor_state to load the next page.",
    )


class AccountCreateRequest(BaseModel):
    label: str | None = Field(default=None, description="Friendly name for this Facebook account (e.g. 'Main Account 1').")
    cookies: Any = Field(..., description="Cookie-Editor JSON array, {\"c_user\": \"...\", \"xs\": \"...\"} dict, or raw Cookie header string.")
    proxy: str | None = Field(default=None, description="Optional dedicated proxy URL for this account.")
    user_agent: str | None = Field(default=None, description="Optional browser User-Agent matching this account.")
    set_active: bool = Field(default=True, description="Make this account the active session after saving.")


class ActiveAccountRequest(BaseModel):
    account_id: str = Field(..., description="Saved account ID (e.g. 'acc_100000000000001') or 'auto' for round-robin auto-rotation.")


class SyncScrapeRequest(ScrapeRequest):
    timeout_sec: int = Field(default=180, ge=5, le=600, description="Max seconds to wait before returning 504.")


@dataclass
class ScrapeJob:
    job_id: str
    config: dict[str, Any]
    parsed: dict[str, Any]
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    status: str = "running"  # running | done | stopped | error
    cancel_event: threading.Event = field(default_factory=threading.Event)
    cond: threading.Condition = field(default_factory=threading.Condition)
    events: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] | None = None
    items: list[dict[str, Any]] = field(default_factory=list)
    next_cursor_state: dict[str, Any] | None = None
    account_used: dict[str, Any] | None = None
    error: dict[str, Any] | None = None

    def push_event(self, event: dict[str, Any]) -> None:
        enriched = {**event, "ts": round(time.time() - self.started_at, 2)}
        with self.cond:
            if event.get("type") == "metadata":
                self.metadata = event.get("metadata")
            elif event.get("type") == "item":
                self.items.append(event.get("item"))
            self.events.append(enriched)
            self.cond.notify_all()

    def mark_terminal(self, status: str, event: dict[str, Any], next_cursor_state: dict[str, Any] | None = None) -> None:
        now = time.time()
        enriched = {
            **event,
            "has_more": next_cursor_state is not None,
            "next_cursor_state": next_cursor_state,
            "ts": round(now - self.started_at, 2),
        }
        with self.cond:
            self.status = status
            self.finished_at = now
            self.next_cursor_state = next_cursor_state
            if status == "error":
                self.error = event
            self.events.append(enriched)
            self.cond.notify_all()

    def next_events(self, cursor: int, timeout: float = 15.0) -> tuple[list[dict[str, Any]], bool]:
        with self.cond:
            if cursor >= len(self.events) and self.status == "running":
                self.cond.wait(timeout=timeout)
            batch = self.events[cursor:]
            is_finished = self.status != "running" and (cursor + len(batch)) >= len(self.events)
            return batch, is_finished

    def export_payload(self) -> dict[str, Any]:
        with self.cond:
            end_ts = self.finished_at or time.time()
            return {
                "ok": self.status in {"done", "stopped"},
                "job_id": self.job_id,
                "status": self.status,
                "elapsed_sec": round(end_ts - self.started_at, 2),
                "parsed": self.parsed,
                "metadata": self.metadata,
                "items_count": len(self.items),
                "items": list(self.items),
                "has_more": self.next_cursor_state is not None,
                "next_cursor_state": self.next_cursor_state,
                "account_used": self.account_used,
                "error": self.error,
            }


def _classify_http_error(exc: Exception) -> tuple[int, str | None]:
    if isinstance(exc, fgs.LoginRequiredError):
        return 401, "Facebook requires an authenticated session for this target. Upload valid cookies via POST /api/v1/cookies."
    if isinstance(exc, fgs.SessionExpiredError):
        return 401, "Your Facebook session cookies expired. Paste fresh cookies via the Cookies button or POST /api/v1/cookies."
    if isinstance(exc, fgs.RateLimitExceededError):
        return 429, "Facebook rate-limited requests. Add a delay_sec (e.g. 2.0), lower limit, or use a proxy."
    if isinstance(exc, fgs.FacebookNotFoundError):
        return 404, "Target not found or inaccessible with the current session."
    if isinstance(exc, FileNotFoundError):
        return 400, "No facebook_cookies.json stored yet. Upload cookies or set use_cookies=false for anonymous mode."
    if isinstance(exc, KeyError):
        return 404, "Saved cookie account not found. List available accounts via GET /api/v1/accounts."
    if isinstance(exc, ValueError):
        return 400, None
    return 502, None


class JobManager:
    def __init__(self, max_jobs: int = 50, max_concurrent: int = 4):
        self._lock = threading.Lock()
        self._jobs: dict[str, ScrapeJob] = {}
        self._max_jobs = max_jobs
        self._sem = threading.Semaphore(max_concurrent)

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.status == "running")

    def create_and_start(self, req: ScrapeRequest) -> ScrapeJob:
        mode_override = None if req.mode == "auto" else req.mode
        parsed = parse_target(req.input, mode_override=mode_override)
        if not parsed.target and parsed.mode != "ads":
            raise HTTPException(status_code=400, detail="Please enter a Facebook URL, ID, username, or search query.")

        job_id = uuid.uuid4().hex[:10]
        job = ScrapeJob(
            job_id=job_id,
            config=req.model_dump(),
            parsed=parsed.to_dict(),
        )
        with self._lock:
            self._jobs[job_id] = job
            if len(self._jobs) > self._max_jobs:
                # Prefer evicting finished jobs first
                removable = next((k for k, v in self._jobs.items() if k != job_id and v.status != "running"), None)
                if removable:
                    self._jobs.pop(removable, None)

        thread = threading.Thread(target=self._worker, args=(job,), daemon=True, name=f"scrape-{job_id}")
        thread.start()
        return job

    def get(self, job_id: str) -> ScrapeJob:
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
        return job

    def stop(self, job_id: str) -> ScrapeJob:
        job = self.get(job_id)
        if job.status == "running":
            job.cancel_event.set()
            job.push_event({"type": "log", "message": "Stop requested — halting cleanly…"})
        return job

    def _worker(self, job: ScrapeJob) -> None:
        acquired = self._sem.acquire(timeout=120)
        if not acquired:
            job.mark_terminal(
                "error",
                {
                    "type": "error",
                    "code": "ServerBusy",
                    "message": "Server busy — too many concurrent scrape jobs.",
                    "hint": "Retry shortly or increase MAX_CONCURRENT_JOBS.",
                    "count": 0,
                    "elapsed_sec": round(time.time() - job.started_at, 2),
                },
            )
            return

        try:
            res = run_scrape(
                job.config,
                cancel_event=job.cancel_event,
                emit=job.push_event,
                cookies_file=cookies_path(),
                state_file=state_path(),
                accounts_file=accounts_path(),
            )
            elapsed = round(time.time() - job.started_at, 2)
            job.account_used = res.get("account_used")
            job.mark_terminal(
                "done",
                {
                    "type": "done",
                    "count": len(job.items),
                    "elapsed_sec": elapsed,
                    "account_used": job.account_used,
                    "message": f"Completed — collected {len(job.items)} item(s) in {elapsed}s.",
                },
                next_cursor_state=res.get("next_cursor_state"),
            )
        except ScrapeCancelled as exc:
            elapsed = round(time.time() - job.started_at, 2)
            job.mark_terminal(
                "stopped",
                {
                    "type": "stopped",
                    "count": len(job.items),
                    "elapsed_sec": elapsed,
                    "message": f"{exc} Kept {len(job.items)} collected item(s) ({elapsed}s).",
                },
                next_cursor_state=None,
            )
        except Exception as exc:
            elapsed = round(time.time() - job.started_at, 2)
            _, hint = _classify_http_error(exc)
            job.mark_terminal(
                "error",
                {
                    "type": "error",
                    "code": type(exc).__name__,
                    "message": str(exc) or type(exc).__name__,
                    "hint": hint,
                    "count": len(job.items),
                    "elapsed_sec": elapsed,
                },
            )
        finally:
            # Scrub any per-request ephemeral cookies from job memory immediately
            job.config.pop("cookies", None)
            self._sem.release()


max_concurrent = max(1, int(os.getenv("MAX_CONCURRENT_JOBS", "4")))
manager = JobManager(max_concurrent=max_concurrent)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _data_dir().mkdir(parents=True, exist_ok=True)
    # Optional env bootstrap for Docker/CI environments
    env_cookies = (os.getenv("FACEBOOK_COOKIES_JSON") or "").strip()
    if env_cookies and not cookies_path().exists():
        try:
            save_cookies_payload(env_cookies, cookies_file=cookies_path(), state_file=state_path())
        except Exception:
            pass
    yield


app = FastAPI(
    title="Facebook GQL Scraper API & Workbench",
    version="2.0.0",
    description=(
        "REST API & live SSE workbench powered by `facebook-gql-scraper`. "
        "Supports Groups, Profiles/Pages, Posts/Reels, Search, Ad Library, and Marketplace "
        "with concurrent doc_id discovery, pagination resume, CSV/JSON export, and runtime cookie updates."
    ),
    lifespan=lifespan,
)

cors_raw = (os.getenv("CORS_ORIGINS") or "*").strip()
cors_origins = ["*"] if cors_raw == "*" else [o.strip() for o in cors_raw.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


# ---------------------------------------------------------------------------
# Public Routes (UI & Health)
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
@app.get("/ar", include_in_schema=False)
def index() -> FileResponse:
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=500, detail="Frontend assets missing in web/")
    return FileResponse(index_file)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/health", tags=["System"])
def health() -> JSONResponse:
    """Docker & load-balancer health check (always public, never exposes secrets)."""
    ws = get_workspace_status(cookies_file=cookies_path(), state_file=state_path())
    acc_info = list_accounts(
        accounts_file=accounts_path(),
        legacy_cookies_file=cookies_path(),
        state_file=state_path(),
    )
    has_any_cookies = ws["has_session_cookies"] or any(a["has_session_cookies"] for a in acc_info["accounts"])
    return JSONResponse(
        {
            "status": "ok",
            "api_key_required": bool(configured_api_key()),
            "cookies_ready": has_any_cookies,
            "accounts_count": acc_info["count"],
            "active_account_id": acc_info["active_account_id"],
            "cached_ops_count": len(ws["cached_operations"]),
            "active_jobs": manager.active_count(),
            "scraper_version": ws["scraper_version"],
        }
    )


# ---------------------------------------------------------------------------
# Workspace Status, Multi-Account Manager & Legacy Cookie Management
# ---------------------------------------------------------------------------

def _extract_browser_ua(request: Request | None) -> str | None:
    if request is None:
        return None
    ua = (request.headers.get("user-agent") or "").strip()
    return ua if ua.startswith("Mozilla/5.0") else None


@app.get("/api/v1/status", tags=["System"], dependencies=[Depends(require_api_key)])
@app.get("/api/status", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_status() -> JSONResponse:
    ws = get_workspace_status(cookies_file=cookies_path(), state_file=state_path())
    acc_info = list_accounts(
        accounts_file=accounts_path(),
        legacy_cookies_file=cookies_path(),
        state_file=state_path(),
    )
    active_id = acc_info["active_account_id"]
    active_acc = next((a for a in acc_info["accounts"] if a["id"] == active_id), None)
    if acc_info["count"] > 0:
        ws["cookies_present"] = True
        ws["has_session_cookies"] = any(a["has_session_cookies"] for a in acc_info["accounts"])
        if active_acc:
            ws["cookie_count"] = active_acc["cookie_count"]
    ws["accounts_count"] = acc_info["count"]
    ws["active_account_id"] = active_id
    ws["active_account_label"] = active_acc["label"] if active_acc else ("auto" if active_id == "auto" else None)
    ws["auto_rotate"] = acc_info["auto_rotate"]
    ws["accounts"] = acc_info["accounts"]
    ws["api_key_required"] = bool(configured_api_key())
    ws["active_jobs"] = manager.active_count()
    ws["user_agent_matched"] = bool(
        (active_acc and active_acc.get("user_agent_matched")) or get_stored_user_agent(state_path())
    )
    return JSONResponse(ws)


@app.get("/api/v1/accounts", tags=["Accounts"], dependencies=[Depends(require_api_key)])
def api_list_accounts() -> JSONResponse:
    """List all saved Facebook cookie accounts (metadata & health only — never returns raw cookies)."""
    return JSONResponse(
        list_accounts(
            accounts_file=accounts_path(),
            legacy_cookies_file=cookies_path(),
            state_file=state_path(),
        )
    )


@app.post("/api/v1/accounts", tags=["Accounts"], dependencies=[Depends(require_api_key)])
def api_add_account(request: Request, req: AccountCreateRequest) -> JSONResponse:
    """Add or update a named Facebook cookie account (supports all 3 cookie formats)."""
    ua = req.user_agent or _extract_browser_ua(request)
    try:
        info = add_or_update_account(
            req.cookies,
            label=req.label,
            user_agent=ua,
            proxy=req.proxy,
            set_active=req.set_active,
            accounts_file=accounts_path(),
            legacy_cookies_file=cookies_path(),
            state_file=state_path(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(info)


@app.post("/api/v1/accounts/active", tags=["Accounts"], dependencies=[Depends(require_api_key)])
def api_set_active_account(req: ActiveAccountRequest) -> JSONResponse:
    """Switch the active saved account or enable 'auto' round-robin rotation with failover."""
    try:
        info = set_active_account(
            req.account_id,
            accounts_file=accounts_path(),
            legacy_cookies_file=cookies_path(),
            state_file=state_path(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(info)


@app.post("/api/v1/accounts/{account_id}/verify", tags=["Accounts"], dependencies=[Depends(require_api_key)])
async def api_verify_account(account_id: str, request: Request) -> JSONResponse:
    """Run a live verification check on a specific saved account and update its status badge."""
    ua = _extract_browser_ua(request)
    try:
        result = await anyio.to_thread.run_sync(
            lambda: verify_stored_account(
                account_id,
                fallback_user_agent=ua,
                accounts_file=accounts_path(),
                legacy_cookies_file=cookies_path(),
                state_file=state_path(),
            )
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(result)


@app.delete("/api/v1/accounts/{account_id}", tags=["Accounts"], dependencies=[Depends(require_api_key)])
def api_delete_account(account_id: str) -> JSONResponse:
    """Remove a specific saved cookie account."""
    try:
        info = delete_account(
            account_id,
            accounts_file=accounts_path(),
            legacy_cookies_file=cookies_path(),
            state_file=state_path(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    # If all accounts were deleted, also remove legacy facebook_cookies.json so it isn't re-migrated
    if info["remaining"] == 0 and cookies_path().exists():
        delete_cookies_file(cookies_file=cookies_path(), state_file=state_path())
    return JSONResponse(info)


@app.post("/api/v1/cookies", tags=["Session"], dependencies=[Depends(require_api_key)])
@app.post("/api/cookies", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_save_cookies(request: Request, payload: Any = Body(...)) -> JSONResponse:
    """Legacy single-session cookie save (also synced into the multi-account store)."""
    ua: str | None = None
    label: str | None = None
    proxy: str | None = None
    if isinstance(payload, dict) and "cookies" in payload:
        raw = payload.get("cookies")
        ua = payload.get("user_agent") or _extract_browser_ua(request)
        label = payload.get("label")
        proxy = payload.get("proxy")
    else:
        raw = payload
        ua = _extract_browser_ua(request)
    try:
        info = save_cookies_payload(raw, cookies_file=cookies_path(), state_file=state_path(), user_agent=ua)
        add_or_update_account(
            raw,
            label=label,
            user_agent=ua,
            proxy=proxy,
            set_active=True,
            accounts_file=accounts_path(),
            legacy_cookies_file=cookies_path(),
            state_file=state_path(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(info)


@app.post("/api/v1/cookies/verify", tags=["Session"], dependencies=[Depends(require_api_key)])
@app.post("/api/cookies/verify", include_in_schema=False, dependencies=[Depends(require_api_key)])
async def api_verify_cookies(request: Request, payload: Any = Body(default=None)) -> JSONResponse:
    """Validate cookie format AND test live against Facebook (detects valid, expired, or checkpointed sessions).

    Pass cookies in the body (JSON array, JSON object, raw Cookie header, or `{"cookies": ..., "proxy": "...", "user_agent": "..."}`),
    or send an empty body to verify the server's currently stored `facebook_cookies.json`.
    """
    proxy: str | None = None
    ua: str | None = None
    raw: Any = payload
    if isinstance(payload, dict) and ("cookies" in payload or "proxy" in payload or "user_agent" in payload) and "c_user" not in payload:
        proxy = payload.get("proxy")
        ua = payload.get("user_agent")
        raw = payload.get("cookies")

    if raw is None or raw == "" or raw == {}:
        acc_info = list_accounts(
            accounts_file=accounts_path(),
            legacy_cookies_file=cookies_path(),
            state_file=state_path(),
        )
        if acc_info["count"] > 0:
            active_id = acc_info["active_account_id"]
            target_id = (
                active_id
                if active_id and active_id != "auto"
                else acc_info["accounts"][0]["id"]
            )
            fallback_ua = ua or _extract_browser_ua(request)
            result = await anyio.to_thread.run_sync(
                lambda: verify_stored_account(
                    target_id,
                    fallback_user_agent=fallback_ua,
                    accounts_file=accounts_path(),
                    legacy_cookies_file=cookies_path(),
                    state_file=state_path(),
                )
            )
            return JSONResponse(result)

        cpath = cookies_path()
        if not cpath.exists():
            return JSONResponse(
                {
                    "valid": False,
                    "status": "missing",
                    "message": "No cookies provided and no saved accounts exist on the server yet.",
                    "user_id": None,
                    "format_detected": "none",
                    "cookie_count": 0,
                    "has_dtsg": False,
                    "errors": ["No stored cookies found."],
                    "warnings": [],
                }
            )
        raw = cpath.read_text(encoding="utf-8")
        ua = ua or get_stored_user_agent(state_path()) or _extract_browser_ua(request)
    else:
        ua = ua or _extract_browser_ua(request)

    result = await anyio.to_thread.run_sync(lambda: verify_cookies_live(raw, proxy=proxy, user_agent=ua))
    return JSONResponse(result)


@app.delete("/api/v1/cookies", tags=["Session"], dependencies=[Depends(require_api_key)])
@app.delete("/api/cookies", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_delete_cookies() -> JSONResponse:
    removed = delete_cookies_file(cookies_file=cookies_path(), state_file=state_path())
    if accounts_path().exists():
        accounts_path().unlink()
        removed = True
    return JSONResponse({"deleted": removed})


# ---------------------------------------------------------------------------
# URL Classifier
# ---------------------------------------------------------------------------

@app.post("/api/v1/parse", tags=["Scraper"], dependencies=[Depends(require_api_key)])
@app.post("/api/parse", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_parse(req: ParseRequest) -> JSONResponse:
    override = None if (not req.mode or req.mode == "auto") else req.mode
    parsed = parse_target(req.input, mode_override=override)
    return JSONResponse(parsed.to_dict())


# ---------------------------------------------------------------------------
# Synchronous REST Scrape Endpoint (ideal for n8n, curl, backend services)
# ---------------------------------------------------------------------------

@app.post("/api/v1/scrape", tags=["Scraper"], dependencies=[Depends(require_api_key)])
async def api_scrape_sync(req: SyncScrapeRequest) -> JSONResponse:
    """Run a scrape synchronously and return metadata, items, and `next_cursor_state` in a single JSON response."""
    started = time.time()
    cancel_event = threading.Event()
    logs: list[str] = []

    def _collect_log(ev: dict[str, Any]) -> None:
        if ev.get("type") in {"log", "discovery"} and ev.get("message"):
            logs.append(str(ev["message"]))

    def _run_sync() -> dict[str, Any]:
        return run_scrape(
            req.model_dump(),
            cancel_event=cancel_event,
            emit=_collect_log,
            cookies_file=cookies_path(),
            state_file=state_path(),
            accounts_file=accounts_path(),
        )

    try:
        with anyio.fail_after(req.timeout_sec):
            result = await anyio.to_thread.run_sync(_run_sync)
    except TimeoutError:
        cancel_event.set()
        return JSONResponse(
            status_code=504,
            content={
                "ok": False,
                "code": "TimeoutError",
                "message": f"Scrape exceeded timeout_sec={req.timeout_sec}s.",
                "hint": "Increase timeout_sec, lower limit, or use async POST /api/v1/jobs for long cold-cache runs.",
            },
        )
    except Exception as exc:
        status_code, hint = _classify_http_error(exc)
        return JSONResponse(
            status_code=status_code,
            content={
                "ok": False,
                "code": type(exc).__name__,
                "message": str(exc) or type(exc).__name__,
                "hint": hint,
            },
        )

    elapsed = round(time.time() - started, 2)
    return JSONResponse(
        {
            "ok": True,
            "elapsed_sec": elapsed,
            "parsed": result["parsed"],
            "metadata": result["metadata"],
            "items_count": len(result["items"]),
            "items": result["items"],
            "has_more": result.get("next_cursor_state") is not None,
            "next_cursor_state": result.get("next_cursor_state"),
            "account_used": result.get("account_used"),
        }
    )


# ---------------------------------------------------------------------------
# Async Job + SSE Streaming + Export Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/v1/jobs", tags=["Jobs"], dependencies=[Depends(require_api_key)])
@app.post("/api/jobs", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_start_job(req: ScrapeRequest) -> JSONResponse:
    job = manager.create_and_start(req)
    return JSONResponse({"job_id": job.job_id, "parsed": job.parsed})


@app.get("/api/v1/jobs/{job_id}", tags=["Jobs"], dependencies=[Depends(require_api_key)])
@app.get("/api/jobs/{job_id}", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_get_job(job_id: str) -> JSONResponse:
    job = manager.get(job_id)
    return JSONResponse(job.export_payload())


@app.post("/api/v1/jobs/{job_id}/stop", tags=["Jobs"], dependencies=[Depends(require_api_key)])
@app.post("/api/jobs/{job_id}/stop", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_stop_job(job_id: str) -> JSONResponse:
    job = manager.stop(job_id)
    return JSONResponse({"job_id": job.job_id, "status": job.status, "stopping": True})


@app.get("/api/v1/jobs/{job_id}/stream", tags=["Jobs"], dependencies=[Depends(require_api_key)])
@app.get("/api/jobs/{job_id}/stream", include_in_schema=False, dependencies=[Depends(require_api_key)])
async def api_stream_job(job_id: str) -> StreamingResponse:
    job = manager.get(job_id)

    async def event_generator():
        cursor = 0
        while True:
            batch, finished = await anyio.to_thread.run_sync(job.next_events, cursor, 15.0)
            if batch:
                for ev in batch:
                    cursor += 1
                    payload = json.dumps(ev, ensure_ascii=False, default=str)
                    yield f"event: {ev.get('type', 'message')}\ndata: {payload}\n\n"
            else:
                yield ": keepalive\n\n"
            if finished:
                break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/v1/jobs/{job_id}/export", tags=["Jobs"], dependencies=[Depends(require_api_key)])
@app.get("/api/jobs/{job_id}/export", include_in_schema=False, dependencies=[Depends(require_api_key)])
def api_export_job(
    job_id: str,
    format: Literal["json", "csv"] = Query(default="json", description="Export format: json or csv (Excel-ready UTF-8)."),
) -> Response:
    job = manager.get(job_id)
    payload = job.export_payload()
    mode = (payload.get("parsed") or {}).get("mode", "scrape")
    if format == "csv":
        csv_body = export_items_to_csv(payload)
        filename = f"fb_{mode}_{job.job_id}.csv"
        return Response(
            content=csv_body.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    filename = f"fb_{mode}_{job.job_id}.json"
    body = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8765"))
    uvicorn.run("app:app", host=host, port=port, reload=False, log_level="info")
