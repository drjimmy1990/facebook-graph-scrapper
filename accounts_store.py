"""Thread-safe multi-account Facebook cookie store with per-account UA/proxy,
automatic migration from legacy facebook_cookies.json, round-robin rotation,
and live health status tracking.

Raw cookie values are NEVER returned by public view helpers.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
from typing import Any
from urllib.parse import urlparse

from scraper_core import (
    DEFAULT_COOKIES_FILE,
    DEFAULT_STATE_FILE,
    get_stored_user_agent,
    parse_and_validate_cookies,
    verify_cookies_live,
)


DEFAULT_ACCOUNTS_FILE = Path("accounts.json")
_ACCOUNTS_LOCK = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mask_proxy(proxy: str | None) -> str | None:
    if not proxy:
        return None
    try:
        u = urlparse(proxy)
        host = u.hostname or ""
        port = f":{u.port}" if u.port else ""
        scheme = f"{u.scheme}://" if u.scheme else ""
        auth = "***@" if (u.username or u.password) else ""
        return f"{scheme}{auth}{host}{port}" if host else "***"
    except Exception:
        return "***"


def public_account_view(acc: dict[str, Any], *, active_account_id: str | None = None) -> dict[str, Any]:
    """Return safe, secret-free metadata for a saved cookie account."""
    cookies = acc.get("cookies") or []
    names = {c.get("name") for c in cookies if isinstance(c, dict)}
    return {
        "id": acc.get("id"),
        "label": acc.get("label") or f"UID {acc.get('user_id')}",
        "user_id": acc.get("user_id"),
        "cookie_count": len(cookies),
        "has_session_cookies": ("c_user" in names and "xs" in names),
        "user_agent_matched": bool(acc.get("user_agent")),
        "proxy_set": bool(acc.get("proxy")),
        "proxy_masked": _mask_proxy(acc.get("proxy")),
        "status": acc.get("status") or "unknown",
        "status_message": acc.get("status_message"),
        "last_verified_at": acc.get("last_verified_at"),
        "last_used_at": acc.get("last_used_at"),
        "added_at": acc.get("added_at"),
        "is_active": acc.get("id") == active_account_id,
    }


def _empty_store() -> dict[str, Any]:
    return {
        "active_account_id": None,
        "rotation_index": 0,
        "accounts": [],
    }


def _write_store_locked(store: dict[str, Any], accounts_file: Path) -> None:
    accounts_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = accounts_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, accounts_file)
    try:
        os.chmod(accounts_file, 0o600)
    except OSError:
        pass


def _load_store_locked(
    accounts_file: Path,
    *,
    legacy_cookies_file: Path | None = None,
    state_file: Path | None = None,
) -> dict[str, Any]:
    if accounts_file.exists():
        try:
            data = json.loads(accounts_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("accounts"), list):
                data.setdefault("active_account_id", None)
                data.setdefault("rotation_index", 0)
                return data
        except Exception:
            pass

    store = _empty_store()

    # One-time seamless migration from legacy facebook_cookies.json
    if legacy_cookies_file and legacy_cookies_file.exists():
        try:
            raw = legacy_cookies_file.read_text(encoding="utf-8")
            parsed = parse_and_validate_cookies(raw)
            if parsed["valid_format"] and parsed["user_id"]:
                uid = parsed["user_id"]
                acc_id = f"acc_{uid}"
                ua = get_stored_user_agent(state_file) if state_file else None
                store["accounts"].append(
                    {
                        "id": acc_id,
                        "label": f"Account {uid[-4:]}",
                        "user_id": uid,
                        "cookies": parsed["cookies"],
                        "user_agent": ua,
                        "proxy": None,
                        "status": "unknown",
                        "status_message": None,
                        "last_verified_at": None,
                        "last_used_at": None,
                        "added_at": _utc_now_iso(),
                    }
                )
                store["active_account_id"] = acc_id
                _write_store_locked(store, accounts_file)
        except Exception:
            pass

    return store


def list_accounts(
    *,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
    legacy_cookies_file: Path | None = DEFAULT_COOKIES_FILE,
    state_file: Path | None = DEFAULT_STATE_FILE,
) -> dict[str, Any]:
    with _ACCOUNTS_LOCK:
        store = _load_store_locked(
            accounts_file,
            legacy_cookies_file=legacy_cookies_file,
            state_file=state_file,
        )
        active_id = store.get("active_account_id")
        accounts = [public_account_view(a, active_account_id=active_id) for a in store["accounts"]]
        return {
            "active_account_id": active_id,
            "auto_rotate": active_id == "auto",
            "count": len(accounts),
            "accounts": accounts,
        }


def add_or_update_account(
    raw_cookies: Any,
    *,
    label: str | None = None,
    user_agent: str | None = None,
    proxy: str | None = None,
    set_active: bool = True,
    account_id: str | None = None,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
    legacy_cookies_file: Path | None = DEFAULT_COOKIES_FILE,
    state_file: Path | None = DEFAULT_STATE_FILE,
) -> dict[str, Any]:
    """Validate cookies (all 3 formats) and add or update a named account."""
    parsed = parse_and_validate_cookies(raw_cookies)
    if not parsed["valid_format"]:
        raise ValueError(" ".join(parsed["errors"]))

    uid = parsed["user_id"] or "unknown"
    target_id = (account_id or "").strip() or f"acc_{uid}"
    clean_label = (label or "").strip() or None
    clean_ua = (user_agent or "").strip() or None
    clean_proxy = (proxy or "").strip() or None

    with _ACCOUNTS_LOCK:
        store = _load_store_locked(
            accounts_file,
            legacy_cookies_file=legacy_cookies_file,
            state_file=state_file,
        )

        existing = next(
            (a for a in store["accounts"] if a.get("id") == target_id or a.get("user_id") == uid),
            None,
        )
        now = _utc_now_iso()

        if existing is not None:
            existing["cookies"] = parsed["cookies"]
            existing["user_id"] = uid
            if clean_label:
                existing["label"] = clean_label
            if clean_ua:
                existing["user_agent"] = clean_ua
            if proxy is not None:
                existing["proxy"] = clean_proxy
            existing["status"] = "unknown"
            existing["status_message"] = None
            saved_acc = existing
            created = False
        else:
            saved_acc = {
                "id": target_id,
                "label": clean_label or f"Account {uid[-4:]}",
                "user_id": uid,
                "cookies": parsed["cookies"],
                "user_agent": clean_ua,
                "proxy": clean_proxy,
                "status": "unknown",
                "status_message": None,
                "last_verified_at": None,
                "last_used_at": None,
                "added_at": now,
            }
            store["accounts"].append(saved_acc)
            created = True

        if set_active or not store.get("active_account_id"):
            store["active_account_id"] = saved_acc["id"]

        _write_store_locked(store, accounts_file)
        active_id = store["active_account_id"]

    return {
        "saved": True,
        "created": created,
        "format_detected": parsed["format_detected"],
        "warnings": parsed["warnings"],
        "account": public_account_view(saved_acc, active_account_id=active_id),
        "active_account_id": active_id,
    }


def set_active_account(
    account_id: str,
    *,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
    legacy_cookies_file: Path | None = DEFAULT_COOKIES_FILE,
    state_file: Path | None = DEFAULT_STATE_FILE,
) -> dict[str, Any]:
    target = (account_id or "").strip()
    with _ACCOUNTS_LOCK:
        store = _load_store_locked(
            accounts_file,
            legacy_cookies_file=legacy_cookies_file,
            state_file=state_file,
        )
        if target == "auto":
            store["active_account_id"] = "auto"
        else:
            found = next((a for a in store["accounts"] if a.get("id") == target), None)
            if not found:
                raise KeyError(f"Account not found: {target}")
            store["active_account_id"] = found["id"]
        _write_store_locked(store, accounts_file)
        return {
            "active_account_id": store["active_account_id"],
            "auto_rotate": store["active_account_id"] == "auto",
        }


def delete_account(
    account_id: str,
    *,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
    legacy_cookies_file: Path | None = DEFAULT_COOKIES_FILE,
    state_file: Path | None = DEFAULT_STATE_FILE,
) -> dict[str, Any]:
    with _ACCOUNTS_LOCK:
        store = _load_store_locked(
            accounts_file,
            legacy_cookies_file=legacy_cookies_file,
            state_file=state_file,
        )
        before = len(store["accounts"])
        store["accounts"] = [a for a in store["accounts"] if a.get("id") != account_id]
        deleted = len(store["accounts"]) < before
        if not deleted:
            raise KeyError(f"Account not found: {account_id}")

        if store.get("active_account_id") == account_id:
            store["active_account_id"] = store["accounts"][0]["id"] if store["accounts"] else None
        elif store.get("active_account_id") == "auto" and not store["accounts"]:
            store["active_account_id"] = None

        _write_store_locked(store, accounts_file)
        return {
            "deleted": True,
            "account_id": account_id,
            "active_account_id": store.get("active_account_id"),
            "remaining": len(store["accounts"]),
        }


def verify_stored_account(
    account_id: str,
    *,
    fallback_user_agent: str | None = None,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
    legacy_cookies_file: Path | None = DEFAULT_COOKIES_FILE,
    state_file: Path | None = DEFAULT_STATE_FILE,
) -> dict[str, Any]:
    """Run a live Facebook verification on a saved account and persist its updated health status."""
    with _ACCOUNTS_LOCK:
        store = _load_store_locked(
            accounts_file,
            legacy_cookies_file=legacy_cookies_file,
            state_file=state_file,
        )
        acc = next((a for a in store["accounts"] if a.get("id") == account_id), None)
        if not acc:
            raise KeyError(f"Account not found: {account_id}")
        raw_cookies = list(acc.get("cookies") or [])
        proxy = acc.get("proxy")
        ua = acc.get("user_agent") or fallback_user_agent

    result = verify_cookies_live(raw_cookies, proxy=proxy, user_agent=ua)

    with _ACCOUNTS_LOCK:
        store = _load_store_locked(accounts_file)
        acc = next((a for a in store["accounts"] if a.get("id") == account_id), None)
        if acc:
            acc["status"] = result["status"]
            acc["status_message"] = result["message"]
            acc["last_verified_at"] = _utc_now_iso()
            _write_store_locked(store, accounts_file)
            result["account"] = public_account_view(acc, active_account_id=store.get("active_account_id"))
    return result


def resolve_account_candidates(
    requested_account_id: str | None = None,
    *,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
    legacy_cookies_file: Path | None = DEFAULT_COOKIES_FILE,
    state_file: Path | None = DEFAULT_STATE_FILE,
) -> list[dict[str, Any]]:
    """Return ordered account candidate(s) for a scrape job.

    - Specific `account_id`: returns `[account]`.
    - `"auto"` (or active == `"auto"`): rotates round-robin across healthy accounts first,
      leaving other accounts as failover backups.
    """
    with _ACCOUNTS_LOCK:
        store = _load_store_locked(
            accounts_file,
            legacy_cookies_file=legacy_cookies_file,
            state_file=state_file,
        )
        accounts = store["accounts"]
        if not accounts:
            return []

        req = (requested_account_id or "").strip() or store.get("active_account_id") or accounts[0]["id"]

        if req == "auto":
            healthy = [a for a in accounts if a.get("status") not in {"expired", "checkpoint"}]
            pool = healthy if healthy else list(accounts)
            idx = int(store.get("rotation_index") or 0) % len(pool)
            ordered = pool[idx:] + pool[:idx]
            store["rotation_index"] = (idx + 1) % len(pool)
            _write_store_locked(store, accounts_file)
            return [dict(a) for a in ordered]

        match = next((a for a in accounts if a.get("id") == req), None)
        if not match:
            raise KeyError(f"Saved cookie account not found: {req}")
        return [dict(match)]


def mark_account_runtime(
    account_id: str,
    *,
    status: str | None = None,
    status_message: str | None = None,
    touch_used: bool = False,
    cookie_updates: dict[str, str] | None = None,
    accounts_file: Path = DEFAULT_ACCOUNTS_FILE,
) -> None:
    """Update last_used_at, health status, or refreshed Set-Cookie values for one saved account."""
    with _ACCOUNTS_LOCK:
        if not accounts_file.exists():
            return
        store = _load_store_locked(accounts_file)
        acc = next((a for a in store["accounts"] if a.get("id") == account_id), None)
        if not acc:
            return
        changed = False
        if touch_used:
            acc["last_used_at"] = _utc_now_iso()
            changed = True
        if status is not None and acc.get("status") != status:
            acc["status"] = status
            acc["status_message"] = status_message
            changed = True
        if cookie_updates:
            stored_cookies = acc.get("cookies") or []
            by_name = {c["name"]: c for c in stored_cookies if isinstance(c, dict) and "name" in c}
            for name, val in cookie_updates.items():
                if name in by_name:
                    if str(by_name[name].get("value")) != val:
                        by_name[name]["value"] = val
                        changed = True
                else:
                    entry = {"name": name, "value": val, "domain": ".facebook.com", "path": "/"}
                    stored_cookies.append(entry)
                    by_name[name] = entry
                    changed = True
            acc["cookies"] = stored_cookies
        if changed:
            _write_store_locked(store, accounts_file)
