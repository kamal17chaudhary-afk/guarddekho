"""Tests for new features: Lead Contact Reveal, Report Profile, Enquiry Alerts."""
import os
import uuid
import requests
import pytest
from pymongo import MongoClient

from conftest import BASE_URL, create_session, auth_headers, _mongo


# ---------- Fixtures ----------
@pytest.fixture(scope="module")
def agency_session():
    """Session for an existing verified agency owner."""
    db = _mongo()
    ag = db.agencies.find_one({"verified": True})
    assert ag, "Need a verified agency in seed"
    tok, uid = create_session(existing_user_id=ag["owner_user_id"])
    return {"token": tok, "user_id": uid, "agency_id": ag["id"], "agency_name": ag["name"]}


@pytest.fixture(scope="module")
def second_agency_session():
    """Different agency to test non-quoted view."""
    db = _mongo()
    ags = list(db.agencies.find({"verified": True}).limit(2))
    assert len(ags) >= 2
    ag = ags[1]
    tok, uid = create_session(existing_user_id=ag["owner_user_id"])
    return {"token": tok, "user_id": uid, "agency_id": ag["id"]}


@pytest.fixture(scope="module")
def customer_session():
    tok, uid = create_session(roles=["customer"], email=f"TEST_cust_{uuid.uuid4().hex[:6]}@guardx.in")
    return {"token": tok, "user_id": uid}


@pytest.fixture()
def fresh_requirement(customer_session):
    """Create a fresh OPEN requirement owned by customer."""
    payload = {
        "customer_name": "TEST Customer",
        "company_name": "TEST Co",
        "mobile": "9374938988",
        "email": "TEST_customer@example.com",
        "location": "Mumbai",
        "pincode": "400001",
        "property_type": "Commercial",
        "security_requirement": "Manned Guarding",
        "num_guards": 2,
    }
    r = requests.post(f"{BASE_URL}/api/requirements", json=payload,
                      headers=auth_headers(customer_session["token"]))
    assert r.status_code == 200, r.text
    req = r.json()
    yield req
    # cleanup
    db = _mongo()
    db.requirements.delete_one({"id": req["id"]})
    db.quotes.delete_many({"requirement_id": req["id"]})


# ---------- Lead Contact Reveal ----------
class TestLeadContactReveal:
    def test_leads_masked_before_quote(self, agency_session, fresh_requirement):
        r = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(agency_session["token"]))
        assert r.status_code == 200
        leads = r.json()
        mine = next((x for x in leads if x["id"] == fresh_requirement["id"]), None)
        assert mine, "Fresh requirement should appear in leads"
        assert mine["contact_unlocked"] is False
        assert mine["already_quoted"] is False
        assert "•" in mine["mobile"]
        assert mine["mobile"].startswith("93") and mine["mobile"].endswith("88")
        assert "•" in mine["email"]
        assert mine["email"].endswith("@example.com")

    def test_requirement_detail_masked_for_non_quoted_agency(self, second_agency_session, fresh_requirement):
        r = requests.get(f"{BASE_URL}/api/requirements/{fresh_requirement['id']}",
                         headers=auth_headers(second_agency_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert d["contact_unlocked"] is False
        assert "•" in d["mobile"]
        assert "•" in d["email"]

    def test_owner_sees_full_contact(self, customer_session, fresh_requirement):
        r = requests.get(f"{BASE_URL}/api/requirements/{fresh_requirement['id']}",
                         headers=auth_headers(customer_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert d["contact_unlocked"] is True
        assert d["mobile"] == "9374938988"
        assert d["email"] == "TEST_customer@example.com"

    def test_admin_sees_full_contact(self, fresh_requirement):
        db = _mongo()
        admin = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        tok, _ = create_session(existing_user_id=admin["user_id"])
        r = requests.get(f"{BASE_URL}/api/requirements/{fresh_requirement['id']}",
                         headers=auth_headers(tok))
        assert r.status_code == 200
        d = r.json()
        assert d["contact_unlocked"] is True
        assert d["mobile"] == "9374938988"

    def test_after_quote_contact_unlocked(self, agency_session, fresh_requirement):
        # Submit quote
        q = {"requirement_id": fresh_requirement["id"], "price_per_guard_month": 15000,
             "supervisor_included": True, "replacement_sla_hours": 24}
        r = requests.post(f"{BASE_URL}/api/quotes", json=q,
                          headers=auth_headers(agency_session["token"]))
        assert r.status_code == 200, r.text

        # GET /api/requirements/{id} - full data
        r2 = requests.get(f"{BASE_URL}/api/requirements/{fresh_requirement['id']}",
                          headers=auth_headers(agency_session["token"]))
        assert r2.status_code == 200
        d = r2.json()
        assert d["contact_unlocked"] is True
        assert d["mobile"] == "9374938988"
        assert d["email"] == "TEST_customer@example.com"

        # GET /api/leads - contact unlocked and already_quoted true
        r3 = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(agency_session["token"]))
        assert r3.status_code == 200
        mine = next((x for x in r3.json() if x["id"] == fresh_requirement["id"]), None)
        assert mine and mine["contact_unlocked"] is True and mine["already_quoted"] is True
        assert mine["mobile"] == "9374938988"


# ---------- Report Profile ----------
class TestReportProfile:
    def test_report_without_auth(self):
        db = _mongo()
        ag = db.agencies.find_one({})
        payload = {"reason": "Incorrect information", "details": "Test detail",
                   "reporter_name": "TEST Reporter", "reporter_contact": "test@x.com"}
        r = requests.post(f"{BASE_URL}/api/agencies/{ag['id']}/report", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("ok") is True
        assert "review" in data.get("message", "").lower() or "thank" in data.get("message", "").lower()
        # verify stored
        rep = db.reports.find_one({"agency_id": ag["id"], "reporter_name": "TEST Reporter"},
                                  sort=[("created_at", -1)])
        assert rep and rep["status"] == "OPEN"
        db.reports.delete_one({"id": rep["id"]})

    def test_report_invalid_agency(self):
        r = requests.post(f"{BASE_URL}/api/agencies/nonexistent_id/report",
                          json={"reason": "Other"})
        assert r.status_code == 404

    def test_report_empty_reason(self):
        db = _mongo()
        ag = db.agencies.find_one({})
        r = requests.post(f"{BASE_URL}/api/agencies/{ag['id']}/report", json={"reason": "   "})
        assert r.status_code == 400

    def test_admin_list_and_update_report(self):
        db = _mongo()
        ag = db.agencies.find_one({})
        # create a report
        r = requests.post(f"{BASE_URL}/api/agencies/{ag['id']}/report",
                          json={"reason": "Other", "details": "TEST admin flow"})
        assert r.status_code == 200

        admin = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        tok, _ = create_session(existing_user_id=admin["user_id"])

        r2 = requests.get(f"{BASE_URL}/api/admin/reports", headers=auth_headers(tok))
        assert r2.status_code == 200
        reports = r2.json()
        target = next((x for x in reports if x.get("details") == "TEST admin flow"), None)
        assert target
        assert target["agency_name"] == ag["name"]
        assert target["status"] == "OPEN"

        # Mark reviewed
        r3 = requests.put(f"{BASE_URL}/api/admin/reports/{target['id']}",
                          json={"status": "REVIEWED"}, headers=auth_headers(tok))
        assert r3.status_code == 200
        assert r3.json()["status"] == "REVIEWED"
        # Dismiss
        r4 = requests.put(f"{BASE_URL}/api/admin/reports/{target['id']}",
                          json={"status": "DISMISSED"}, headers=auth_headers(tok))
        assert r4.status_code == 200
        db.reports.delete_one({"id": target["id"]})

    def test_report_invalid_status(self):
        db = _mongo()
        admin = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        tok, _ = create_session(existing_user_id=admin["user_id"])
        r = requests.put(f"{BASE_URL}/api/admin/reports/nonexistent",
                         json={"status": "BOGUS"}, headers=auth_headers(tok))
        assert r.status_code == 400


# ---------- Enquiry Alerts ----------
class TestEnquiryAlerts:
    def test_enquiry_public_and_stored(self):
        marker = f"TEST_enq_{uuid.uuid4().hex[:6]}"
        payload = {"name": marker, "mobile": "9999999999", "email": "test@x.com",
                   "city": "Mumbai", "user_type": "Customer", "message": "hello"}
        r = requests.post(f"{BASE_URL}/api/enquiries", json=payload)
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True and "submitted" in data["message"].lower()

        # Verify stored in admin list
        db = _mongo()
        admin = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        tok, _ = create_session(existing_user_id=admin["user_id"])
        r2 = requests.get(f"{BASE_URL}/api/admin/enquiries", headers=auth_headers(tok))
        assert r2.status_code == 200
        found = next((x for x in r2.json() if x.get("name") == marker), None)
        assert found
        db.enquiries.delete_one({"id": found["id"]})


# ---------- RBAC ----------
class TestRBAC:
    def test_admin_reports_unauthenticated(self):
        assert requests.get(f"{BASE_URL}/api/admin/reports").status_code == 401
        assert requests.put(f"{BASE_URL}/api/admin/reports/x", json={"status": "OPEN"}).status_code == 401

    def test_admin_reports_forbidden_for_customer(self, customer_session):
        r = requests.get(f"{BASE_URL}/api/admin/reports",
                         headers=auth_headers(customer_session["token"]))
        assert r.status_code == 403
        r2 = requests.put(f"{BASE_URL}/api/admin/reports/x", json={"status": "OPEN"},
                          headers=auth_headers(customer_session["token"]))
        assert r2.status_code == 403

    def test_leads_forbidden_for_customer(self, customer_session):
        r = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(customer_session["token"]))
        assert r.status_code == 403

    def test_leads_unauthenticated(self):
        assert requests.get(f"{BASE_URL}/api/leads").status_code == 401

    def test_report_agency_public_no_auth(self):
        db = _mongo()
        ag = db.agencies.find_one({})
        r = requests.post(f"{BASE_URL}/api/agencies/{ag['id']}/report",
                          json={"reason": "Other", "details": "TEST_rbac"})
        assert r.status_code == 200
        rep = db.reports.find_one({"details": "TEST_rbac"})
        if rep: db.reports.delete_one({"id": rep["id"]})


# ---------- Regression ----------
class TestRegression:
    def test_admin_login(self):
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com"),
                                "password": os.environ.get("ADMIN_PASSWORD", "GuardDekho@2026")})
        assert r.status_code == 200
        assert "admin" in r.json().get("roles", [])

    def test_public_endpoints(self):
        for path in ["/api/agencies", "/api/stats", "/api/content/about", "/api/faqs"]:
            r = requests.get(f"{BASE_URL}{path}")
            assert r.status_code == 200, f"{path} -> {r.status_code}"
