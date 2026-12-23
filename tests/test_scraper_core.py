"""Unit & API integration tests for scraper_core and app (FastAPI REST + SSE)."""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import facebook_gql_scraper as fgs
from fastapi.testclient import TestClient
import pytest

import accounts_store
import app as web_app
import scraper_core


@pytest.mark.parametrize(
    ("raw", "override", "expected_mode", "expected_target", "expected_kind"),
    [
        ("https://www.facebook.com/groups/2781022932139267", None, "group", "2781022932139267", "group_id"),
        ("https://web.facebook.com/groups/workingmemes/", None, "group", "workingmemes", "groupname"),
        ("facebook.com/groups/workingmemes/posts/4874125622828977/", None, "post", "4874125622828977", "post_id"),
        ("https://web.facebook.com/groups/2781022932139267/permalink/4874125622828977/", None, "post", "4874125622828977", "post_id"),
        ("https://www.facebook.com/groups/2781022932139267/?multi_permalinks=4874125622828977", None, "post", "4874125622828977", "post_id"),
        ("https://www.facebook.com/Ishowspeed", None, "profile", "Ishowspeed", "username"),
        ("https://www.facebook.com/profile.php?id=100084254631043", None, "profile", "100084254631043", "user_id"),
        ("https://www.facebook.com/people/John-Doe/100084254631043/", None, "profile", "100084254631043", "user_id"),
        ("https://www.facebook.com/Ishowspeed/posts/pfbid0qHZRZohg13A1DmZpkFvHr3yuv7y1", None, "post", "pfbid0qHZRZohg13A1DmZpkFvHr3yuv7y1", "pfbid"),
        ("https://www.facebook.com/reel/1104956379211700/", None, "post", "1104956379211700", "media_post_id"),
        ("https://www.facebook.com/photo/?fbid=1189062967049919&set=gm.4874125622828977", None, "post", "1189062967049919", "media_post_id"),
        ("https://www.facebook.com/watch/?v=1104956379211700", None, "post", "1104956379211700", "media_post_id"),
        ("https://www.facebook.com/ads/library/?id=1712965127104183", None, "ads", "1712965127104183", "ad_id"),
        ("https://www.facebook.com/ads/library/?active_status=active&country=EG&q=iphone", None, "ads", "iphone", "query"),
        ("https://www.facebook.com/search/groups/?q=real+estate+cairo", None, "search", "real estate cairo", "query"),
        ("https://www.facebook.com/share/g/1AbCdEfGhI/", None, "group", "https://www.facebook.com/share/g/1AbCdEfGhI/", "share_url"),
        ("https://www.facebook.com/marketplace/item/123456789012345/", None, "marketplace", "123456789012345", "listing_id"),
        ("https://www.facebook.com/marketplace/cairo/search/?query=macbook&minPrice=5000&maxPrice=40000", None, "marketplace", "macbook", "query"),
        ("iphone 15", "marketplace", "marketplace", "iphone 15", "query"),
        ("2781022932139267", "group", "group", "2781022932139267", "group_id"),
        ("cairo startups", None, "search", "cairo startups", "query"),
    ],
)
def test_parse_target_variants(raw, override, expected_mode, expected_target, expected_kind):
    parsed = scraper_core.parse_target(raw, mode_override=override)
    assert parsed.mode == expected_mode
    assert parsed.target == expected_target
    assert parsed.id_kind == expected_kind


def test_parse_target_extracts_extra_params():
    ad_parsed = scraper_core.parse_target(
        "https://www.facebook.com/ads/library/?active_status=active&country=eg&q=laptop"
    )
    assert ad_parsed.extra["country"] == "EG"
    assert ad_parsed.extra["status"] == "ACTIVE"

    search_parsed = scraper_core.parse_target("https://www.facebook.com/search/posts/?q=python")
    assert search_parsed.extra["filter_type"] == "post"

    market_parsed = scraper_core.parse_target(
        "https://www.facebook.com/marketplace/cairo/search/?query=bike&minPrice=100&maxPrice=500&daysSinceListed=7"
    )
    assert market_parsed.extra == {"price_min": 100, "price_max": 500, "last_n_days": 7}


def test_take_exact_preserves_cursor_items():
    pages = [
        (["a", "b", "c"], {"has_next_page": True, "end_cursor": "c1"}),
        (["d", "e"], {"has_next_page": False, "end_cursor": None}),
    ]
    calls = {"idx": 0}

    def req_fn(_cursor):
        i = calls["idx"]
        calls["idx"] += 1
        return pages[i]

    it1 = fgs.PaginatedIterator(
        request_fn=req_fn,
        parser=lambda x: x,
        page_wrapper=lambda x: x,
        item_wrapper=lambda x: x,
        iterator_type="test_iter",
        query_variables={"k": "v"},
    )
    cancel = threading.Event()
    batch1 = list(scraper_core._take_exact(it1, 2, cancel))
    assert batch1 == ["a", "b"]
    frozen_dict = scraper_core._freeze_if_more(it1)
    assert frozen_dict is not None
    assert frozen_dict["remaining_raw"] == ["c"]

    it2 = fgs.PaginatedIterator(
        request_fn=req_fn,
        parser=lambda x: x,
        page_wrapper=lambda x: x,
        item_wrapper=lambda x: x,
        iterator_type="test_iter",
        query_variables={"k": "v"},
    )
    assert scraper_core._thaw_if_matching(it2, frozen_dict) is True
    batch2 = list(scraper_core._take_exact(it2, 5, cancel))
    assert batch2 == ["c", "d", "e"]
    assert scraper_core._freeze_if_more(it2) is None


def test_job_manager_stream_stop_and_csv_export(monkeypatch):
    def fake_run_scrape(config: dict[str, Any], *, cancel_event: threading.Event, emit, **kwargs):
        emit({"type": "metadata", "metadata": {"kind": "group", "id": "123", "display_name": "Test Group"}})
        for i in range(10):
            if cancel_event.is_set():
                raise scraper_core.ScrapeCancelled("Stopped in test.")
            emit(
                {
                    "type": "item",
                    "index": i + 1,
                    "item": {
                        "kind": "post",
                        "model": "Post",
                        "id": str(i + 1),
                        "text": f"مرحبا Post {i + 1}",
                        "reaction_count": i * 3,
                        "owner": {"id": "99", "display_name": "Tester"},
                    },
                }
            )
            time.sleep(0.05)
        return {"next_cursor_state": None}

    monkeypatch.setattr(web_app, "run_scrape", fake_run_scrape)
    monkeypatch.delenv("API_KEY", raising=False)
    client = TestClient(web_app.app)

    res = client.post("/api/v1/jobs", json={"input": "https://www.facebook.com/groups/123", "limit": 10})
    assert res.status_code == 200
    job_id = res.json()["job_id"]

    time.sleep(0.12)
    stop_res = client.post(f"/api/v1/jobs/{job_id}/stop")
    assert stop_res.status_code == 200
    assert stop_res.json()["stopping"] is True

    with client.stream("GET", f"/api/v1/jobs/{job_id}/stream") as stream:
        raw_stream = "".join(stream.iter_text())

    assert "event: metadata" in raw_stream
    assert "event: item" in raw_stream
    assert "event: stopped" in raw_stream

    poll = client.get(f"/api/v1/jobs/{job_id}")
    assert poll.status_code == 200
    assert poll.json()["status"] == "stopped"

    export_json = client.get(f"/api/v1/jobs/{job_id}/export?format=json")
    assert export_json.status_code == 200
    data = export_json.json()
    assert 1 <= data["items_count"] < 10

    export_csv = client.get(f"/api/v1/jobs/{job_id}/export?format=csv")
    assert export_csv.status_code == 200
    assert export_csv.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel Arabic
    csv_text = export_csv.content.decode("utf-8-sig")
    assert "مرحبا Post 1" in csv_text
    assert "Tester" in csv_text


def test_sync_scrape_api_and_error_mapping(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    client = TestClient(web_app.app)

    def fake_ok(config, *, cancel_event, emit, **kwargs):
        return {
            "parsed": {"mode": "group", "target": "123"},
            "metadata": {"kind": "group", "id": "123", "display_name": "Mock Group"},
            "items": [{"kind": "post", "id": "p1", "text": "Hello API"}],
            "next_cursor_state": {"iterator_type": "group_timeline", "cursor": "abc"},
        }

    monkeypatch.setattr(web_app, "run_scrape", fake_ok)
    res = client.post("/api/v1/scrape", json={"input": "https://www.facebook.com/groups/123", "limit": 1})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["items_count"] == 1
    assert body["has_more"] is True
    assert body["next_cursor_state"]["cursor"] == "abc"

    def fake_expired(*args, **kwargs):
        raise fgs.SessionExpiredError("Cookies expired")

    monkeypatch.setattr(web_app, "run_scrape", fake_expired)
    err_res = client.post("/api/v1/scrape", json={"input": "https://www.facebook.com/groups/123"})
    assert err_res.status_code == 401
    assert err_res.json()["code"] == "SessionExpiredError"

    def fake_rate(*args, **kwargs):
        raise fgs.RateLimitExceededError("Too fast")

    monkeypatch.setattr(web_app, "run_scrape", fake_rate)
    rate_res = client.post("/api/v1/scrape", json={"input": "https://www.facebook.com/groups/123"})
    assert rate_res.status_code == 429


def test_api_key_enforcement_and_cookie_management(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("API_KEY", "super-secret-key")
    client = TestClient(web_app.app)

    # /health stays public
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["api_key_required"] is True

    # /api/v1/status requires API key
    assert client.get("/api/v1/status").status_code == 401
    assert client.get("/api/v1/status", headers={"X-API-Key": "wrong"}).status_code == 401
    ok = client.get("/api/v1/status", headers={"Authorization": "Bearer super-secret-key"})
    assert ok.status_code == 200
    assert ok.json()["cookies_present"] is False

    # Seed stale fb_dtsg in state
    state_file = tmp_path / "facebook_state.json"
    state_file.write_text(json.dumps({"version": "0.13.0", "operations": {}, "fb_dtsg": "OLD_TOKEN"}), encoding="utf-8")

    # Upload cookies via API
    up = client.post(
        "/api/v1/cookies",
        headers={"X-API-Key": "super-secret-key"},
        json=[
            {"name": "c_user", "value": "123456"},
            {"name": "xs", "value": "secret_xs_token"},
        ],
    )
    assert up.status_code == 200
    assert up.json()["has_session_cookies"] is True
    assert up.json()["cookie_count"] == 2

    # Ensure fb_dtsg was cleared and status never leaks cookie values
    updated_state = json.loads(state_file.read_text(encoding="utf-8"))
    assert updated_state["fb_dtsg"] is None

    st = client.get("/api/v1/status", headers={"X-API-Key": "super-secret-key"})
    assert st.status_code == 200
    assert st.json()["has_session_cookies"] is True
    assert "secret_xs_token" not in st.text

    # Delete cookies
    dl = client.delete("/api/v1/cookies", headers={"X-API-Key": "super-secret-key"})
    assert dl.status_code == 200
    assert dl.json()["deleted"] is True
    assert not (tmp_path / "facebook_cookies.json").exists()


def test_parse_and_validate_all_three_cookie_formats():
    # 1. Cookie-Editor JSON array + domain filter + expiry check
    arr = [
        {"name": "c_user", "value": "100000000000001", "domain": ".facebook.com", "expirationDate": time.time() + 3600},
        {"name": "xs", "value": "27%3Aabc%3A2", "domain": ".facebook.com", "expirationDate": time.time() + 3600},
        {"name": "datr", "value": "d1", "domain": ".facebook.com"},
        {"name": "sb", "value": "s1", "domain": ".facebook.com"},
        {"name": "other", "value": "x", "domain": ".google.com"},
    ]
    res1 = scraper_core.parse_and_validate_cookies(arr)
    assert res1["valid_format"] is True
    assert res1["format_detected"] == "json_array"
    assert res1["user_id"] == "100000000000001"
    assert "other" not in res1["cookie_dict"]
    assert any("non-Facebook" in w for w in res1["warnings"])

    # 2. JSON object
    res2 = scraper_core.parse_and_validate_cookies('{"c_user": "100012345678", "xs": "12:token:1"}')
    assert res2["valid_format"] is True
    assert res2["format_detected"] == "json_object"
    assert any("datr" in w for w in res2["warnings"])

    # 3. Raw Cookie header string
    res3 = scraper_core.parse_and_validate_cookies("Cookie: c_user=100012345678; xs=12%3Atoken; datr=abc; sb=xyz")
    assert res3["valid_format"] is True
    assert res3["format_detected"] == "cookie_header"
    assert res3["warnings"] == []

    # 4. Reject non-numeric c_user & expired xs
    bad = scraper_core.parse_and_validate_cookies(
        [
            {"name": "c_user", "value": "not-a-number"},
            {"name": "xs", "value": "12:tok", "expirationDate": 1000},
        ]
    )
    assert bad["valid_format"] is False
    assert len(bad["errors"]) == 2


def test_verify_cookies_live_states(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    client = TestClient(web_app.app)

    class DummyResp:
        def __init__(self, url, text="", set_cookie="", status_code=200):
            self.url = url
            self.text = text
            self.status_code = status_code
            self.headers = {"set-cookie": set_cookie}

    seen_headers = {}

    def fake_get_ok(self, *a, **kw):
        seen_headers.update(self.headers)
        return DummyResp("https://www.facebook.com/", '"DTSGInitialData",[],{"token":"AQH_valid"}')

    # Valid session with DTSGInitialData + proper navigation headers
    monkeypatch.setattr(scraper_core.requests.Session, "get", fake_get_ok)
    r_ok = client.post("/api/v1/cookies/verify", json={"cookies": "c_user=100000000000001; xs=27%3Atok; datr=d; sb=s"})
    assert r_ok.status_code == 200
    assert r_ok.json()["valid"] is True
    assert r_ok.json()["status"] == "valid"
    assert "AQH_valid" not in r_ok.text  # never leak fb_dtsg
    assert seen_headers.get("sec-fetch-mode") == "navigate"
    assert seen_headers.get("sec-fetch-dest") == "document"

    # Checkpoint redirect
    monkeypatch.setattr(
        scraper_core.requests.Session,
        "get",
        lambda self, *a, **kw: DummyResp("https://www.facebook.com/checkpoint/?next=..."),
    )
    r_cp = client.post("/api/v1/cookies/verify", json={"cookies": "c_user=100000000000001; xs=27%3Atok"})
    assert r_cp.status_code == 200
    assert r_cp.json()["valid"] is False
    assert r_cp.json()["status"] == "checkpoint"

    # Expired session
    monkeypatch.setattr(
        scraper_core.requests.Session,
        "get",
        lambda self, *a, **kw: DummyResp("https://www.facebook.com/login/", set_cookie="c_user=deleted;"),
    )
    r_exp = client.post("/api/v1/cookies/verify", json={"cookies": "c_user=100000000000001; xs=27%3Atok"})
    assert r_exp.status_code == 200
    assert r_exp.json()["valid"] is False
    assert r_exp.json()["status"] == "expired"


def test_per_request_cookies_isolation_and_openapi_security(monkeypatch, tmp_path):
    state_file = tmp_path / "facebook_state.json"
    state_file.write_text(
        json.dumps({"version": fgs.__version__, "operations": {"OpA": {"docId": "1"}}, "fb_dtsg": "SERVER_OWNER_DTSG"}),
        encoding="utf-8",
    )

    ctx = scraper_core.build_context(
        use_cookies=True,
        cookies_file=tmp_path / "does_not_exist.json",
        state_file=state_file,
        inline_cookies="c_user=999888777; xs=12%3Auser_b_secret",
    )
    assert ctx.login is True
    assert ctx.csrf_token is None  # did NOT load SERVER_OWNER_DTSG
    assert ctx.session.cookies.get("c_user") == "999888777"

    # Saving newly discovered op must NOT overwrite SERVER_OWNER_DTSG with user B's csrf_token
    ctx.csrf_token = "USER_B_EPHEMERAL_DTSG"
    ctx.operations["OpB"] = {"docId": "2"}
    ctx._save_state()
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["fb_dtsg"] == "SERVER_OWNER_DTSG"
    assert "OpB" in saved["operations"]

    # Confirm Swagger OpenAPI uses clean securitySchemes (Authorize button) instead of per-endpoint headers
    client = TestClient(web_app.app)
    schema = client.get("/openapi.json").json()
    schemes = schema.get("components", {}).get("securitySchemes", {})
    assert "X-API-Key" in schemes
    assert "BearerAuth" in schemes
    scrape_params = schema["paths"]["/api/v1/scrape"]["post"].get("parameters", [])
    assert scrape_params == []


def test_user_agent_matching_cookie_persistence_and_jitter(tmp_path):
    cookies_file = tmp_path / "facebook_cookies.json"
    state_file = tmp_path / "facebook_state.json"
    chrome_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.6998.89 Safari/537.36"

    saved_info = scraper_core.save_cookies_payload(
        "c_user=100000000000001; xs=27%3Atoken; fr=old_fr; datr=d1; sb=s1",
        cookies_file=cookies_file,
        state_file=state_file,
        user_agent=chrome_ua,
    )
    assert saved_info["user_agent_matched"] is True
    assert scraper_core.get_stored_user_agent(state_file) == chrome_ua

    ctx = scraper_core.build_context(
        use_cookies=True,
        cookies_file=cookies_file,
        state_file=state_file,
        delay_sec=2.0,
        jitter=True,
    )
    assert ctx.session.headers["user-agent"] == chrome_ua
    assert 'v="134"' in ctx.session.headers["sec-ch-ua"]

    # Randomized jitter stays within [0.7x, 1.35x]
    samples = [ctx._compute_sleep_duration() for _ in range(25)]
    assert all(1.4 <= s <= 2.7 for s in samples)
    assert len(set(samples)) > 1

    # Simulated Set-Cookie update from Facebook updates fr on disk (and ignores deleted cookies)
    resp = scraper_core.requests.Response()
    resp.cookies.set("fr", "refreshed_fr_value", domain=".facebook.com")
    resp.cookies.set("xs", "deleted", domain=".facebook.com")
    ctx._persist_refreshed_cookies(resp)

    disk_cookies = {c["name"]: c["value"] for c in json.loads(cookies_file.read_text(encoding="utf-8"))}
    assert disk_cookies["fr"] == "refreshed_fr_value"
    assert disk_cookies["xs"] == "27%3Atoken"  # never overwritten with "deleted"

    # Firefox UA strips Chromium-only sec-ch-ua headers
    ff_sess = scraper_core.requests.Session()
    ff_sess.headers["sec-ch-ua"] = '"Chromium";v="152"'
    scraper_core._sync_browser_headers(ff_sess, "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:136.0) Gecko/20100101 Firefox/136.0")
    assert "sec-ch-ua" not in ff_sess.headers


def test_accounts_migration_crud_verify_and_secret_safety(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("API_KEY", raising=False)
    client = TestClient(web_app.app)

    # Seed legacy facebook_cookies.json + browser UA in state
    legacy_cookies = tmp_path / "facebook_cookies.json"
    state_file = tmp_path / "facebook_state.json"
    chrome_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/134.0.0.0 Safari/537.36"
    scraper_core.save_cookies_payload(
        "c_user=1111111111; xs=11%3Alegacy_secret_xs; datr=d1; sb=s1",
        cookies_file=legacy_cookies,
        state_file=state_file,
        user_agent=chrome_ua,
    )

    # First GET /api/v1/accounts auto-migrates legacy file into accounts.json
    r_list = client.get("/api/v1/accounts")
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["count"] == 1
    assert body["active_account_id"] == "acc_1111111111"
    assert body["accounts"][0]["user_agent_matched"] is True
    assert "legacy_secret_xs" not in r_list.text
    assert (tmp_path / "accounts.json").exists()

    # Add a second named account with a credentialed proxy
    r_add = client.post(
        "/api/v1/accounts",
        json={
            "label": "Backup Account",
            "proxy": "http://alice:super_secret_pw@proxy.example:8080",
            "cookies": "c_user=2222222222; xs=22%3Abackup_secret_xs; datr=d2; sb=s2",
            "set_active": True,
        },
    )
    assert r_add.status_code == 200
    added = r_add.json()
    assert added["created"] is True
    assert added["account"]["id"] == "acc_2222222222"
    assert added["account"]["label"] == "Backup Account"
    assert added["account"]["proxy_masked"] == "http://***@proxy.example:8080"
    assert "backup_secret_xs" not in r_add.text
    assert "super_secret_pw" not in r_add.text

    # Status exposes safe metadata only
    st = client.get("/api/v1/status")
    assert st.status_code == 200
    assert st.json()["accounts_count"] == 2
    assert st.json()["active_account_id"] == "acc_2222222222"
    assert "backup_secret_xs" not in st.text
    assert "super_secret_pw" not in st.text

    # Switch to Auto-Rotate
    r_auto = client.post("/api/v1/accounts/active", json={"account_id": "auto"})
    assert r_auto.status_code == 200
    assert r_auto.json()["auto_rotate"] is True

    # Verify a stored account live (mocked)
    class DummyResp:
        url = "https://www.facebook.com/"
        status_code = 200
        text = '"DTSGInitialData",[],{"token":"AQH_live"}'
        headers = {"set-cookie": ""}

    monkeypatch.setattr(scraper_core.requests.Session, "get", lambda self, *a, **kw: DummyResp())
    r_ver = client.post("/api/v1/accounts/acc_2222222222/verify")
    assert r_ver.status_code == 200
    assert r_ver.json()["valid"] is True
    assert r_ver.json()["account"]["status"] == "valid"
    assert "AQH_live" not in r_ver.text

    # Nonexistent account returns 404 on active switch and sync scrape
    assert client.post("/api/v1/accounts/active", json={"account_id": "acc_missing"}).status_code == 404
    bad_scrape = client.post(
        "/api/v1/scrape",
        json={"input": "https://www.facebook.com/groups/123", "account_id": "acc_missing"},
    )
    assert bad_scrape.status_code == 404

    # Delete both accounts -> cleans up legacy facebook_cookies.json so it is never re-migrated
    assert client.delete("/api/v1/accounts/acc_2222222222").json()["remaining"] == 1
    assert client.delete("/api/v1/accounts/acc_1111111111").json()["remaining"] == 0
    assert not legacy_cookies.exists()
    assert client.get("/api/v1/accounts").json()["count"] == 0


def test_multi_account_auto_rotate_failover_and_per_account_cookie_refresh(monkeypatch, tmp_path):
    accounts_file = tmp_path / "accounts.json"
    cookies_file = tmp_path / "facebook_cookies.json"
    state_file = tmp_path / "facebook_state.json"

    accounts_store.add_or_update_account(
        "c_user=1111111111; xs=11%3Atok1; fr=fr_a; datr=d1; sb=s1",
        label="Acct A",
        set_active=True,
        accounts_file=accounts_file,
        legacy_cookies_file=cookies_file,
        state_file=state_file,
    )
    accounts_store.add_or_update_account(
        "c_user=2222222222; xs=22%3Atok2; fr=fr_b; datr=d2; sb=s2",
        label="Acct B",
        set_active=False,
        accounts_file=accounts_file,
        legacy_cookies_file=cookies_file,
        state_file=state_file,
    )
    accounts_store.set_active_account(
        "auto",
        accounts_file=accounts_file,
        legacy_cookies_file=cookies_file,
        state_file=state_file,
    )

    attempted = []

    def fake_attempt(config, *, account, accounts_file, store_mod, **kwargs):
        attempted.append(account["id"])
        if account["id"] == "acc_1111111111":
            raise fgs.SessionExpiredError("Account A expired")
        return {
            "parsed": {"mode": "group", "target": "123"},
            "metadata": {"kind": "group", "id": "123"},
            "items": [{"kind": "post", "id": "p1"}],
            "next_cursor_state": None,
        }

    monkeypatch.setattr(scraper_core, "_execute_scrape_attempt", fake_attempt)
    logs = []
    res = scraper_core.run_scrape(
        {"input": "https://www.facebook.com/groups/123", "limit": 1, "use_cookies": True},
        cancel_event=threading.Event(),
        emit=logs.append,
        cookies_file=cookies_file,
        state_file=state_file,
        accounts_file=accounts_file,
    )
    assert attempted == ["acc_1111111111", "acc_2222222222"]
    assert res["account_used"]["id"] == "acc_2222222222"
    assert any("failing over" in str(ev.get("message", "")).lower() for ev in logs)

    # Verify statuses were persisted and auto-rotate skips the expired account next time
    listed = {a["id"]: a for a in accounts_store.list_accounts(accounts_file=accounts_file)["accounts"]}
    assert listed["acc_1111111111"]["status"] == "expired"
    assert listed["acc_2222222222"]["status"] == "valid"
    assert listed["acc_2222222222"]["last_used_at"] is not None

    next_candidates = accounts_store.resolve_account_candidates("auto", accounts_file=accounts_file)
    assert [c["id"] for c in next_candidates] == ["acc_2222222222"]

    # Verify per-account Set-Cookie persistence updates ONLY the active account in accounts.json
    ctx = scraper_core.build_context(
        use_cookies=True,
        cookies_file=cookies_file,
        state_file=state_file,
        inline_cookies=next_candidates[0]["cookies"],
        on_cookies_refreshed=lambda upd: accounts_store.mark_account_runtime(
            "acc_2222222222",
            cookie_updates=upd,
            accounts_file=accounts_file,
        ),
    )
    resp = scraper_core.requests.Response()
    resp.cookies.set("fr", "fr_b_refreshed", domain=".facebook.com")
    ctx._persist_refreshed_cookies(resp)

    raw_store = json.loads(accounts_file.read_text(encoding="utf-8"))
    by_id = {a["id"]: {c["name"]: c["value"] for c in a["cookies"]} for a in raw_store["accounts"]}
    assert by_id["acc_2222222222"]["fr"] == "fr_b_refreshed"
    assert by_id["acc_1111111111"]["fr"] == "fr_a"  # untouched



