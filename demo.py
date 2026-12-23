"""Quick CLI harness to test facebook-gql-scraper (groups, profiles, posts, search).

Examples:
    # Anonymous test on a public group (by group ID or groupname)
    uv run python demo.py group 2781022932139267 --limit 5
    uv run python demo.py group workingmemes --limit 5

    # Authenticated test using exported cookies JSON
    uv run python demo.py group 2781022932139267 --cookies facebook_cookies.json --limit 10 --comments 3

    # Test a profile
    uv run python demo.py profile Ishowspeed --limit 5

    # Test general search for groups
    uv run python demo.py search "python" --type group --limit 5

    # Save scraped results to JSON
    uv run python demo.py group workingmemes --limit 5 --out output/group_sample.json
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import inspect
import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import facebook_gql_scraper as fgs
from facebook_gql_scraper.facebookOperationDiscovery import _RUNTIME
from py_mini_racer import MiniRacer
import requests


class FastOperationDiscovery(fgs.FacebookOperationDiscovery):
    """Speeds up cold-cache doc_id discovery by fetching JS bundles concurrently
    and targeting only the requested GraphQL operation inside V8."""

    def __init__(self, context: fgs.FacebookContext, max_workers: int = 24, **kwargs: Any):
        super().__init__(context, **kwargs)
        self.max_workers = max_workers

    def discover_operation(self, page_url: str, operation_name: str) -> dict:
        response = self.context.get(page_url)
        response.raise_for_status()

        script_urls = self._get_script_urls(response.text, page_url)
        total = len(script_urls)
        if not self.context.quiet:
            print(f"  [discovery] {operation_name}: scanning {total} JS bundles concurrently...", flush=True)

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
            try:
                resp = _get_session().get(url, timeout=15)
                resp.raise_for_status()
                src = resp.text
                if operation_name not in src and "relayprovider" not in src:
                    return ""
                return self._prepare_bundle(src)
            except Exception:
                return ""

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            sources = list(pool.map(_fetch, script_urls))

        matched = [s for s in sources if s]
        if not self.context.quiet:
            print(f"  [discovery] {operation_name}: matched {len(matched)}/{total} bundles, evaluating in V8...", flush=True)

        runtime = MiniRacer()
        runtime.eval(_RUNTIME)
        for source in matched:
            try:
                runtime.eval(source, timeout_sec=self.timeout_sec)
            except Exception:
                pass

        operations = self._collect_target(runtime, operation_name)
        operation = operations.get(operation_name)
        if not operation:
            return {}
        return self._resolve_pv_domains(runtime, operation)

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


def _fmt_ts(ts: int | None) -> str | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except (OSError, OverflowError, ValueError):
        return str(ts)


def _safe(obj: Any, attr: str, default: Any = None) -> Any:
    try:
        return getattr(obj, attr, default)
    except Exception:
        return default


def _serialize_profile_brief(profile: Any) -> dict[str, Any] | None:
    if profile is None:
        return None
    raw = getattr(profile, "_data", None) or {}
    return {
        "id": raw.get("id") or _safe(profile, "id"),
        "display_name": raw.get("display_name") or raw.get("name"),
        "username": raw.get("username"),
        "url": raw.get("url"),
    }


def _serialize_post(post: Any, max_comments: int = 0, full: bool = False) -> dict[str, Any]:
    if full and hasattr(post, "ensure_full_metadata"):
        post.ensure_full_metadata()
    raw = post._asdict() if hasattr(post, "_asdict") else {}
    owner = getattr(post, "_owner", None) or raw.get("author") or raw.get("owner")
    owner_dict = (
        _serialize_profile_brief(owner)
        if hasattr(owner, "_data")
        else (owner if isinstance(owner, dict) else None)
    )
    creation_time = raw.get("creation_time")
    data: dict[str, Any] = {
        "type": type(post).__name__,
        "id": raw.get("id"),
        "parent_post_id": raw.get("parent_post_id"),
        "creation_time": creation_time,
        "created_at_utc": _fmt_ts(creation_time),
        "url": raw.get("url"),
        "title": raw.get("title"),
        "text": raw.get("text"),
        "reaction_count": raw.get("reaction_count"),
        "comments_count": raw.get("comments_count"),
        "share_count": raw.get("share_count"),
        "media": raw.get("media"),
        "media_posts": raw.get("media_posts"),
        "attachments": raw.get("attachments"),
        "owner": owner_dict,
    }
    if max_comments > 0 and hasattr(post, "get_comments"):
        comments = []
        for idx, comment in enumerate(post.get_comments()):
            if idx >= max_comments:
                break
            c_raw = comment._asdict() if hasattr(comment, "_asdict") else {}
            c_ts = c_raw.get("creation_time")
            c_owner = getattr(comment, "_owner", None) or c_raw.get("author") or c_raw.get("owner")
            c_owner_dict = (
                _serialize_profile_brief(c_owner)
                if hasattr(c_owner, "_data")
                else (c_owner if isinstance(c_owner, dict) else None)
            )
            comments.append(
                {
                    "id": c_raw.get("id"),
                    "text": c_raw.get("text"),
                    "creation_time": c_ts,
                    "created_at_utc": _fmt_ts(c_ts),
                    "reaction_count": c_raw.get("reaction_count"),
                    "reply_count": c_raw.get("reply_count"),
                    "owner": c_owner_dict,
                }
            )
        data["comments_sample"] = comments
    return data


def build_context(cookies_path: str | None, quiet: bool, debug: bool) -> fgs.FacebookContext:
    params = inspect.signature(fgs.FacebookContext.__init__).parameters
    kwargs: dict[str, Any] = {"quiet": quiet, "debug": debug}
    if cookies_path:
        path = Path(cookies_path)
        if not path.exists():
            raise FileNotFoundError(f"Cookies file not found: {path}")
        print(f"[auth] Authenticated mode using cookies: {path}")
        kwargs["cookies_file"] = str(path)
        if "login" in params:
            kwargs["login"] = True
    else:
        print("[auth] Anonymous mode (no cookies file provided)")
        if "login" in params:
            kwargs["login"] = False
    ctx = fgs.FacebookContext(**kwargs)
    ctx.operation_discovery = FastOperationDiscovery(ctx)
    return ctx


def run_group(ctx: fgs.FacebookContext, target: str, limit: int, max_comments: int, members_limit: int, full: bool = False) -> dict[str, Any]:
    if target.isdigit():
        group = fgs.Group.from_group_id(ctx, group_id=target)
    else:
        group = fgs.Group.from_groupname(ctx, groupname=target)

    result: dict[str, Any] = {
        "group": {
            "id": _safe(group, "id"),
            "display_name": _safe(group, "display_name"),
            "url": _safe(group, "url"),
            "member_count": _safe(group, "member_count"),
            "privacy_info": _safe(group, "privacy_info"),
            "discoverability_info": _safe(group, "discoverability_info"),
            "creation_time": _safe(group, "creation_time"),
            "created_at_utc": _fmt_ts(_safe(group, "creation_time")),
            "description": _safe(group, "description"),
        },
        "posts": [],
    }

    print(f"\nGroup: {result['group']['display_name']} (ID: {result['group']['id']})")
    print(f"Members: {result['group']['member_count']} | Privacy: {result['group']['privacy_info']}")
    print(f"URL: {result['group']['url']}\n")

    if limit > 0:
        print(f"Fetching up to {limit} posts...")
        for idx, post in enumerate(group.get_posts()):
            if idx >= limit:
                break
            serialized = _serialize_post(post, max_comments=max_comments, full=full)
            result["posts"].append(serialized)
            media_kind = (serialized.get("media") or {}).get("type") if isinstance(serialized.get("media"), dict) else None
            preview = (serialized["text"] or (f"[{media_kind} media]" if media_kind else "")).replace("\n", " ")[:120]
            author = (serialized["owner"] or {}).get("display_name") or "Unknown"
            print(
                f"  [{idx + 1}] ({serialized['type']}) id={serialized['id']} by {author} | "
                f"reactions={serialized['reaction_count']} comments={serialized['comments_count']} | {preview!r}"
            )

    if members_limit > 0:
        print(f"\nFetching up to {members_limit} members...")
        members = []
        for idx, member in enumerate(group.get_members()):
            if idx >= members_limit:
                break
            m = {
                "join_status": _safe(member, "join_status"),
                "contribution_score": _safe(member, "contribution_score"),
                "profile": _serialize_profile_brief(_safe(member, "profile")),
            }
            members.append(m)
            print(f"  [{idx + 1}] {(m['profile'] or {}).get('display_name')} | {m['join_status']}")
        result["members"] = members

    return result


def run_profile(ctx: fgs.FacebookContext, target: str, limit: int, max_comments: int, full: bool = False) -> dict[str, Any]:
    if target.isdigit():
        user = fgs.Profile.from_user_id(ctx, user_id=target)
    else:
        user = fgs.Profile.from_username(ctx, username=target)

    result: dict[str, Any] = {
        "profile": {
            "id": _safe(user, "id"),
            "username": _safe(user, "username"),
            "display_name": _safe(user, "display_name"),
            "url": _safe(user, "url"),
            "is_verified": _safe(user, "is_verified"),
            "category": _safe(user, "category"),
            "followers_count": _safe(user, "followers_count"),
            "followees_count": _safe(user, "followees_count"),
            "biography": _safe(user, "biography"),
        },
        "posts": [],
    }

    print(f"\nProfile: {result['profile']['display_name']} (@{result['profile']['username']}, ID: {result['profile']['id']})")
    print(f"Followers: {result['profile']['followers_count']} | Category: {result['profile']['category']}\n")

    if limit > 0:
        print(f"Fetching up to {limit} posts...")
        for idx, post in enumerate(user.get_posts()):
            if idx >= limit:
                break
            serialized = _serialize_post(post, max_comments=max_comments, full=full)
            result["posts"].append(serialized)
            media_kind = (serialized.get("media") or {}).get("type") if isinstance(serialized.get("media"), dict) else None
            preview = (serialized["text"] or (f"[{media_kind} media]" if media_kind else "")).replace("\n", " ")[:120]
            print(
                f"  [{idx + 1}] ({serialized['type']}) id={serialized['id']} | "
                f"reactions={serialized['reaction_count']} comments={serialized['comments_count']} | {preview!r}"
            )

    return result


def run_search(ctx: fgs.FacebookContext, query: str, filter_type: str, limit: int) -> dict[str, Any]:
    engine = fgs.SearchEngine(ctx)
    items = []
    print(f"\nSearching ({filter_type}) for: {query!r} (limit={limit})...")
    for idx, item in enumerate(engine.general.search(query, filter_type=filter_type)):
        if idx >= limit:
            break
        entry = {
            "type": type(item).__name__,
            "id": _safe(item, "id"),
            "display_name": _safe(item, "display_name"),
            "url": _safe(item, "url"),
            "text": _safe(item, "text"),
            "member_count": _safe(item, "member_count"),
            "privacy_info": _safe(item, "privacy_info"),
        }
        items.append(entry)
        label = entry["display_name"] or (entry["text"] or "")[:80]
        print(f"  [{idx + 1}] ({entry['type']}) {entry['id']} | {label}")
    return {"query": query, "filter_type": filter_type, "results": items}


def run_ads(ctx: fgs.FacebookContext, query: str, country: str, status: str, limit: int) -> dict[str, Any]:
    engine = fgs.SearchEngine(ctx)
    items = []
    print(f"\nSearching Ad Library for {query!r} (country={country}, status={status}, limit={limit})...")
    for idx, ad in enumerate(
        engine.ad_library.search(
            query=query,
            filter_page_id="0",
            filter_active_status=status,
            filter_country=country,
        )
    ):
        if idx >= limit:
            break
        snap = _safe(ad, "snapshot")
        entry = {
            "id": _safe(ad, "id"),
            "is_active": _safe(ad, "is_active"),
            "start_date": _safe(ad, "start_date"),
            "start_date_utc": _fmt_ts(_safe(ad, "start_date")),
            "publisher_platforms": _safe(ad, "publisher_platforms"),
            "text": _safe(ad, "text"),
            "headline": _safe(snap, "headline") if snap else None,
            "cta_text": _safe(snap, "cta_text") if snap else None,
            "link_url": _safe(snap, "link_url") if snap else None,
            "advertiser": _serialize_profile_brief(_safe(ad, "advertiser")),
        }
        items.append(entry)
        preview = (entry["text"] or entry["headline"] or "").replace("\n", " ")[:100]
        print(f"  [{idx + 1}] ad={entry['id']} active={entry['is_active']} | {preview!r}")
    return {"query": query, "country": country, "status": status, "ads": items}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--cookies", default=None, help="Path to exported Facebook cookies JSON (enables authenticated mode)")
    common.add_argument("--quiet", action="store_true", help="Suppress scraper progress logs")
    common.add_argument("--debug", action="store_true", help="Save GraphQL debug payloads to graphql_debug/")
    common.add_argument("--out", default=None, help="Optional JSON file path to save results")

    parser = argparse.ArgumentParser(description="Test runner for facebook-gql-scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_group = sub.add_parser("group", parents=[common], help="Scrape a Facebook group by ID or groupname")
    p_group.add_argument("target", help="Numeric group ID or groupname (from /groups/<target>)")
    p_group.add_argument("--limit", type=int, default=5, help="Max posts to fetch (default: 5)")
    p_group.add_argument("--comments", type=int, default=0, help="Max comments per post to fetch (default: 0)")
    p_group.add_argument("--members", type=int, default=0, help="Max members to fetch (default: 0)")
    p_group.add_argument("--full", action="store_true", help="Fetch full metadata for every post (slower)")

    p_profile = sub.add_parser("profile", parents=[common], help="Scrape a Facebook profile/page by ID or username")
    p_profile.add_argument("target", help="Numeric user ID or username")
    p_profile.add_argument("--limit", type=int, default=5, help="Max posts to fetch (default: 5)")
    p_profile.add_argument("--comments", type=int, default=0, help="Max comments per post to fetch (default: 0)")
    p_profile.add_argument("--full", action="store_true", help="Fetch full metadata for every post (slower)")

    p_search = sub.add_parser("search", parents=[common], help="Search Facebook (all, profile, page, post, group)")
    p_search.add_argument("query", help="Search query string")
    p_search.add_argument("--type", dest="filter_type", default="group", choices=["all", "profile", "page", "post", "group"])
    p_search.add_argument("--limit", type=int, default=5, help="Max search results (default: 5)")

    p_ads = sub.add_parser("ads", parents=[common], help="Search the Facebook Ad Library")
    p_ads.add_argument("query", help="Ad Library search query")
    p_ads.add_argument("--country", default="ALL", help="Country ISO code or ALL (default: ALL)")
    p_ads.add_argument("--status", default="ACTIVE", choices=["ALL", "ACTIVE", "INACTIVE"])
    p_ads.add_argument("--limit", type=int, default=5, help="Max ads to fetch (default: 5)")

    args = parser.parse_args()

    try:
        ctx = build_context(args.cookies, quiet=args.quiet, debug=args.debug)

        if args.command == "group":
            data = run_group(ctx, args.target, args.limit, args.comments, args.members, full=args.full)
        elif args.command == "profile":
            data = run_profile(ctx, args.target, args.limit, args.comments, full=args.full)
        elif args.command == "search":
            data = run_search(ctx, args.query, args.filter_type, args.limit)
        elif args.command == "ads":
            data = run_ads(ctx, args.query, args.country, args.status, args.limit)
        else:
            raise ValueError(f"Unknown command: {args.command}")
    except fgs.LoginRequiredError as exc:
        print(f"\n[login required] {exc}")
        print("Hint: Export your Facebook cookies to facebook_cookies.json and re-run with --cookies facebook_cookies.json")
        return 2
    except fgs.SessionExpiredError as exc:
        print(f"\n[session expired] {exc}")
        print("Hint: Re-export fresh Facebook cookies to facebook_cookies.json and retry.")
        return 3
    except fgs.RateLimitExceededError as exc:
        print(f"\n[rate limited] {exc}")
        return 4
    except fgs.FacebookNotFoundError as exc:
        print(f"\n[not found] {exc}")
        return 5

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nSaved JSON output to: {out_path.resolve()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
