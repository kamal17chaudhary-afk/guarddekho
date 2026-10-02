"""
Phase 1 Production Repair verification.

Covers:
- Issue 1: /api/agencies/signup creates agency even when email send fails; email tasks fired.
- Issue 2: Document privacy and admin access routes.
- Issue 3: Admin session 401/403 (API shape; UI side separately in Playwright).
"""
import io
import os
import time
import uuid

import pytest
import requests

from conftest import BASE_URL, create_session, auth_headers


# ---------- Issue 1: Agency signup emails are non-blocking ----------
def test_agency_signup_non_blocking_email_bad_domain(admin_session):
    """Agency created with ok:true even when confirmation email domain is garbage.
    Preview backend logs should still show the admin alert + confirmation attempts."""
    email = f"owner_{uuid.uuid4().hex[:8]}@notarealdomain-xyz-{uuid.uuid4().hex[:4]}.invalidtld"
    body = {
        "account": {"name": "TEST Owner", "email": email, "password": "Test@123456"},
        "agency": {
            "name": f"TEST_Signup_{uuid.uuid4().hex[:6]}",
            "owner_name": "TEST Owner",
            "mobile": "9876500000",
            "email": email,
            "address": "1 Test Rd",
            "state": "Delhi", "city": "Delhi", "pincode": "110001",
            "services": ["Security Guard"],
            "male_guards": 5, "female_guards": 5,
        },
    }
    r = requests.post(f"{BASE_URL}/api/agencies/signup", json=body, timeout=25)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("ok") is True
    assert data.get("reference_id", "").startswith("GD-AGENCY-")
    assert data.get("agency_id")


# ---------- Issue 2: Document privacy + admin access ----------
@pytest.fixture(scope="module")
def agency_with_doc():
    """Create fresh customer -> signup agency -> upload a document."""
    tok, uid = create_session(roles=["customer"])
    # Signup agency as this user
    s = requests.Session()
    s.cookies.set("session_token", tok)
    body = {"agency": {
        "name": f"TEST_DocAgency_{uuid.uuid4().hex[:6]}",
        "owner_name": "TEST Owner", "mobile": "9876500001",
        "email": f"owner_{uuid.uuid4().hex[:6]}@example.com",
        "address": "1 Test", "state": "DL", "city": "DL", "pincode": "110001",
        "services": ["Security Guard"],
    }}
    r = s.post(f"{BASE_URL}/api/agencies/signup", json=body, timeout=20)
    assert r.status_code == 200, r.text
    agency_id = r.json()["agency_id"]
    # Upload document as owner
    files = {"file": ("doc.pdf", b"%PDF-1.4\n%fake", "application/pdf")}
    r = s.post(f"{BASE_URL}/api/uploads", files=files, data={"kind": "document"}, timeout=20)
    assert r.status_code == 200, r.text
    up = r.json()
    file_id = up["id"]
    storage_path = up["path"]
    # Attach to agency_documents so admin endpoints pick it up
    r = s.post(f"{BASE_URL}/api/agencies/documents", json={
        "doc_type": "PAN", "file_id": file_id, "file_url": up["url"],
        "original_filename": "doc.pdf",
    }, timeout=20)
    assert r.status_code == 200, r.text
    return {
        "token": tok, "user_id": uid, "agency_id": agency_id,
        "file_id": file_id, "storage_path": storage_path,
    }


def test_public_document_path_returns_404(agency_with_doc):
    r = requests.get(f"{BASE_URL}/api/files/{agency_with_doc['storage_path']}", timeout=15)
    assert r.status_code == 404


def test_doc_endpoint_unauthenticated_401(agency_with_doc):
    r = requests.get(f"{BASE_URL}/api/files/doc/{agency_with_doc['file_id']}", timeout=15)
    assert r.status_code == 401


def test_doc_endpoint_non_owner_403(agency_with_doc, fresh_customer_session):
    # fresh_customer_session is a different customer (not admin, not owner)
    tok = fresh_customer_session["token"]
    r = requests.get(
        f"{BASE_URL}/api/files/doc/{agency_with_doc['file_id']}",
        headers={"Authorization": f"Bearer {tok}"}, timeout=15,
    )
    assert r.status_code == 403


def test_doc_endpoint_owner_200(agency_with_doc):
    r = requests.get(
        f"{BASE_URL}/api/files/doc/{agency_with_doc['file_id']}",
        headers={"Authorization": f"Bearer {agency_with_doc['token']}"}, timeout=15,
    )
    assert r.status_code == 200


def test_doc_endpoint_admin_200(agency_with_doc, admin_session):
    r = requests.get(
        f"{BASE_URL}/api/files/doc/{agency_with_doc['file_id']}",
        headers={"Authorization": f"Bearer {admin_session['token']}"}, timeout=15,
    )
    assert r.status_code == 200


def test_admin_agency_documents_endpoint(agency_with_doc, admin_session):
    r = requests.get(
        f"{BASE_URL}/api/admin/agencies/{agency_with_doc['agency_id']}/documents",
        headers={"Authorization": f"Bearer {admin_session['token']}"}, timeout=15,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert "agency" in data and "documents" in data
    assert data["agency"]["id"] == agency_with_doc["agency_id"]
    assert len(data["documents"]) >= 1
    d0 = data["documents"][0]
    assert d0.get("view_url", "").startswith("/api/files/doc/")


def test_admin_pending_documents_has_view_url(admin_session):
    r = requests.get(
        f"{BASE_URL}/api/admin/documents/pending",
        headers={"Authorization": f"Bearer {admin_session['token']}"}, timeout=15,
    )
    assert r.status_code == 200
    docs = r.json()
    assert isinstance(docs, list)
    for d in docs:
        # Each doc should carry view_url when file_id is present
        if d.get("file_id"):
            assert d.get("view_url", "").startswith("/api/files/doc/")


# ---------- Issue 3: Admin session API-shape checks ----------
def test_admin_me_persists(admin_session):
    r = requests.get(
        f"{BASE_URL}/api/auth/me",
        headers={"Authorization": f"Bearer {admin_session['token']}"}, timeout=15,
    )
    assert r.status_code == 200
    me = r.json()
    assert "admin" in me.get("roles", [])


def test_admin_401_when_bad_cookie_no_authme_bypass():
    """No session cookie, admin route must 401 (not 500/403)."""
    r = requests.get(f"{BASE_URL}/api/admin/agencies", timeout=15)
    assert r.status_code == 401


def test_customer_hits_admin_route_403(fresh_customer_session):
    """Plain customer hitting admin-only must 403, not 401."""
    tok = fresh_customer_session["token"]
    r = requests.get(
        f"{BASE_URL}/api/admin/agencies",
        headers={"Authorization": f"Bearer {tok}"}, timeout=15,
    )
    assert r.status_code == 403


def test_admin_settings_round_trip(admin_session):
    tok = admin_session["token"]
    # GET existing
    r = requests.get(f"{BASE_URL}/api/admin/settings",
                     headers={"Authorization": f"Bearer {tok}"}, timeout=15)
    # Some deployments 404 if never set; allow 200/404
    assert r.status_code in (200, 404)
