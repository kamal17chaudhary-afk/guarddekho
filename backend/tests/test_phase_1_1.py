"""
Phase 1.1 — Admin Agency Management + Package Master + Marketplace Listing Control.

Covers backend-side TESTS 1-11 and regression (public /pricing is DB-backed).
"""
import os
import uuid
import time

import pytest
import requests

from conftest import BASE_URL, auth_headers, _mongo


# ---------- Helpers ----------
def admin_h(admin_session):
    return auth_headers(admin_session["token"])


@pytest.fixture(scope="module")
def admin_h_fx(admin_session):
    return auth_headers(admin_session["token"])


@pytest.fixture(scope="module")
def listed_agency(admin_session):
    """Return an agency that is currently listed (eligible) for the public marketplace."""
    r = requests.get(f"{BASE_URL}/api/admin/agencies", headers=admin_h(admin_session), timeout=20)
    assert r.status_code == 200, r.text
    rows = r.json()
    listed = [a for a in rows if a.get("is_listed")]
    assert listed, "Need at least one listed agency to run listing/public tests"
    return listed[0]


# ---------- TEST 1: Admin agency enrichment + detail ----------
def test_admin_agencies_enrichment_fields(admin_session):
    r = requests.get(f"{BASE_URL}/api/admin/agencies", headers=admin_h(admin_session), timeout=20)
    assert r.status_code == 200
    rows = r.json()
    assert isinstance(rows, list) and len(rows) > 0
    row = rows[0]
    # Enrichment keys surfaced by admin_agencies
    for key in ("is_listed", "listing_state", "reviews_count", "admin_verification_score"):
        assert key in row, f"admin_agencies row missing {key}: keys={list(row.keys())}"


def test_admin_agency_detail_shape(admin_session, listed_agency):
    aid = listed_agency["id"]
    r = requests.get(f"{BASE_URL}/api/admin/agencies/{aid}/detail",
                     headers=admin_h(admin_session), timeout=20)
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("agency", "documents", "current_subscription", "subscription_history", "activity"):
        assert k in d, f"detail payload missing {k}"
    for k in ("is_listed", "listing_state", "listing_reasons", "reviews_count"):
        assert k in d["agency"]


# ---------- TEST 2: Admin score persists; rating independent ----------
def test_admin_score_persists_and_independent_of_rating(admin_session, listed_agency):
    aid = listed_agency["id"]
    # snapshot current rating + reviews count
    r0 = requests.get(f"{BASE_URL}/api/admin/agencies/{aid}/detail",
                      headers=admin_h(admin_session), timeout=15).json()
    rating_before = r0["agency"].get("rating")
    reviews_before = r0["agency"].get("reviews_count")

    # set score 5
    r = requests.post(f"{BASE_URL}/api/admin/agencies/{aid}/score",
                      headers=admin_h(admin_session), json={"score": 5}, timeout=15)
    assert r.status_code == 200, r.text
    assert r.json().get("admin_verification_score") == 5

    # reload — must still be 5
    r1 = requests.get(f"{BASE_URL}/api/admin/agencies/{aid}/detail",
                      headers=admin_h(admin_session), timeout=15).json()
    assert r1["agency"].get("admin_verification_score") == 5
    # customer-side rating + reviews count unchanged
    assert r1["agency"].get("rating") == rating_before
    assert r1["agency"].get("reviews_count") == reviews_before


# ---------- Package Master fixtures ----------
@pytest.fixture(scope="module")
def pro_package(admin_session):
    r = requests.get(f"{BASE_URL}/api/admin/packages", headers=admin_h(admin_session), timeout=15)
    assert r.status_code == 200
    pkgs = r.json()
    pro = next((p for p in pkgs if p.get("code") == "pro"), None)
    assert pro, "PRO package not seeded"
    return pro


def _put_package(admin_session, pkg_id, body):
    return requests.put(f"{BASE_URL}/api/admin/packages/{pkg_id}",
                        headers=admin_h(admin_session), json=body, timeout=15)


# ---------- TEST 3: Package rename ----------
def test_rename_pro_package_persists(admin_session, pro_package):
    orig_name = pro_package["name"]
    body = {**{k: pro_package.get(k) for k in (
        "name", "code", "price", "currency", "billing_period",
        "description", "features", "benefits", "limits", "listing_rules",
        "highlight", "status", "sort_order")}, "name": "PRO PLUS"}
    r = _put_package(admin_session, pro_package["id"], body)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "PRO PLUS"

    # reload via admin list
    r2 = requests.get(f"{BASE_URL}/api/admin/packages", headers=admin_h(admin_session), timeout=15)
    pro2 = next(p for p in r2.json() if p["id"] == pro_package["id"])
    assert pro2["name"] == "PRO PLUS"
    # code must remain immutable
    assert pro2["code"] == pro_package["code"] == "pro"

    # restore
    body["name"] = orig_name
    r3 = _put_package(admin_session, pro_package["id"], body)
    assert r3.status_code == 200


# ---------- TEST 4: Package price persists ----------
def test_package_price_change_persists(admin_session, pro_package):
    orig_price = pro_package["price"]
    body = {**{k: pro_package.get(k) for k in (
        "name", "code", "price", "currency", "billing_period",
        "description", "features", "benefits", "limits", "listing_rules",
        "highlight", "status", "sort_order")}, "price": 1499}
    r = _put_package(admin_session, pro_package["id"], body)
    assert r.status_code == 200
    assert r.json()["price"] == 1499
    r2 = requests.get(f"{BASE_URL}/api/admin/packages", headers=admin_h(admin_session), timeout=15)
    pro2 = next(p for p in r2.json() if p["id"] == pro_package["id"])
    assert pro2["price"] == 1499
    # restore
    body["price"] = orig_price
    _put_package(admin_session, pro_package["id"], body)


# ---------- TEST 5 + 6 + 7: Create BUSINESS package, assign, historical price snapshot ----------
@pytest.fixture(scope="module")
def business_package(admin_session):
    """Create BUSINESS package; cleanup = archive at module teardown."""
    code = f"business-{uuid.uuid4().hex[:6]}"
    body = {
        "name": "BUSINESS", "code": code, "price": 2499, "currency": "INR",
        "billing_period": "monthly", "description": "test", "features": [],
        "benefits": [], "limits": {}, "listing_rules": {}, "highlight": False,
        "status": "ACTIVE", "sort_order": 50,
    }
    r = requests.post(f"{BASE_URL}/api/admin/packages",
                      headers=admin_h(admin_session), json=body, timeout=15)
    assert r.status_code == 200, r.text
    pkg = r.json()
    yield pkg
    # Teardown — ARCHIVE
    requests.post(f"{BASE_URL}/api/admin/packages/{pkg['id']}/status",
                  headers=admin_h(admin_session), json={"status": "ARCHIVED"}, timeout=15)


def test_new_business_package_appears_in_public_list(admin_session, business_package):
    r = requests.get(f"{BASE_URL}/api/packages", timeout=15)
    assert r.status_code == 200
    codes = [p["code"] for p in r.json()]
    assert business_package["code"] in codes


def test_assign_business_to_agency_snapshot_and_history(admin_session, listed_agency, business_package):
    aid = listed_agency["id"]
    r = requests.post(f"{BASE_URL}/api/admin/agencies/{aid}/assign-package",
                      headers=admin_h(admin_session),
                      json={"package_id": business_package["id"]}, timeout=15)
    assert r.status_code == 200, r.text
    sub = r.json()["subscription"]
    assert sub["package_code"] == business_package["code"]
    assert sub["price"] == 2499
    assert sub["reference"].startswith("SUB-")

    # Detail: current + history
    r2 = requests.get(f"{BASE_URL}/api/admin/agencies/{aid}/detail",
                      headers=admin_h(admin_session), timeout=15).json()
    assert r2["current_subscription"]["package_name"] == "BUSINESS"
    assert r2["current_subscription"]["price"] == 2499
    hist = r2["subscription_history"]
    assert any(h["id"] == sub["id"] for h in hist)


def test_historical_price_snapshot_preserved_on_master_change(admin_session, listed_agency, business_package):
    """Change master price for BUSINESS; the already-recorded subscription snapshot must stay 2499."""
    # Grab the current ACTIVE subscription (should be the BUSINESS one from prev test)
    aid = listed_agency["id"]
    detail0 = requests.get(f"{BASE_URL}/api/admin/agencies/{aid}/detail",
                           headers=admin_h(admin_session), timeout=15).json()
    active = detail0["current_subscription"]
    if not active or active.get("package_code") != business_package["code"]:
        pytest.skip("Prev assign test did not run / superseded")
    original_price = active["price"]
    assert original_price == 2499

    # Mutate master to a different price
    body = {**{k: business_package.get(k) for k in (
        "name", "code", "price", "currency", "billing_period",
        "description", "features", "benefits", "limits", "listing_rules",
        "highlight", "status", "sort_order")}, "price": 3999}
    r = _put_package(admin_session, business_package["id"], body)
    assert r.status_code == 200
    assert r.json()["price"] == 3999

    # Snapshot in history must still read 2499
    detail1 = requests.get(f"{BASE_URL}/api/admin/agencies/{aid}/detail",
                           headers=admin_h(admin_session), timeout=15).json()
    hist_entry = next(h for h in detail1["subscription_history"] if h["id"] == active["id"])
    assert hist_entry["price"] == original_price, \
        f"Historical snapshot was rewritten: {hist_entry['price']} != {original_price}"


# ---------- TEST 8 + 9: Marketplace listing control ----------
def test_listing_toggle_hides_and_restores_in_public_marketplace(admin_session, listed_agency):
    aid = listed_agency["id"]
    # Ensure starting state is listed
    r0 = requests.get(f"{BASE_URL}/api/agencies", timeout=20).json()
    was_present = any(a["id"] == aid for a in r0)
    assert was_present, "listed_agency fixture claimed listed but public /agencies disagrees"

    # OFF
    r = requests.post(f"{BASE_URL}/api/admin/agencies/{aid}/listing",
                      headers=admin_h(admin_session),
                      json={"listing_enabled": False}, timeout=15)
    assert r.status_code == 200
    assert r.json()["is_listed"] is False
    assert "Listing turned off by admin" in r.json()["listing_reasons"]

    public = requests.get(f"{BASE_URL}/api/agencies", timeout=20).json()
    assert not any(a["id"] == aid for a in public), "Agency still visible after listing OFF"

    # ON
    r = requests.post(f"{BASE_URL}/api/admin/agencies/{aid}/listing",
                      headers=admin_h(admin_session),
                      json={"listing_enabled": True}, timeout=15)
    assert r.status_code == 200
    public = requests.get(f"{BASE_URL}/api/agencies", timeout=20).json()
    assert any(a["id"] == aid for a in public), "Agency did not return after listing ON"


# ---------- TEST 10: Public profile by slug ----------
def test_public_profile_resolves_by_id_and_slug(listed_agency):
    aid = listed_agency["id"]
    slug = listed_agency.get("slug")
    r1 = requests.get(f"{BASE_URL}/api/agencies/{aid}", timeout=15)
    assert r1.status_code == 200
    assert r1.json()["id"] == aid
    assert r1.json()["is_listed"] is True
    if slug:
        r2 = requests.get(f"{BASE_URL}/api/agencies/{slug}", timeout=15)
        assert r2.status_code == 200
        assert r2.json()["id"] == aid


# ---------- TEST 11: is_listed flag used by frontend for noindex ----------
def test_ineligible_agency_detail_marks_is_listed_false(admin_session, listed_agency):
    aid = listed_agency["id"]
    # Hide
    requests.post(f"{BASE_URL}/api/admin/agencies/{aid}/listing",
                  headers=admin_h(admin_session),
                  json={"listing_enabled": False}, timeout=15)
    try:
        r = requests.get(f"{BASE_URL}/api/agencies/{aid}", timeout=15)
        assert r.status_code == 200
        assert r.json()["is_listed"] is False
    finally:
        requests.post(f"{BASE_URL}/api/admin/agencies/{aid}/listing",
                      headers=admin_h(admin_session),
                      json={"listing_enabled": True}, timeout=15)


# ---------- REGRESSION ----------
def test_pricing_endpoint_is_dynamic():
    r = requests.get(f"{BASE_URL}/api/pricing", timeout=15)
    assert r.status_code == 200
    d = r.json()
    assert "plans" in d and isinstance(d["plans"], list) and len(d["plans"]) >= 1
    # At least one plan should carry 'highlight' boolean (used by UI 'Most Popular')
    assert any("highlight" in p for p in d["plans"])


def test_public_packages_endpoint_lists_only_active():
    r = requests.get(f"{BASE_URL}/api/packages", timeout=15)
    assert r.status_code == 200
    for p in r.json():
        # Public endpoint should not surface non-ACTIVE
        assert p.get("status", "ACTIVE") == "ACTIVE"
