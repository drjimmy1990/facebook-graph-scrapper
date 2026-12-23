"""Core scraping engine, Facebook URL auto-detector, pagination resume, and CSV export.

Used by both the FastAPI REST/SSE server (app.py) and CLI scripts.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
import inspect
import io
import json
import os
from pathlib import Path
import random
import re
import threading
import time
from typing import Any, Callable, Iterator
from urllib.parse import parse_qs, urlparse

import facebook_gql_scraper as fgs
from facebook_gql_scraper.facebookConsolidater import consolidate_jsonl
from facebook_gql_scraper.facebookOperationDiscovery import _RUNTIME
from py_mini_racer import MiniRacer
import requests


DEFAULT_COOKIES_FILE = Path("facebook_cookies.json")
DEFAULT_STATE_FILE = Path("facebook_state.json")
_STATE_FILE_LOCK = threading.Lock()
_COOKIES_FILE_LOCK = threading.Lock()
_FB_UID_RE = re.compile(r"^\d{5,20}$")

EmitFn = Callable[[dict[str, Any]], None]


class ScrapeCancelled(Exception):
    """Raised internally when the user stops an active scrape job."""


@dataclass
class ParsedTarget:
    raw: str
    mode: str  # "group" | "profile" | "post" | "search" | "ads" | "marketplace"
    target: str
    id_kind: str  # group_id | groupname | user_id | username | post_id | pfbid | media_post_id | query | ad_id | listing_id | share_url
    label: str
    extra: dict[str, Any] = field(default_factory=dict)
    hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "mode": self.mode,
            "target": self.target,
            "id_kind": self.id_kind,
            "label": self.label,
            "extra": self.extra,
            "hint": self.hint,
        }


def _clean_segment(seg: str) -> str:
    return seg.strip().strip("/")


def _is_facebook_host(host: str) -> bool:
    h = host.lower().split(":")[0]
    return (
        h == "facebook.com"
        or h.endswith(".facebook.com")
        or h in {"fb.com", "www.fb.com", "fb.watch", "m.fb.com"}
    )


def parse_target(raw_input: str, mode_override: str | None = None) -> ParsedTarget:
    """Classify a pasted Facebook URL, ID, username, or search query."""
    text = (raw_input or "").strip()
    if not text:
        return ParsedTarget(
            raw="",
            mode=mode_override or "group",
            target="",
            id_kind="empty",
            label="Paste a Facebook URL or query",
        )

    candidate = text
    if re.match(r"^(?:www\.|web\.|m\.|mbasic\.)?(?:facebook\.com|fb\.com|fb\.watch)/", text, re.I):
        candidate = "https://" + text

    parsed_url = urlparse(candidate)
    is_fb_url = parsed_url.scheme in ("http", "https") and _is_facebook_host(parsed_url.netloc)

    if is_fb_url:
        host = parsed_url.netloc.lower().split(":")[0]
        parts = [p for p in parsed_url.path.split("/") if p]
        qs = parse_qs(parsed_url.query)

        def q1(key: str) -> str | None:
            vals = qs.get(key)
            return vals[0].strip() if vals and vals[0].strip() else None

        # fb.watch/<shortcode> or facebook.com/share/<kind>/...
        if host == "fb.watch" or (len(parts) >= 2 and parts[0].lower() == "share"):
            share_kind = parts[1].lower() if len(parts) >= 2 and parts[0].lower() == "share" else "v"
            inferred_mode = "group" if share_kind == "g" else "post"
            return ParsedTarget(
                raw=text,
                mode=mode_override or inferred_mode,
                target=candidate,
                id_kind="share_url",
                label="Facebook Share Link (auto-resolves redirect)",
                hint="Short share link detected — redirect will be resolved automatically when scraping starts.",
            )

        # Marketplace: /marketplace/item/<id> or /marketplace/.../search/?query=...
        if len(parts) >= 1 and parts[0].lower() == "marketplace":
            if len(parts) >= 3 and parts[1].lower() == "item":
                lid = _clean_segment(parts[2])
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "marketplace",
                    target=lid,
                    id_kind="listing_id",
                    label=f"Marketplace Listing #{lid}",
                )
            query = q1("query") or q1("q") or ""
            extra: dict[str, Any] = {}
            if q1("minPrice") and q1("minPrice").isdigit():
                extra["price_min"] = int(q1("minPrice"))
            if q1("maxPrice") and q1("maxPrice").isdigit():
                extra["price_max"] = int(q1("maxPrice"))
            if q1("daysSinceListed") and q1("daysSinceListed").isdigit():
                extra["last_n_days"] = int(q1("daysSinceListed"))
            return ParsedTarget(
                raw=text,
                mode=mode_override or "marketplace",
                target=query,
                id_kind="query",
                label=f"Marketplace Search ({query or 'browse'})",
                extra=extra,
            )

        # Ad Library: /ads/library/...
        if len(parts) >= 2 and parts[0].lower() == "ads" and parts[1].lower() == "library":
            ad_id = q1("id")
            if ad_id and ad_id.isdigit():
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "ads",
                    target=ad_id,
                    id_kind="ad_id",
                    label=f"Ad Library Ad #{ad_id}",
                )
            query = q1("q") or ""
            country = (q1("country") or "ALL").upper()
            raw_status = (q1("active_status") or "ALL").upper()
            status = raw_status if raw_status in {"ALL", "ACTIVE", "INACTIVE"} else "ALL"
            page_id = q1("view_all_page_id") or "0"
            return ParsedTarget(
                raw=text,
                mode=mode_override or "ads",
                target=query,
                id_kind="query",
                label=f"Ad Library Search ({query or 'page ' + page_id})",
                extra={"country": country, "status": status, "page_id": page_id},
            )

        # Search URLs: /search/<tab>/?q=...
        if len(parts) >= 1 and parts[0].lower() == "search":
            tab = parts[1].lower() if len(parts) >= 2 else "top"
            tab_map = {
                "groups": "group",
                "people": "profile",
                "pages": "page",
                "posts": "post",
                "top": "all",
            }
            filter_type = tab_map.get(tab, "all")
            query = q1("q") or ""
            return ParsedTarget(
                raw=text,
                mode=mode_override or "search",
                target=query,
                id_kind="query",
                label=f"Facebook Search ({filter_type})",
                extra={"filter_type": filter_type},
            )

        # Groups: /groups/<id-or-name>[/posts/<pid> | /permalink/<pid>]
        if len(parts) >= 2 and parts[0].lower() == "groups":
            group_ref = _clean_segment(parts[1])
            multi_permalink = q1("multi_permalinks")
            if multi_permalink:
                pid = multi_permalink.split(",")[0].strip()
                kind = "pfbid" if pid.startswith("pfbid") else "post_id"
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "post",
                    target=pid,
                    id_kind=kind,
                    label=f"Group Post ({pid[:24]})",
                    extra={"group_ref": group_ref},
                )
            if len(parts) >= 4 and parts[2].lower() in {"posts", "permalink"}:
                pid = _clean_segment(parts[3])
                kind = "pfbid" if pid.startswith("pfbid") else "post_id"
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "post",
                    target=pid,
                    id_kind=kind,
                    label=f"Group Post ({pid[:24]})",
                    extra={"group_ref": group_ref},
                )
            kind = "group_id" if group_ref.isdigit() else "groupname"
            return ParsedTarget(
                raw=text,
                mode=mode_override or "group",
                target=group_ref,
                id_kind=kind,
                label=f"Facebook Group ({group_ref})",
            )

        # Reels / Watch / Photo / Video media posts
        if len(parts) >= 2 and parts[0].lower() in {"reel", "reels"}:
            mid = _clean_segment(parts[1])
            return ParsedTarget(
                raw=text,
                mode=mode_override or "post",
                target=mid,
                id_kind="media_post_id",
                label=f"Reel / MediaPost ({mid})",
            )

        if len(parts) >= 1 and parts[0].lower() in {"photo", "photo.php"}:
            fbid = q1("fbid")
            if fbid:
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "post",
                    target=fbid,
                    id_kind="media_post_id",
                    label=f"Photo / MediaPost ({fbid})",
                )

        if len(parts) >= 1 and parts[0].lower() == "watch":
            vid = q1("v")
            if vid:
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "post",
                    target=vid,
                    id_kind="media_post_id",
                    label=f"Video / MediaPost ({vid})",
                )

        # permalink.php?story_fbid=...&id=...
        if len(parts) >= 1 and parts[0].lower() in {"permalink.php", "story.php"}:
            story_id = q1("story_fbid")
            if story_id:
                kind = "pfbid" if story_id.startswith("pfbid") else "post_id"
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "post",
                    target=story_id,
                    id_kind=kind,
                    label=f"Post ({story_id[:24]})",
                )

        # profile.php?id=...
        if len(parts) >= 1 and parts[0].lower() == "profile.php":
            uid = q1("id")
            if uid:
                return ParsedTarget(
                    raw=text,
                    mode=mode_override or "profile",
                    target=uid,
                    id_kind="user_id",
                    label=f"Profile #{uid}",
                )

        # /people/<Name>/<numeric_id>/
        if len(parts) >= 3 and parts[0].lower() == "people" and parts[2].isdigit():
            uid = parts[2]
            return ParsedTarget(
                raw=text,
                mode=mode_override or "profile",
                target=uid,
                id_kind="user_id",
                label=f"Profile #{uid}",
            )

        # /<user>/posts/<id-or-pfbid> or /<user>/videos/<id>
        if len(parts) >= 3 and parts[1].lower() == "posts":
            pid = _clean_segment(parts[2])
            kind = "pfbid" if pid.startswith("pfbid") else "post_id"
            return ParsedTarget(
                raw=text,
                mode=mode_override or "post",
                target=pid,
                id_kind=kind,
                label=f"Post ({pid[:24]})",
                extra={"username": parts[0]},
            )

        if len(parts) >= 3 and parts[1].lower() == "videos":
            vid = next((p for p in reversed(parts[2:]) if p.isdigit()), parts[2])
            return ParsedTarget(
                raw=text,
                mode=mode_override or "post",
                target=vid,
                id_kind="media_post_id",
                label=f"Video / MediaPost ({vid})",
            )

        # /<username> (profile or page)
        if len(parts) >= 1 and parts[0].lower() not in {"login", "help", "settings", "notifications"}:
            uname = _clean_segment(parts[0])
            kind = "user_id" if uname.isdigit() else "username"
            return ParsedTarget(
                raw=text,
                mode=mode_override or "profile",
                target=uname,
                id_kind=kind,
                label=f"Profile / Page (@{uname})" if kind == "username" else f"Profile #{uname}",
            )

    # Non-URL direct inputs
    if text.startswith("pfbid"):
        return ParsedTarget(
            raw=text,
            mode=mode_override or "post",
            target=text,
            id_kind="pfbid",
            label=f"Post PFBID ({text[:24]}…)",
        )

    if mode_override == "group":
        kind = "group_id" if text.isdigit() else "groupname"
        return ParsedTarget(raw=text, mode="group", target=text, id_kind=kind, label=f"Group ({text})")

    if mode_override == "profile":
        kind = "user_id" if text.isdigit() else "username"
        return ParsedTarget(raw=text, mode="profile", target=text, id_kind=kind, label=f"Profile ({text})")

    if mode_override == "post":
        kind = "pfbid" if text.startswith("pfbid") else "post_id"
        return ParsedTarget(raw=text, mode="post", target=text, id_kind=kind, label=f"Post ({text[:24]})")

    if mode_override == "ads":
        kind = "ad_id" if text.isdigit() and len(text) >= 10 else "query"
        return ParsedTarget(raw=text, mode="ads", target=text, id_kind=kind, label=f"Ad Library ({text})")

    if mode_override == "marketplace":
        kind = "listing_id" if text.isdigit() and len(text) >= 10 else "query"
        return ParsedTarget(
            raw=text,
            mode="marketplace",
            target=text,
            id_kind=kind,
            label=f"Marketplace ({text})",
        )

    return ParsedTarget(
        raw=text,
        mode=mode_override or "search",
        target=text,
        id_kind="query",
        label=f"Search query ({text})",
    )


class FastOperationDiscovery(fgs.FacebookOperationDiscovery):
    """Concurrent JS bundle scanner + target-only V8 collector with live progress & cancel support."""

    def __init__(
        self,
        context: fgs.FacebookContext,
        *,
        max_workers: int = 24,
        cancel_event: threading.Event | None = None,
        emit: EmitFn | None = None,
        **kwargs: Any,
    ):
        super().__init__(context, **kwargs)
        self.max_workers = max_workers
        self.cancel_event = cancel_event
        self.emit = emit

    def _emit(self, event: dict[str, Any]) -> None:
        if self.emit:
            self.emit(event)

    def _check_cancel(self) -> None:
        if self.cancel_event and self.cancel_event.is_set():
            raise ScrapeCancelled("Scrape stopped by user during doc_id discovery.")

    def discover_operation(self, page_url: str, operation_name: str) -> dict:
        self._check_cancel()
        response = self.context.get(page_url)
        response.raise_for_status()

        script_urls = self._get_script_urls(response.text, page_url)
        total = len(script_urls)
        self._emit(
            {
                "type": "discovery",
                "operation": operation_name,
                "stage": "scanning",
                "scanned": 0,
                "total": total,
                "matched": 0,
                "message": f"Discovering {operation_name}: scanning {total} JS bundles…",
            }
        )

        tls = threading.local()
        base_headers = dict(self.context.session.headers)
        base_headers["accept"] = "*/*"
        base_proxies = dict(self.context.session.proxies)
        base_verify = self.context.session.verify

        def _get_session() -> requests.Session:
            sess = getattr(tls, "session", None)
            if sess is None:
                sess = requests.Session()
                sess.headers.update(base_headers)
                if base_proxies:
                    sess.proxies.update(base_proxies)
                    sess.verify = base_verify
                tls.session = sess
            return sess

        def _fetch(url: str) -> str:
            if self.cancel_event and self.cancel_event.is_set():
                return ""
            try:
                resp = _get_session().get(url, timeout=15)
                resp.raise_for_status()
                src = resp.text
                if operation_name not in src and "relayprovider" not in src:
                    return ""
                return self._prepare_bundle(src)
            except Exception:
                return ""

        matched: list[str] = []
        scanned = 0
        report_step = max(25, total // 20) if total else 1

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futures = [pool.submit(_fetch, u) for u in script_urls]
            for fut in as_completed(futures):
                if self.cancel_event and self.cancel_event.is_set():
                    for pending in futures:
                        pending.cancel()
                    raise ScrapeCancelled("Scrape stopped by user during JS bundle scan.")
                src = fut.result()
                scanned += 1
                if src:
                    matched.append(src)
                if scanned % report_step == 0 or scanned == total:
                    self._emit(
                        {
                            "type": "discovery",
                            "operation": operation_name,
                            "stage": "scanning",
                            "scanned": scanned,
                            "total": total,
                            "matched": len(matched),
                            "message": f"Discovering {operation_name}: {scanned}/{total} bundles scanned ({len(matched)} matched)",
                        }
                    )

        self._check_cancel()
        self._emit(
            {
                "type": "discovery",
                "operation": operation_name,
                "stage": "evaluating",
                "scanned": total,
                "total": total,
                "matched": len(matched),
                "message": f"Evaluating {len(matched)} bundles in V8 for {operation_name}…",
            }
        )

        runtime = MiniRacer()
        runtime.eval(_RUNTIME)
        for source in matched:
            self._check_cancel()
            try:
                runtime.eval(source, timeout_sec=self.timeout_sec)
            except Exception:
                pass

        operations = self._collect_target(runtime, operation_name)
        operation = operations.get(operation_name)
        if not operation:
            return {}
        resolved = self._resolve_pv_domains(runtime, operation)
        self._emit(
            {
                "type": "discovery",
                "operation": operation_name,
                "stage": "cached",
                "scanned": total,
                "total": total,
                "matched": len(matched),
                "doc_id": resolved.get("docId"),
                "message": f"Cached {operation_name} (doc_id={resolved.get('docId')})",
            }
        )
        return resolved

    def _collect_target(self, runtime: MiniRacer, target_operation: str) -> dict:
        script = r"""
        (function(target) {
            var R = __registry;
            var req = require;
            var names = Object.keys(R);
            var operations = {};

            function safeRequire(name) {
                try { return R[name] ? req(name) : null; } catch (_) { return null; }
            }
            function getDocId(op) {
                var id = safeRequire(op + "_facebookRelayOperation");
                if (id) return id;
                var params = safeRequire(op + "$Parameters");
                return params && params.params ? params.params.id : null;
            }
            function getSchemaDefaults(op) {
                var gql = safeRequire(op + ".graphql");
                var defaults = {};
                ["fragment", "operation"].forEach(function(slot) {
                    var defs = gql && gql[slot] && gql[slot].argumentDefinitions || [];
                    defs.forEach(function(def) { defaults[def.name] = def.defaultValue; });
                });
                return defaults;
            }
            function collectRuntimeArgs(docIdSet) {
                var byDocId = {};
                names.forEach(function(name) {
                    if (!name.endsWith(".entrypoint")) return;
                    var ep = safeRequire(name);
                    if (!ep || typeof ep.getPreloadProps !== "function") return;
                    try {
                        var props = ep.getPreloadProps({ routeParams: {}, routeProps: {}, passthroughProps: {} });
                        var queries = props && props.queries || {};
                        Object.keys(queries).forEach(function(key) {
                            var ref = queries[key] || {};
                            var params = ref.parameters && ref.parameters.params;
                            if (!params || !docIdSet[params.id] || !ref.variables) return;
                            Object.assign(byDocId[params.id] || (byDocId[params.id] = {}), ref.variables);
                        });
                    } catch (_) {}
                });
                return byDocId;
            }
            function getProvidedVariables(op) {
                var params = safeRequire(op + "$Parameters");
                var provided = params && params.params && params.params.providedVariables || {};
                var result = {};
                Object.keys(provided).forEach(function(name) {
                    var provider = provided[name];
                    if (!provider || typeof provider.get !== "function") {
                        result[name] = [null];
                        return;
                    }
                    try { result[name] = [provider.get()]; } catch (_) { result[name] = [null]; }
                });
                return result;
            }

            names.forEach(function(name) {
                for (var suffix of ["_facebookRelayOperation", "$Parameters", ".graphql"]) {
                    if (name.endsWith(suffix)) {
                        operations[name.slice(0, -suffix.length)] = true;
                        break;
                    }
                }
            });

            var output = {};
            var docIds = {};
            Object.keys(operations).forEach(function(op) {
                if (target && op !== target) return;
                var id = getDocId(op);
                if (id) docIds[id] = true;
            });
            var runtimeArgsByDocId = collectRuntimeArgs(docIds);

            Object.keys(operations).forEach(function(op) {
                if (target && op !== target) return;
                var docId = getDocId(op);
                var defaults = getSchemaDefaults(op);
                var runtimeArgs = runtimeArgsByDocId[docId] || {};
                var args = {};
                Object.keys(defaults).forEach(function(name) {
                    args[name] = [name in runtimeArgs ? runtimeArgs[name] : defaults[name]];
                });
                Object.keys(runtimeArgs).forEach(function(name) {
                    if (!(name in args)) args[name] = [runtimeArgs[name]];
                });
                var provided = getProvidedVariables(op);
                Object.keys(provided).forEach(function(name) {
                    if (!(name in args)) args[name] = provided[name];
                });
                if (docId || Object.keys(args).length) {
                    output[op] = { docId: docId, args: args };
                }
            });

            return JSON.stringify(output);
        })
        """
        return json.loads(runtime.call(script, target_operation))


def _sync_browser_headers(session: requests.Session, user_agent: str | None) -> None:
    """Align Chromium sec-ch-ua headers with the actual User-Agent to avoid fingerprint mismatch."""
    if not user_agent:
        return
    ua = user_agent.strip()
    session.headers["user-agent"] = ua

    # Detect platform
    if "Windows" in ua:
        session.headers["sec-ch-ua-platform"] = '"Windows"'
    elif "Macintosh" in ua or "Mac OS X" in ua:
        session.headers["sec-ch-ua-platform"] = '"macOS"'
    elif "Android" in ua:
        session.headers["sec-ch-ua-platform"] = '"Android"'
    elif "Linux" in ua:
        session.headers["sec-ch-ua-platform"] = '"Linux"'

    chrome_match = re.search(r"Chrome/(\d+)\.(\d+\.\d+\.\d+)", ua)
    edge_match = re.search(r"Edg/(\d+)\.(\d+\.\d+\.\d+)", ua)
    if chrome_match:
        major = chrome_match.group(1)
        full = f"{major}.{chrome_match.group(2)}"
        brand = "Microsoft Edge" if edge_match else "Google Chrome"
        brand_major = edge_match.group(1) if edge_match else major
        brand_full = f"{edge_match.group(1)}.{edge_match.group(2)}" if edge_match else full
        session.headers["sec-ch-ua"] = (
            f'"Chromium";v="{major}", "Not:A-Brand";v="24", "{brand}";v="{brand_major}"'
        )
        session.headers["sec-ch-ua-full-version-list"] = (
            f'"Chromium";v="{full}", "Not:A-Brand";v="24.0.0.0", "{brand}";v="{brand_full}"'
        )
    else:
        # Non-Chromium browser (e.g. Firefox / Safari) should not send fake Chromium client hints
        for h in ("sec-ch-ua", "sec-ch-ua-full-version-list", "sec-ch-ua-platform-version", "sec-ch-ua-model"):
            session.headers.pop(h, None)


def get_stored_user_agent(state_file: Path = DEFAULT_STATE_FILE) -> str | None:
    if not state_file.exists():
        return None
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        ua = data.get("user_agent") if isinstance(data, dict) else None
        return str(ua).strip() if ua and str(ua).strip() else None
    except Exception:
        return None


class StreamingFacebookContext(fgs.FacebookContext):
    """FacebookContext with live log streaming, cancel_event support, randomized delay jitter,
    matching browser User-Agent/client-hints, Set-Cookie auto-persistence,
    per-request isolated cookie sessions, and group display_name fallback."""

    def __init__(
        self,
        *,
        emit: EmitFn | None = None,
        cancel_event: threading.Event | None = None,
        delay_sec: float = 0.0,
        jitter: bool = True,
        inline_cookies: dict[str, str] | None = None,
        on_cookies_refreshed: Callable[[dict[str, str]], None] | None = None,
        **kwargs: Any,
    ):
        self._emit_fn = emit
        self._cancel_event = cancel_event
        self._delay_sec = max(0.0, min(float(delay_sec or 0.0), 30.0))
        self._jitter = bool(jitter)
        self._gql_calls = 0
        self._ephemeral_session = inline_cookies is not None
        self._on_cookies_refreshed = on_cookies_refreshed
        self._matched_user_agent = kwargs.get("user_agent")
        if self._ephemeral_session:
            kwargs.pop("cookies_file", None)
            kwargs.pop("login", None)
        super().__init__(**kwargs)
        if self._matched_user_agent:
            _sync_browser_headers(self.session, self._matched_user_agent)
        if self._ephemeral_session and inline_cookies:
            self.session.cookies.clear()
            self.session.cookies.update(inline_cookies)
            self.login = True
            self.csrf_token = None
        self.operation_discovery = FastOperationDiscovery(
            self,
            cancel_event=cancel_event,
            emit=emit,
        )

    def _compute_sleep_duration(self) -> float:
        if self._delay_sec <= 0:
            return 0.0
        if not self._jitter:
            return self._delay_sec
        low = max(0.1, self._delay_sec * 0.7)
        high = min(30.0, self._delay_sec * 1.35)
        return round(random.uniform(low, high), 2)

    def _persist_refreshed_cookies(self, response: requests.Response) -> None:
        """Persist refreshed non-deleted Facebook Set-Cookie updates back to disk or account callback."""
        if not self.login:
            return
        if not getattr(response, "cookies", None) or len(response.cookies) == 0:
            return
        if self._check_session_dead(response):
            return

        updates: dict[str, str] = {}
        for c in response.cookies:
            if not c.name or c.value in (None, "", "deleted"):
                continue
            if c.domain and not _is_facebook_cookie_domain(c.domain):
                continue
            updates[c.name] = str(c.value)
        if not updates:
            return

        if self._on_cookies_refreshed is not None:
            try:
                self._on_cookies_refreshed(updates)
            except Exception:
                pass
            return

        if self._ephemeral_session or not self._cookies_file:
            return

        cpath = Path(self._cookies_file)
        with _COOKIES_FILE_LOCK:
            if not cpath.exists():
                return
            try:
                stored = json.loads(cpath.read_text(encoding="utf-8"))
                if not isinstance(stored, list):
                    return
                by_name = {item["name"]: item for item in stored if isinstance(item, dict) and "name" in item}
                changed = False
                for name, new_val in updates.items():
                    if name in by_name:
                        if str(by_name[name].get("value")) != new_val:
                            by_name[name]["value"] = new_val
                            changed = True
                    else:
                        entry = {"name": name, "value": new_val, "domain": ".facebook.com", "path": "/"}
                        stored.append(entry)
                        by_name[name] = entry
                        changed = True
                if changed:
                    tmp = cpath.with_suffix(".json.tmp")
                    tmp.write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding="utf-8")
                    os.replace(tmp, cpath)
            except Exception:
                pass

    def _save_state(self):
        """Persist shared operation doc_ids & stored user_agent without leaking per-request fb_dtsg."""
        with _STATE_FILE_LOCK:
            existing_fb_dtsg = None
            existing_ua = None
            existing_ops: dict[str, Any] = {}
            state_path = Path(self._state_file)
            if state_path.exists():
                try:
                    prev = json.loads(state_path.read_text(encoding="utf-8"))
                    if isinstance(prev, dict):
                        existing_ua = prev.get("user_agent")
                        if prev.get("version") == fgs.__version__:
                            existing_fb_dtsg = prev.get("fb_dtsg")
                            existing_ops = prev.get("operations") or {}
                except Exception:
                    pass

            merged_ops = {**existing_ops, **(self.operations or {})}
            state: dict[str, Any] = {
                "version": fgs.__version__,
                "operations": merged_ops,
                "fb_dtsg": existing_fb_dtsg if self._ephemeral_session else (self.csrf_token if self.login else existing_fb_dtsg),
            }
            if existing_ua:
                state["user_agent"] = existing_ua
            state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = state_path.with_suffix(".json.tmp")
            tmp_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_path, state_path)

    def _check_cancel(self) -> None:
        if self._cancel_event and self._cancel_event.is_set():
            raise ScrapeCancelled("Scrape stopped by user.")

    def _cancellable_sleep(self, seconds: float) -> None:
        if seconds <= 0:
            return
        end = time.monotonic() + seconds
        while True:
            self._check_cancel()
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            if self._cancel_event:
                self._cancel_event.wait(min(0.25, remaining))
            else:
                time.sleep(min(0.25, remaining))

    def progress(self, message: str) -> None:
        if self._emit_fn:
            self._emit_fn({"type": "log", "message": str(message)})
        elif not self.quiet:
            print(message, flush=True)

    def get(self, url: str, headers: dict[str, str] | None = None):
        self._check_cancel()
        resp = super().get(url, dict(headers or {}))
        self._persist_refreshed_cookies(resp)
        return resp

    def post_graphql(self, operation_name, reference_page_url, variables, _retried_count=0):
        self._check_cancel()
        if _retried_count == 0 and self._gql_calls > 0 and self._delay_sec > 0:
            wait_s = self._compute_sleep_duration()
            if self._emit_fn:
                self._emit_fn({"type": "log", "message": f"Pacing delay {wait_s:.2f}s…"})
            self._cancellable_sleep(wait_s)
        self._gql_calls += 1
        if self._emit_fn and _retried_count == 0:
            self._emit_fn({"type": "log", "message": f"GraphQL → {operation_name}"})
        resp = super().post_graphql(operation_name, reference_page_url, variables, _retried_count=_retried_count)
        self._persist_refreshed_cookies(resp)
        return resp

    def parse_graphql_response(self, raw: str):
        parsed = super().parse_graphql_response(raw)
        # Patch upstream v0.13.0 hovercard parser missing group["name"] fallback
        if (
            parsed is not None
            and getattr(parsed, "operation", None) == "CometHovercardQueryRendererQuery"
            and getattr(parsed, "parsed_data", None) is not None
            and getattr(parsed.parsed_data, "display_name", None) is None
        ):
            try:
                obj = consolidate_jsonl(raw)
                grp = (
                    (obj or {})
                    .get("data", {})
                    .get("node", {})
                    .get("comet_hovercard_renderer", {})
                    .get("group", {})
                )
                fallback_name = grp.get("name") or grp.get("display_name")
                if fallback_name:
                    parsed.parsed_data.display_name = fallback_name
            except Exception:
                pass
        return parsed


def _is_facebook_cookie_domain(domain: str | None) -> bool:
    if not domain:
        return True
    d = str(domain).strip().lower().lstrip(".")
    return d == "facebook.com" or d.endswith(".facebook.com")


def parse_and_validate_cookies(raw_cookies: Any) -> dict[str, Any]:
    """Parse Facebook cookies from any of 3 formats and validate structure & expiry.

    Supported formats:
      1. Cookie-Editor / EditThisCookie JSON array: [{"name": "c_user", "value": "..."}, ...]
      2. Key-value JSON object: {"c_user": "...", "xs": "..."}
      3. Raw browser Cookie header string: "c_user=123; xs=27%3A...; datr=...; sb=..."
    """
    format_detected = "unknown"
    parsed_input = raw_cookies

    if isinstance(raw_cookies, str):
        text = raw_cookies.strip()
        if not text:
            return {
                "valid_format": False,
                "format_detected": "empty",
                "cookie_count": 0,
                "user_id": None,
                "has_session_cookies": False,
                "errors": ["Cookie input is empty."],
                "warnings": [],
                "cookies": [],
                "cookie_dict": {},
            }
        if text.startswith("[") or text.startswith("{"):
            try:
                parsed_input = json.loads(text)
            except json.JSONDecodeError as exc:
                return {
                    "valid_format": False,
                    "format_detected": "invalid_json",
                    "cookie_count": 0,
                    "user_id": None,
                    "has_session_cookies": False,
                    "errors": [f"Invalid JSON syntax: {exc.msg}"],
                    "warnings": [],
                    "cookies": [],
                    "cookie_dict": {},
                }
        else:
            # Raw Cookie header string: optional leading "Cookie:" prefix
            header = re.sub(r"^cookie\s*:\s*", "", text, flags=re.I)
            pairs = []
            for chunk in header.split(";"):
                chunk = chunk.strip()
                if "=" not in chunk:
                    continue
                k, v = chunk.split("=", 1)
                k = k.strip()
                v = v.strip()
                if k:
                    pairs.append({"name": k, "value": v, "domain": ".facebook.com"})
            parsed_input = pairs
            format_detected = "cookie_header"

    normalized: list[dict[str, Any]] = []
    skipped_other_domains = 0

    if isinstance(parsed_input, dict):
        format_detected = "json_object"
        for k, v in parsed_input.items():
            name = str(k).strip()
            if name and v is not None:
                normalized.append({"name": name, "value": str(v).strip(), "domain": ".facebook.com"})
    elif isinstance(parsed_input, list):
        if format_detected == "unknown":
            format_detected = "json_array"
        for item in parsed_input:
            if not isinstance(item, dict) or "name" not in item or "value" not in item:
                continue
            if not _is_facebook_cookie_domain(item.get("domain")):
                skipped_other_domains += 1
                continue
            name = str(item["name"]).strip()
            value = str(item["value"]).strip()
            if not name:
                continue
            normalized.append({**item, "name": name, "value": value})
    else:
        return {
            "valid_format": False,
            "format_detected": format_detected,
            "cookie_count": 0,
            "user_id": None,
            "has_session_cookies": False,
            "errors": ["Unsupported format. Provide a JSON array, JSON object, or raw Cookie header string."],
            "warnings": [],
            "cookies": [],
            "cookie_dict": {},
        }

    cookie_dict = {c["name"]: c["value"] for c in normalized}
    cookie_meta = {c["name"]: c for c in normalized}

    errors: list[str] = []
    warnings: list[str] = []

    if not normalized:
        errors.append("No valid Facebook cookie entries were found.")

    c_user = cookie_dict.get("c_user", "")
    xs = cookie_dict.get("xs", "")

    if not c_user:
        errors.append("Missing required 'c_user' cookie (your numeric Facebook user ID).")
    elif not _FB_UID_RE.match(c_user):
        errors.append("'c_user' must be a numeric Facebook user ID (e.g. 100000000000001).")

    if not xs:
        errors.append("Missing required 'xs' session cookie (make sure you export HttpOnly cookies via Cookie-Editor or DevTools Application → Cookies).")
    elif ":" not in xs and "%3A" not in xs.upper():
        warnings.append("'xs' cookie looks unusual (expected Facebook colon-delimited token).")

    now_ts = time.time()
    for critical in ("c_user", "xs"):
        exp = (cookie_meta.get(critical) or {}).get("expirationDate")
        if isinstance(exp, (int, float)) and exp > 0 and exp < now_ts:
            errors.append(f"Cookie '{critical}' is already expired (export fresh cookies from facebook.com).")

    missing_trust = [name for name in ("datr", "sb") if not cookie_dict.get(name)]
    if missing_trust:
        warnings.append(
            f"Missing recommended browser trust cookie(s): {', '.join(missing_trust)}. Including them lowers checkpoint risk."
        )
    if skipped_other_domains:
        warnings.append(f"Ignored {skipped_other_domains} non-Facebook cookie(s).")

    return {
        "valid_format": len(errors) == 0,
        "format_detected": format_detected,
        "cookie_count": len(normalized),
        "user_id": c_user if _FB_UID_RE.match(c_user) else None,
        "has_session_cookies": bool(c_user and xs and _FB_UID_RE.match(c_user)),
        "errors": errors,
        "warnings": warnings,
        "cookies": normalized,
        "cookie_dict": cookie_dict,
    }


def verify_cookies_live(
    raw_cookies: Any,
    *,
    proxy: str | None = None,
    user_agent: str | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    """Validate cookie format offline, then run one lightweight live check against facebook.com."""
    parsed = parse_and_validate_cookies(raw_cookies)
    base = {
        "valid": False,
        "status": "invalid_format",
        "message": "",
        "user_id": parsed["user_id"],
        "format_detected": parsed["format_detected"],
        "cookie_count": parsed["cookie_count"],
        "has_dtsg": False,
        "errors": list(parsed["errors"]),
        "warnings": list(parsed["warnings"]),
    }
    if not parsed["valid_format"]:
        base["message"] = parsed["errors"][0] if parsed["errors"] else "Invalid cookie format."
        return base

    sess = requests.Session()
    effective_ua = (user_agent or "").strip() or (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/134.0.0.0 Safari/537.36"
    )
    sess.headers.update(
        {
            "user-agent": effective_ua,
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "accept-language": "en-US,en;q=0.9",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "none",
            "sec-fetch-user": "?1",
            "upgrade-insecure-requests": "1",
        }
    )
    _sync_browser_headers(sess, effective_ua)
    sess.cookies.update(parsed["cookie_dict"])

    effective_proxy = (proxy or "").strip() or os.getenv("DEFAULT_PROXY") or None
    if effective_proxy:
        sess.proxies.update({"http": effective_proxy, "https": effective_proxy})
        sess.verify = False

    try:
        resp = sess.get("https://www.facebook.com/", timeout=timeout, allow_redirects=True)
    except requests.RequestException as exc:
        base["status"] = "network_error"
        base["message"] = f"Could not reach Facebook to verify session: {exc}"
        return base

    final_url = str(resp.url or "").lower()
    set_cookie = (resp.headers.get("set-cookie") or "").lower()
    html = resp.text or ""

    if "c_user=deleted" in set_cookie or "/login" in final_url:
        base["status"] = "expired"
        base["message"] = "Session cookies are expired or logged out. Re-export fresh cookies from facebook.com."
        return base

    if "/checkpoint" in final_url or "/two_step_verification" in final_url:
        base["status"] = "checkpoint"
        base["message"] = (
            "Facebook triggered a security checkpoint on this account. Open facebook.com in your browser to clear it."
        )
        return base

    if resp.status_code >= 400:
        base["status"] = "http_error"
        base["message"] = f"Facebook returned HTTP {resp.status_code} during verification. Try again or check proxy/User-Agent."
        return base

    dtsg_match = re.search(r'"DTSGInitialData",\[\],\{"token":"([^"]+)"', html) or re.search(
        r'"DTSGInitData",\[\],\{"token":"([^"]+)"', html
    )
    if dtsg_match and dtsg_match.group(1):
        base["valid"] = True
        base["status"] = "valid"
        base["has_dtsg"] = True
        base["message"] = f"Session is live and authenticated (Facebook UID {parsed['user_id']})."
        return base

    base["status"] = "unauthenticated"
    base["message"] = "Facebook did not return an authenticated session token (fb_dtsg). Re-export cookies while logged in."
    return base


def build_context(
    *,
    use_cookies: bool = True,
    cookies_file: Path = DEFAULT_COOKIES_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
    inline_cookies: Any = None,
    on_cookies_refreshed: Callable[[dict[str, str]], None] | None = None,
    user_agent: str | None = None,
    proxy: str | None = None,
    delay_sec: float = 0.0,
    jitter: bool = True,
    emit: EmitFn | None = None,
    cancel_event: threading.Event | None = None,
) -> StreamingFacebookContext:
    params = inspect.signature(fgs.FacebookContext.__init__).parameters
    effective_proxy = (proxy or "").strip() or os.getenv("DEFAULT_PROXY") or None
    effective_ua = (user_agent or "").strip() or (None if inline_cookies is not None else get_stored_user_agent(state_file))
    kwargs: dict[str, Any] = {
        "state_file": str(state_file),
        "quiet": True,
        "user_agent": effective_ua,
        "proxy": effective_proxy,
        "delay_sec": delay_sec,
        "jitter": jitter,
        "on_cookies_refreshed": on_cookies_refreshed,
        "emit": emit,
        "cancel_event": cancel_event,
    }
    if inline_cookies is not None:
        parsed = parse_and_validate_cookies(inline_cookies)
        if not parsed["valid_format"]:
            raise ValueError("; ".join(parsed["errors"]))
        kwargs["inline_cookies"] = parsed["cookie_dict"]
        return StreamingFacebookContext(**kwargs)

    if use_cookies:
        if not cookies_file.exists():
            raise FileNotFoundError(
                f"Cookies file not found at {cookies_file.resolve()}. Switch to Anonymous mode, upload cookies, or pass per-request 'cookies'."
            )
        kwargs["cookies_file"] = str(cookies_file)
        if "login" in params:
            kwargs["login"] = True
    else:
        if "login" in params:
            kwargs["login"] = False
    return StreamingFacebookContext(**kwargs)


def save_cookies_payload(
    raw_cookies: Any,
    *,
    cookies_file: Path = DEFAULT_COOKIES_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
    user_agent: str | None = None,
) -> dict[str, Any]:
    """Parse, validate, and atomically save exported Facebook cookies, storing matched User-Agent and resetting fb_dtsg."""
    parsed = parse_and_validate_cookies(raw_cookies)
    if not parsed["valid_format"]:
        raise ValueError(" ".join(parsed["errors"]))

    normalized = parsed["cookies"]
    with _COOKIES_FILE_LOCK:
        cookies_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = cookies_file.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(normalized, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_path, cookies_file)
        try:
            os.chmod(cookies_file, 0o600)
        except OSError:
            pass

    clean_ua = (user_agent or "").strip() or None
    # Reset fb_dtsg and persist matched browser User-Agent in state
    with _STATE_FILE_LOCK:
        state: dict[str, Any] = {"version": fgs.__version__, "operations": {}, "fb_dtsg": None}
        if state_file.exists():
            try:
                prev = json.loads(state_file.read_text(encoding="utf-8"))
                if isinstance(prev, dict):
                    state = prev
            except Exception:
                pass
        state["fb_dtsg"] = None
        if clean_ua:
            state["user_agent"] = clean_ua
        state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_state = state_file.with_suffix(".json.tmp")
        tmp_state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_state, state_file)

    return {
        "saved": True,
        "format_detected": parsed["format_detected"],
        "user_id": parsed["user_id"],
        "cookie_count": parsed["cookie_count"],
        "has_session_cookies": parsed["has_session_cookies"],
        "user_agent_matched": bool(clean_ua),
        "warnings": parsed["warnings"],
    }


def delete_cookies_file(
    *,
    cookies_file: Path = DEFAULT_COOKIES_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
) -> bool:
    existed = cookies_file.exists()
    if existed:
        cookies_file.unlink()
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            if isinstance(state, dict):
                state["fb_dtsg"] = None
                state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    return existed


def fmt_ts(ts: int | None) -> str | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (OSError, OverflowError, ValueError, TypeError):
        return str(ts)


def _safe(obj: Any, attr: str, default: Any = None) -> Any:
    try:
        return getattr(obj, attr, default)
    except Exception:
        return default


def _serialize_profile_brief(profile: Any) -> dict[str, Any] | None:
    if profile is None:
        return None
    if isinstance(profile, dict):
        return {
            "id": profile.get("id"),
            "display_name": profile.get("display_name") or profile.get("name"),
            "username": profile.get("username"),
            "url": profile.get("url"),
            "profile_picture_url": profile.get("profile_picture_url"),
        }
    raw = getattr(profile, "_data", None) or {}
    return {
        "id": raw.get("id") or _safe(profile, "id"),
        "display_name": raw.get("display_name") or raw.get("name"),
        "username": raw.get("username"),
        "url": raw.get("url"),
        "profile_picture_url": raw.get("profile_picture_url"),
    }


def _extract_images(raw: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    media = raw.get("media")
    if isinstance(media, dict):
        for key in ("image_url", "thumbnail_image_url", "fallback_image_url"):
            if media.get(key):
                urls.append(media[key])
                break
    for mp in raw.get("media_posts") or []:
        if isinstance(mp, dict):
            m = mp.get("media") or {}
            if isinstance(m, dict):
                for key in ("image_url", "thumbnail_image_url", "fallback_image_url"):
                    if m.get(key):
                        urls.append(m[key])
                        break
    for photo in raw.get("photos") or []:
        if isinstance(photo, dict) and photo.get("image_url"):
            urls.append(photo["image_url"])
    if raw.get("primary_listing_photo_url"):
        urls.append(raw["primary_listing_photo_url"])
    return list(dict.fromkeys(urls))


def _extract_videos(raw: dict[str, Any]) -> list[dict[str, Any]]:
    videos: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_vid(v: dict[str, Any]) -> None:
        vurl = v.get("video_url")
        if vurl and vurl not in seen:
            seen.add(vurl)
            videos.append(
                {
                    "video_url": vurl,
                    "thumbnail_image_url": v.get("thumbnail_image_url") or v.get("preview_image_url"),
                    "length_in_second": v.get("length_in_second"),
                }
            )

    media = raw.get("media")
    if isinstance(media, dict) and media.get("video_url"):
        add_vid(media)
    for mp in raw.get("media_posts") or []:
        if isinstance(mp, dict):
            m = mp.get("media") or {}
            if isinstance(m, dict) and m.get("video_url"):
                add_vid(m)
    for v in raw.get("videos") or []:
        if isinstance(v, dict) and v.get("video_url"):
            add_vid(v)
    return videos


def serialize_comment(
    comment: Any,
    *,
    include_replies: bool = False,
    max_replies: int = 3,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    raw = comment._asdict() if hasattr(comment, "_asdict") else {}
    ts = raw.get("creation_time")
    owner = getattr(comment, "_owner", None) or raw.get("author") or raw.get("owner")
    out: dict[str, Any] = {
        "kind": "comment",
        "model": "Comment",
        "id": raw.get("id"),
        "text": raw.get("text"),
        "creation_time": ts,
        "created_at_utc": fmt_ts(ts),
        "reaction_count": raw.get("reaction_count"),
        "reply_count": raw.get("reply_count"),
        "owner": _serialize_profile_brief(owner),
    }
    if include_replies and (raw.get("reply_count") or 0) > 0 and hasattr(comment, "get_replies"):
        replies = []
        for r_idx, rep in enumerate(comment.get_replies()):
            if cancel_event and cancel_event.is_set():
                raise ScrapeCancelled("Scrape stopped by user.")
            if r_idx >= max_replies:
                break
            r_raw = rep._asdict() if hasattr(rep, "_asdict") else {}
            r_ts = r_raw.get("creation_time")
            r_owner = getattr(rep, "_owner", None) or r_raw.get("author") or r_raw.get("owner")
            replies.append(
                {
                    "id": r_raw.get("id"),
                    "text": r_raw.get("text"),
                    "creation_time": r_ts,
                    "created_at_utc": fmt_ts(r_ts),
                    "reaction_count": r_raw.get("reaction_count"),
                    "owner": _serialize_profile_brief(r_owner),
                }
            )
        out["replies"] = replies
    return out


def serialize_post(
    post: Any,
    *,
    max_comments: int = 0,
    include_replies: bool = False,
    full: bool = False,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    if cancel_event and cancel_event.is_set():
        raise ScrapeCancelled("Scrape stopped by user.")
    if full and hasattr(post, "ensure_full_metadata"):
        post.ensure_full_metadata()
    raw = post._asdict() if hasattr(post, "_asdict") else {}
    owner = getattr(post, "_owner", None) or raw.get("author") or raw.get("owner")
    ts = raw.get("creation_time")
    data: dict[str, Any] = {
        "kind": "post",
        "model": type(post).__name__,
        "id": raw.get("id"),
        "parent_post_id": raw.get("parent_post_id"),
        "creation_time": ts,
        "created_at_utc": fmt_ts(ts),
        "url": raw.get("url"),
        "title": raw.get("title"),
        "text": raw.get("text"),
        "reaction_count": raw.get("reaction_count"),
        "comments_count": raw.get("comments_count"),
        "share_count": raw.get("share_count"),
        "images": _extract_images(raw),
        "videos": _extract_videos(raw),
        "media": raw.get("media"),
        "media_posts": raw.get("media_posts"),
        "attachments": raw.get("attachments"),
        "owner": _serialize_profile_brief(owner),
    }
    if max_comments > 0 and hasattr(post, "get_comments"):
        comments = []
        for idx, comment in enumerate(post.get_comments()):
            if cancel_event and cancel_event.is_set():
                raise ScrapeCancelled("Scrape stopped by user.")
            if idx >= max_comments:
                break
            comments.append(
                serialize_comment(
                    comment,
                    include_replies=include_replies,
                    cancel_event=cancel_event,
                )
            )
        data["comments"] = comments
    return data


def serialize_marketplace_listing(
    listing: Any,
    *,
    full: bool = False,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    if cancel_event and cancel_event.is_set():
        raise ScrapeCancelled("Scrape stopped by user.")
    if full and hasattr(listing, "ensure_full_metadata"):
        listing.ensure_full_metadata()
    raw = listing._asdict() if hasattr(listing, "_asdict") else {}
    seller_raw = raw.get("seller") or {}
    partner_raw = raw.get("partner") or {}
    seller_profile = seller_raw.get("profile") if isinstance(seller_raw, dict) else None
    partner_profile = partner_raw.get("profile") if isinstance(partner_raw, dict) else None
    owner = _serialize_profile_brief(seller_profile or partner_profile)
    lid = raw.get("id")
    url = raw.get("url") or (f"https://www.facebook.com/marketplace/item/{lid}/" if lid else None)
    ts = raw.get("creation_time")
    return {
        "kind": "listing",
        "model": "MarketplaceListing",
        "id": lid,
        "title": raw.get("title"),
        "headline": raw.get("title"),
        "text": raw.get("description") or raw.get("title"),
        "description": raw.get("description"),
        "url": url,
        "price": raw.get("price"),
        "strikethrough_price": raw.get("strikethrough_price"),
        "currency": raw.get("currency"),
        "location_text": raw.get("location_text"),
        "is_live": raw.get("is_live"),
        "is_sold": raw.get("is_sold"),
        "is_pending": raw.get("is_pending"),
        "product_details_type": raw.get("product_details_type"),
        "attributes": raw.get("attributes"),
        "delivery_types": raw.get("delivery_types"),
        "creation_time": ts,
        "created_at_utc": fmt_ts(ts),
        "images": _extract_images(raw),
        "videos": _extract_videos(raw),
        "owner": owner,
    }


def _serialize_ad(ad: Any) -> dict[str, Any]:
    snap = _safe(ad, "snapshot")
    images: list[str] = []
    videos: list[dict[str, Any]] = []
    if snap:
        for img in _safe(snap, "images") or []:
            u = _safe(img, "image_url")
            if u:
                images.append(u)
        for vid in _safe(snap, "videos") or []:
            prev = _safe(vid, "preview_image_url")
            vurl = _safe(vid, "video_url")
            if prev:
                images.append(prev)
            if vurl:
                videos.append({"video_url": vurl, "thumbnail_image_url": prev})
        for card in _safe(snap, "cards") or []:
            c_img = _safe(card, "image")
            if c_img and _safe(c_img, "image_url"):
                images.append(_safe(c_img, "image_url"))
            c_vid = _safe(card, "video")
            if c_vid and _safe(c_vid, "video_url"):
                videos.append(
                    {
                        "video_url": _safe(c_vid, "video_url"),
                        "thumbnail_image_url": _safe(c_vid, "preview_image_url"),
                    }
                )

    start_ts = _safe(ad, "start_date")
    end_ts = _safe(ad, "end_date")
    return {
        "kind": "ad",
        "model": "Advertisement",
        "id": _safe(ad, "id"),
        "is_active": _safe(ad, "is_active"),
        "categories": _safe(ad, "categories"),
        "start_date": start_ts,
        "start_date_utc": fmt_ts(start_ts),
        "end_date": end_ts,
        "end_date_utc": fmt_ts(end_ts),
        "publisher_platforms": _safe(ad, "publisher_platforms"),
        "text": _safe(ad, "text") or (_safe(snap, "primary_text") if snap else None),
        "headline": _safe(snap, "headline") if snap else None,
        "cta_text": _safe(snap, "cta_text") if snap else None,
        "link_url": _safe(snap, "link_url") if snap else None,
        "display_format": _safe(snap, "display_format") if snap else None,
        "images": list(dict.fromkeys(images)),
        "videos": videos,
        "spend": _safe(ad, "spend"),
        "impressions": _safe(ad, "impressions"),
        "owner": _serialize_profile_brief(_safe(ad, "advertiser")),
    }


def _freeze_if_more(iterator: Any) -> dict[str, Any] | None:
    if not hasattr(iterator, "freeze"):
        return None
    try:
        frozen = iterator.freeze()
        if frozen.has_next_page or (frozen.remaining_raw and len(frozen.remaining_raw) > 0):
            return frozen._asdict()
    except Exception:
        pass
    return None


def _thaw_if_matching(iterator: Any, cursor_state: dict[str, Any] | None) -> bool:
    if not cursor_state or not hasattr(iterator, "thaw"):
        return False
    try:
        frozen = fgs.FrozenPaginatedIterator(**cursor_state)
        iterator.thaw(frozen)
        return True
    except Exception:
        return False


def _take_exact(iterator: Iterator[Any], limit: int, cancel_event: threading.Event | None) -> Iterator[Any]:
    """Yield up to `limit` items without popping an extra item past `limit`."""
    for _ in range(limit):
        if cancel_event and cancel_event.is_set():
            raise ScrapeCancelled("Scrape stopped by user.")
        try:
            yield next(iterator)
        except StopIteration:
            break


def get_workspace_status(
    cookies_file: Path = DEFAULT_COOKIES_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
) -> dict[str, Any]:
    """Return safe workspace metadata (never exposes cookie values)."""
    cookies_present = cookies_file.exists()
    cookie_names: list[str] = []
    if cookies_present:
        try:
            raw = json.loads(cookies_file.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                cookie_names = [c["name"] for c in raw if isinstance(c, dict) and "name" in c]
        except Exception:
            cookie_names = []

    cached_ops: list[str] = []
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            cached_ops = sorted((state.get("operations") or {}).keys())
        except Exception:
            cached_ops = []

    return {
        "cookies_present": cookies_present,
        "has_session_cookies": ("c_user" in cookie_names and "xs" in cookie_names),
        "cookie_count": len(cookie_names),
        "cached_operations": cached_ops,
        "scraper_version": getattr(fgs, "__version__", "unknown"),
        "default_proxy_set": bool(os.getenv("DEFAULT_PROXY")),
    }


def _check_cancel(cancel_event: threading.Event | None) -> None:
    if cancel_event and cancel_event.is_set():
        raise ScrapeCancelled("Scrape stopped by user.")


def export_items_to_csv(payload: dict[str, Any]) -> str:
    """Flatten collected items into an Excel-friendly UTF-8-with-BOM CSV string."""
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM so Arabic renders properly in Excel
    fieldnames = [
        "index",
        "kind",
        "model",
        "id",
        "created_at_utc",
        "author_name",
        "author_id",
        "author_url",
        "headline",
        "text",
        "price",
        "currency",
        "location",
        "reactions",
        "comments_count",
        "shares",
        "url",
        "images",
        "videos",
        "comments_preview",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()

    for idx, item in enumerate(payload.get("items") or [], start=1):
        owner = item.get("owner") or {}
        comments_preview = " | ".join(
            f"{((c.get('owner') or {}).get('display_name') or 'User')}: {c.get('text') or ''}"
            for c in (item.get("comments") or [])
        )
        videos = [v.get("video_url") for v in (item.get("videos") or []) if isinstance(v, dict) and v.get("video_url")]
        writer.writerow(
            {
                "index": idx,
                "kind": item.get("kind") or "",
                "model": item.get("model") or "",
                "id": item.get("id") or "",
                "created_at_utc": item.get("created_at_utc") or item.get("start_date_utc") or "",
                "author_name": owner.get("display_name") or owner.get("username") or item.get("display_name") or "",
                "author_id": owner.get("id") or "",
                "author_url": owner.get("url") or "",
                "headline": item.get("headline") or item.get("title") or "",
                "text": item.get("text") or item.get("description") or item.get("join_status") or item.get("reaction_type") or "",
                "price": "" if item.get("price") is None else item.get("price"),
                "currency": item.get("currency") or "",
                "location": item.get("location_text") or "",
                "reactions": "" if item.get("reaction_count") is None else item.get("reaction_count"),
                "comments_count": "" if item.get("comments_count") is None else item.get("comments_count"),
                "shares": "" if item.get("share_count") is None else item.get("share_count"),
                "url": item.get("url") or item.get("link_url") or "",
                "images": " | ".join(item.get("images") or []),
                "videos": " | ".join(videos),
                "comments_preview": comments_preview,
            }
        )
    return buf.getvalue()


def run_scrape(
    config: dict[str, Any],
    *,
    cancel_event: threading.Event,
    emit: EmitFn,
    cookies_file: Path = DEFAULT_COOKIES_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
    accounts_file: Path | None = None,
) -> dict[str, Any]:
    """Execute a scrape job, supporting multi-account rotation/failover, streaming live events via emit()."""
    raw_input = (config.get("input") or "").strip()
    mode_override = config.get("mode") or None
    if mode_override == "auto":
        mode_override = None

    parsed = parse_target(raw_input, mode_override=mode_override)
    if not parsed.target and parsed.mode not in {"ads"}:
        raise ValueError("Please enter a Facebook URL, ID, username, or search query.")

    use_cookies = bool(config.get("use_cookies", True))
    inline_cookies = config.get("cookies")
    requested_account_id = config.get("account_id") or None
    acc_store_path = accounts_file or (cookies_file.parent / "accounts.json")

    candidates: list[dict[str, Any] | None] = [None]
    store_mod = None
    if inline_cookies is None and use_cookies:
        import accounts_store as _accounts_store

        store_mod = _accounts_store
        resolved = store_mod.resolve_account_candidates(
            requested_account_id,
            accounts_file=acc_store_path,
            legacy_cookies_file=cookies_file,
            state_file=state_file,
        )
        if resolved:
            candidates = resolved

    last_exc: Exception | None = None
    for cand_idx, acc in enumerate(candidates):
        emitted_items = 0

        def _tracking_emit(ev: dict[str, Any]) -> None:
            nonlocal emitted_items
            if ev.get("type") == "item":
                emitted_items += 1
            emit(ev)

        try:
            res = _execute_scrape_attempt(
                config,
                parsed=parsed,
                mode_override=mode_override,
                cancel_event=cancel_event,
                emit=_tracking_emit,
                cookies_file=cookies_file,
                state_file=state_file,
                account=acc,
                accounts_file=acc_store_path,
                store_mod=store_mod,
            )
            if acc is not None and store_mod is not None:
                store_mod.mark_account_runtime(
                    acc["id"],
                    status="valid" if acc.get("status") in (None, "unknown", "rate_limited") else None,
                    touch_used=True,
                    accounts_file=acc_store_path,
                )
                res["account_used"] = {"id": acc["id"], "label": acc.get("label"), "user_id": acc.get("user_id")}
            return res
        except (fgs.SessionExpiredError, fgs.RateLimitExceededError) as exc:
            last_exc = exc
            if acc is not None and store_mod is not None:
                new_status = "expired" if isinstance(exc, fgs.SessionExpiredError) else "rate_limited"
                store_mod.mark_account_runtime(
                    acc["id"],
                    status=new_status,
                    status_message=str(exc),
                    accounts_file=acc_store_path,
                )
            has_next = cand_idx + 1 < len(candidates)
            if has_next and emitted_items == 0:
                next_acc = candidates[cand_idx + 1]
                next_label = next_acc.get("label") if isinstance(next_acc, dict) else "next account"
                emit(
                    {
                        "type": "log",
                        "message": f"Account '{acc.get('label') if acc else 'default'}' hit {type(exc).__name__} — failing over to '{next_label}'…",
                    }
                )
                continue
            raise

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No account candidate succeeded.")


def _execute_scrape_attempt(
    config: dict[str, Any],
    *,
    parsed: ParsedTarget,
    mode_override: str | None,
    cancel_event: threading.Event,
    emit: EmitFn,
    cookies_file: Path,
    state_file: Path,
    account: dict[str, Any] | None,
    accounts_file: Path,
    store_mod: Any,
) -> dict[str, Any]:
    use_cookies = bool(config.get("use_cookies", True))
    limit = max(0, min(int(config.get("limit", 10)), 200))
    comments_limit = max(0, min(int(config.get("comments_limit", 0)), 100))
    include_replies = bool(config.get("include_replies", False))
    members_limit = max(0, min(int(config.get("members_limit", 0)), 200))
    reactors_limit = max(0, min(int(config.get("reactors_limit", 0)), 200))
    followers_limit = max(0, min(int(config.get("followers_limit", 0)), 200))
    followees_limit = max(0, min(int(config.get("followees_limit", 0)), 200))
    full_metadata = bool(config.get("full_metadata", False))
    feed_kind = str(config.get("feed_kind", "posts"))
    delay_sec = float(config.get("delay_sec") or 0.0)
    proxy = config.get("proxy") or (account.get("proxy") if account else None)
    user_agent = config.get("user_agent") or (account.get("user_agent") if account else None)
    cursor_state = config.get("cursor_state") or None
    inline_cookies = config.get("cookies")

    on_refreshed = None
    if inline_cookies is None and account is not None:
        inline_cookies = account.get("cookies")
        acc_id = account["id"]
        if store_mod is not None:
            on_refreshed = lambda upd: store_mod.mark_account_runtime(
                acc_id,
                cookie_updates=upd,
                accounts_file=accounts_file,
            )

    if config.get("cookies") is not None:
        auth_mode_label = "authenticated · per-request cookies"
    elif account is not None:
        auth_mode_label = f"account: {account.get('label') or account.get('id')}"
    elif use_cookies:
        auth_mode_label = "authenticated"
    else:
        auth_mode_label = "anonymous"

    emit(
        {
            "type": "log",
            "message": f"{'Resuming' if cursor_state else 'Starting'} {parsed.mode} scrape ({auth_mode_label}) → {parsed.label}",
        }
    )

    ctx = build_context(
        use_cookies=use_cookies,
        cookies_file=cookies_file,
        state_file=state_file,
        inline_cookies=inline_cookies,
        on_cookies_refreshed=on_refreshed,
        user_agent=user_agent,
        proxy=proxy,
        delay_sec=delay_sec,
        jitter=True,
        emit=emit,
        cancel_event=cancel_event,
    )

    if parsed.id_kind == "share_url":
        emit({"type": "log", "message": f"Resolving share link redirect: {parsed.target}"})
        resp = ctx.get(parsed.target)
        final_url = str(resp.url)
        emit({"type": "log", "message": f"Resolved to: {final_url}"})
        parsed = parse_target(final_url, mode_override=mode_override)

    result: dict[str, Any] = {
        "parsed": parsed.to_dict(),
        "metadata": None,
        "items": [],
        "next_cursor_state": None,
    }

    def push_item(item: dict[str, Any]) -> None:
        result["items"].append(item)
        emit({"type": "item", "index": len(result["items"]), "item": item})

    primary_iterator: Any = None
    try:
        if parsed.mode == "group":
            _check_cancel(cancel_event)
            if parsed.id_kind == "group_id" or parsed.target.isdigit():
                group = fgs.Group.from_group_id(ctx, group_id=parsed.target)
            else:
                group = fgs.Group.from_groupname(ctx, groupname=parsed.target)

            meta = {
                "kind": "group",
                "id": _safe(group, "id"),
                "display_name": _safe(group, "display_name") or parsed.target,
                "url": _safe(group, "url"),
                "member_count": _safe(group, "member_count"),
                "privacy_info": _safe(group, "privacy_info"),
                "discoverability_info": _safe(group, "discoverability_info"),
                "creation_time": _safe(group, "creation_time"),
                "created_at_utc": fmt_ts(_safe(group, "creation_time")),
                "description": _safe(group, "description"),
                "profile_picture_url": _safe(group, "profile_picture_url"),
            }
            result["metadata"] = meta
            emit({"type": "metadata", "metadata": meta})

            if limit > 0:
                if feed_kind == "photos":
                    primary_iterator = group.get_photo_posts()
                    emit({"type": "log", "message": f"Fetching up to {limit} group photo posts…"})
                elif feed_kind == "videos":
                    primary_iterator = group.get_video_posts()
                    emit({"type": "log", "message": f"Fetching up to {limit} group video posts…"})
                else:
                    primary_iterator = group.get_posts()
                    emit({"type": "log", "message": f"Fetching up to {limit} group posts…"})

                if _thaw_if_matching(primary_iterator, cursor_state):
                    emit({"type": "log", "message": "Restored saved pagination cursor."})

                for post in _take_exact(primary_iterator, limit, cancel_event):
                    push_item(
                        serialize_post(
                            post,
                            max_comments=comments_limit,
                            include_replies=include_replies,
                            full=full_metadata,
                            cancel_event=cancel_event,
                        )
                    )
                result["next_cursor_state"] = _freeze_if_more(primary_iterator)

            if members_limit > 0:
                emit({"type": "log", "message": f"Fetching up to {members_limit} group members…"})
                m_iter = group.get_members()
                if limit == 0 and _thaw_if_matching(m_iter, cursor_state):
                    primary_iterator = m_iter
                    emit({"type": "log", "message": "Restored saved member pagination cursor."})
                for member in _take_exact(m_iter, members_limit, cancel_event):
                    push_item(
                        {
                            "kind": "member",
                            "model": "GroupMember",
                            "join_status": _safe(member, "join_status"),
                            "contribution_score": _safe(member, "contribution_score"),
                            "owner": _serialize_profile_brief(_safe(member, "profile")),
                        }
                    )
                if limit == 0:
                    result["next_cursor_state"] = _freeze_if_more(m_iter)

        elif parsed.mode == "profile":
            _check_cancel(cancel_event)
            if parsed.id_kind == "user_id" or parsed.target.isdigit():
                user = fgs.Profile.from_user_id(ctx, user_id=parsed.target)
            else:
                user = fgs.Profile.from_username(ctx, username=parsed.target)

            meta = {
                "kind": "profile",
                "id": _safe(user, "id"),
                "username": _safe(user, "username"),
                "display_name": _safe(user, "display_name"),
                "alternate_name": _safe(user, "alternate_name"),
                "url": _safe(user, "url"),
                "is_verified": _safe(user, "is_verified"),
                "category": _safe(user, "category"),
                "followers_count": _safe(user, "followers_count"),
                "followees_count": _safe(user, "followees_count"),
                "friends_count": _safe(user, "friends_count"),
                "biography": _safe(user, "biography"),
                "description": _safe(user, "description"),
                "current_location": _safe(user, "current_location"),
                "hometown": _safe(user, "hometown"),
                "works": _safe(user, "works"),
                "links": _safe(user, "links"),
                "contacts": _safe(user, "contacts"),
                "business_rating": _safe(user, "business_rating"),
                "business_address": _safe(user, "business_address"),
                "business_hours": _safe(user, "business_hours"),
                "profile_picture_url": _safe(user, "profile_picture_url"),
            }
            result["metadata"] = meta
            emit({"type": "metadata", "metadata": meta})

            if limit > 0:
                if feed_kind == "photos":
                    primary_iterator = user.get_photo_posts()
                    emit({"type": "log", "message": f"Fetching up to {limit} profile photo posts…"})
                elif feed_kind == "videos":
                    primary_iterator = user.get_video_posts()
                    emit({"type": "log", "message": f"Fetching up to {limit} profile videos/reels…"})
                else:
                    primary_iterator = user.get_posts()
                    emit({"type": "log", "message": f"Fetching up to {limit} profile posts…"})

                if _thaw_if_matching(primary_iterator, cursor_state):
                    emit({"type": "log", "message": "Restored saved pagination cursor."})

                for post in _take_exact(primary_iterator, limit, cancel_event):
                    push_item(
                        serialize_post(
                            post,
                            max_comments=comments_limit,
                            include_replies=include_replies,
                            full=full_metadata,
                            cancel_event=cancel_event,
                        )
                    )
                result["next_cursor_state"] = _freeze_if_more(primary_iterator)

            if followers_limit > 0:
                emit({"type": "log", "message": f"Fetching up to {followers_limit} followers…"})
                f_iter = user.get_followers()
                for prof in _take_exact(f_iter, followers_limit, cancel_event):
                    brief = _serialize_profile_brief(prof) or {}
                    push_item(
                        {
                            "kind": "profile_ref",
                            "model": "Follower",
                            "id": brief.get("id"),
                            "display_name": brief.get("display_name"),
                            "url": brief.get("url"),
                            "profile_picture_url": brief.get("profile_picture_url"),
                            "owner": brief,
                        }
                    )

            if followees_limit > 0:
                emit({"type": "log", "message": f"Fetching up to {followees_limit} followees…"})
                fe_iter = user.get_followees()
                for prof in _take_exact(fe_iter, followees_limit, cancel_event):
                    brief = _serialize_profile_brief(prof) or {}
                    push_item(
                        {
                            "kind": "profile_ref",
                            "model": "Followee",
                            "id": brief.get("id"),
                            "display_name": brief.get("display_name"),
                            "url": brief.get("url"),
                            "profile_picture_url": brief.get("profile_picture_url"),
                            "owner": brief,
                        }
                    )

        elif parsed.mode == "post":
            _check_cancel(cancel_event)
            if parsed.id_kind == "pfbid":
                post_obj = fgs.Post.from_pfbid(ctx, pfbid=parsed.target)
            elif parsed.id_kind == "media_post_id":
                post_obj = fgs.MediaPost.from_media_post_id(ctx, media_post_id=parsed.target)
            else:
                post_obj = fgs.Post.from_any_id(ctx, any_post_id=parsed.target)

            serialized = serialize_post(post_obj, max_comments=0, full=False, cancel_event=cancel_event)
            meta = {
                "kind": "post",
                "id": serialized["id"],
                "model": serialized["model"],
                "url": serialized["url"],
                "text": serialized["text"],
                "created_at_utc": serialized["created_at_utc"],
                "reaction_count": serialized["reaction_count"],
                "comments_count": serialized["comments_count"],
                "share_count": serialized["share_count"],
                "owner": serialized["owner"],
                "images": serialized["images"],
                "videos": serialized["videos"],
            }
            result["metadata"] = meta
            emit({"type": "metadata", "metadata": meta})

            if comments_limit > 0 and hasattr(post_obj, "get_comments"):
                emit({"type": "log", "message": f"Fetching up to {comments_limit} comments…"})
                primary_iterator = post_obj.get_comments()
                if _thaw_if_matching(primary_iterator, cursor_state):
                    emit({"type": "log", "message": "Restored saved comment pagination cursor."})
                for comment in _take_exact(primary_iterator, comments_limit, cancel_event):
                    push_item(
                        serialize_comment(
                            comment,
                            include_replies=include_replies,
                            cancel_event=cancel_event,
                        )
                    )
                result["next_cursor_state"] = _freeze_if_more(primary_iterator)

            if reactors_limit > 0 and hasattr(post_obj, "get_reactors"):
                emit({"type": "log", "message": f"Fetching up to {reactors_limit} reactors…"})
                for reactor in _take_exact(post_obj.get_reactors(), reactors_limit, cancel_event):
                    push_item(
                        {
                            "kind": "reactor",
                            "model": "Reactor",
                            "reaction_type": _safe(reactor, "reaction_type"),
                            "owner": _serialize_profile_brief(_safe(reactor, "profile")),
                        }
                    )

        elif parsed.mode == "search":
            _check_cancel(cancel_event)
            filter_type = str(config.get("filter_type") or parsed.extra.get("filter_type") or "group")
            exact_match = bool(config.get("exact_match", False))
            meta = {
                "kind": "search",
                "query": parsed.target,
                "filter_type": filter_type,
                "exact_match": exact_match,
            }
            result["metadata"] = meta
            emit({"type": "metadata", "metadata": meta})

            engine = fgs.SearchEngine(ctx)
            emit({"type": "log", "message": f"Searching Facebook ({filter_type}) for {parsed.target!r}…"})
            primary_iterator = engine.general.search(
                parsed.target,
                filter_type=filter_type,
                exact_match=exact_match,
            )
            if _thaw_if_matching(primary_iterator, cursor_state):
                emit({"type": "log", "message": "Restored saved search pagination cursor."})
            for item in _take_exact(primary_iterator, limit, cancel_event):
                if isinstance(item, fgs.PostBase):
                    push_item(serialize_post(item, max_comments=0, full=False, cancel_event=cancel_event))
                else:
                    raw = item._asdict() if hasattr(item, "_asdict") else {}
                    push_item(
                        {
                            "kind": "search_result",
                            "model": type(item).__name__,
                            "id": raw.get("id") or _safe(item, "id"),
                            "display_name": raw.get("display_name") or raw.get("name"),
                            "url": raw.get("url"),
                            "member_count": raw.get("member_count"),
                            "privacy_info": raw.get("privacy_info"),
                            "followers_count": raw.get("followers_count"),
                            "category": raw.get("category"),
                            "profile_picture_url": raw.get("profile_picture_url"),
                        }
                    )
            result["next_cursor_state"] = _freeze_if_more(primary_iterator)

        elif parsed.mode == "ads":
            _check_cancel(cancel_event)
            if parsed.id_kind == "ad_id":
                ad = fgs.Advertisement.from_ad_id(ctx, ad_id=parsed.target)
                result["metadata"] = {"kind": "ads", "ad_id": parsed.target}
                emit({"type": "metadata", "metadata": result["metadata"]})
                push_item(_serialize_ad(ad))
            else:
                country = str(config.get("country") or parsed.extra.get("country") or "ALL").upper()
                status = str(config.get("status") or parsed.extra.get("status") or "ACTIVE").upper()
                page_id = str(config.get("page_id") or parsed.extra.get("page_id") or "0").strip() or "0"
                meta = {
                    "kind": "ads",
                    "query": parsed.target,
                    "country": country,
                    "status": status,
                    "page_id": page_id,
                }
                result["metadata"] = meta
                emit({"type": "metadata", "metadata": meta})

                engine = fgs.SearchEngine(ctx)
                emit(
                    {
                        "type": "log",
                        "message": f"Searching Ad Library for {parsed.target!r} (country={country}, status={status})…",
                    }
                )
                primary_iterator = engine.ad_library.search(
                    query=parsed.target,
                    filter_page_id=page_id,
                    filter_active_status=status,
                    filter_country=country,
                )
                if _thaw_if_matching(primary_iterator, cursor_state):
                    emit({"type": "log", "message": "Restored saved Ad Library cursor."})
                for ad in _take_exact(primary_iterator, limit, cancel_event):
                    push_item(_serialize_ad(ad))
                result["next_cursor_state"] = _freeze_if_more(primary_iterator)

        elif parsed.mode == "marketplace":
            _check_cancel(cancel_event)
            if parsed.id_kind == "listing_id":
                listing = fgs.MarketplaceListing.from_listing_id(ctx, listing_id=parsed.target)
                item = serialize_marketplace_listing(listing, full=False, cancel_event=cancel_event)
                result["metadata"] = {
                    "kind": "marketplace",
                    "listing_id": parsed.target,
                    "display_name": item.get("title") or f"Listing #{parsed.target}",
                    "url": item.get("url"),
                    "description": item.get("description"),
                }
                emit({"type": "metadata", "metadata": result["metadata"]})
                push_item(item)
            else:
                lat = float(config.get("marketplace_lat") if config.get("marketplace_lat") is not None else 30.0444)
                lng = float(config.get("marketplace_lng") if config.get("marketplace_lng") is not None else 31.2357)
                radius_km = int(config.get("marketplace_radius_km") or 100)
                price_min = int(config.get("marketplace_price_min") or parsed.extra.get("price_min") or 0)
                price_max_raw = config.get("marketplace_price_max") or parsed.extra.get("price_max")
                price_max = int(price_max_raw) if price_max_raw else 2147483647
                condition = (config.get("marketplace_condition") or "").strip() or None
                last_n_days_raw = config.get("marketplace_last_n_days") or parsed.extra.get("last_n_days")
                last_n_days = int(last_n_days_raw) if last_n_days_raw else None
                sort_by = (config.get("marketplace_sort_by") or "").strip() or None

                meta = {
                    "kind": "marketplace",
                    "query": parsed.target,
                    "lat": lat,
                    "lng": lng,
                    "radius_km": radius_km,
                    "price_min": price_min,
                    "price_max": None if price_max == 2147483647 else price_max,
                    "condition": condition,
                    "sort_by": sort_by,
                }
                result["metadata"] = meta
                emit({"type": "metadata", "metadata": meta})

                engine = fgs.SearchEngine(ctx)
                emit({"type": "log", "message": f"Searching Marketplace for {parsed.target!r} (radius={radius_km}km)…"})
                primary_iterator = engine.marketplace.search(
                    query=parsed.target,
                    is_stock_available=True,
                    filter_location_latitude=lat,
                    filter_location_longitude=lng,
                    filter_price_lower_bound=price_min,
                    filter_price_upper_bound=price_max,
                    filter_radius_km=radius_km,
                    item_condition=condition,
                    last_n_days=last_n_days,
                    sort_by=sort_by,
                )
                if _thaw_if_matching(primary_iterator, cursor_state):
                    emit({"type": "log", "message": "Restored saved Marketplace cursor."})
                for listing in _take_exact(primary_iterator, limit, cancel_event):
                    push_item(
                        serialize_marketplace_listing(
                            listing,
                            full=full_metadata,
                            cancel_event=cancel_event,
                        )
                    )
                result["next_cursor_state"] = _freeze_if_more(primary_iterator)
        else:
            raise ValueError(f"Unsupported mode: {parsed.mode}")
    except ScrapeCancelled:
        # Preserve cursor even if stopped mid-stream so the caller can resume later
        if primary_iterator is not None:
            result["next_cursor_state"] = _freeze_if_more(primary_iterator)
        raise

    return result
