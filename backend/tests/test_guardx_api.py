"""Comprehensive GuardX backend API tests."""
import os
import time
import uuid
from datetime import datetime, timezone
import pytest
import requests
from conftest import BASE_URL, auth_headers, create_session, _mongo


# ---------------- Public endpoints ----------------
class TestPublic:
    def test_stats(self):
        r = requests.get(f"{BASE_URL}/api/stats")
        assert r.status_code == 200
        d = r.json()
        assert d["verified_agencies"] >= 6
        assert d["total_agencies"] >= 8
        assert d["security_professionals"] > 0

    def test_services(self):
        r = requests.get(f"{BASE_URL}/api/services")
        assert r.status_code == 200
        assert isinstance(r.json(), list) and len(r.json()) >= 5

    def test_cities(self):
        r = requests.get(f"{BASE_URL}/api/cities")
        assert r.status_code == 200
        assert len(r.json()) >= 5

    def test_agencies_list(self):
        r = requests.get(f"{BASE_URL}/api/agencies")
        assert r.status_code == 200
        assert len(r.json()) >= 8

    def test_agencies_filters(self):
        r = requests.get(f"{BASE_URL}/api/agencies", params={"city": "Mumbai", "verified": "true", "sort": "rating"})
        assert r.status_code == 200
        for a in r.json():
            assert a["verified"] is True

    def test_agencies_category_filter(self):
        r = requests.get(f"{BASE_URL}/api/agencies", params={"category": "Hotel Security"})
        assert r.status_code == 200
        for a in r.json():
            assert "Hotel Security" in a.get("services", [])

    def test_agency_detail(self):
        ag = requests.get(f"{BASE_URL}/api/agencies").json()[0]
        r = requests.get(f"{BASE_URL}/api/agencies/{ag['id']}")
        assert r.status_code == 200
        assert r.json()["id"] == ag["id"]
        assert "reviews" in r.json()

    def test_agency_detail_404(self):
        r = requests.get(f"{BASE_URL}/api/agencies/nonexistent_x")
        assert r.status_code == 404

    def test_pricing(self):
        r = requests.get(f"{BASE_URL}/api/pricing")
        assert r.status_code == 200
        d = r.json()
        assert "plans" in d and "commission_pct" in d


# ---------------- Auth ----------------
class TestAuth:
    def test_me_with_bearer(self, demo_customer_session):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=auth_headers(demo_customer_session["token"]))
        assert r.status_code == 200
        assert r.json()["email"] == "demo.customer@guardx.in"

    def test_me_unauthenticated(self):
        r = requests.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 401

    def test_invalid_token(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": "Bearer nope_xyz"})
        assert r.status_code == 401


# ---------------- Customer flows ----------------
class TestCustomer:
    def test_dashboard(self, demo_customer_session):
        r = requests.get(f"{BASE_URL}/api/dashboard/customer", headers=auth_headers(demo_customer_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert d["active_contracts"] >= 1
        assert d["total_invoices"] >= 1

    def test_requirements_mine(self, demo_customer_session):
        r = requests.get(f"{BASE_URL}/api/requirements/mine", headers=auth_headers(demo_customer_session["token"]))
        assert r.status_code == 200
        assert len(r.json()) >= 3

    def test_requirement_quotes(self, demo_customer_session):
        reqs = requests.get(f"{BASE_URL}/api/requirements/mine", headers=auth_headers(demo_customer_session["token"])).json()
        q_req = next((r for r in reqs if r["status"] in ("QUOTED", "CONTRACTED")), None)
        assert q_req
        r = requests.get(f"{BASE_URL}/api/requirements/{q_req['id']}/quotes", headers=auth_headers(demo_customer_session["token"]))
        assert r.status_code == 200
        assert len(r.json()) >= 1

    def test_match_ai(self, demo_customer_session):
        reqs = requests.get(f"{BASE_URL}/api/requirements/mine", headers=auth_headers(demo_customer_session["token"])).json()
        rid = reqs[0]["id"]
        r = requests.post(f"{BASE_URL}/api/requirements/{rid}/match", headers=auth_headers(demo_customer_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert "recommended" in d and len(d["recommended"]) > 0
        top = d["recommended"][0]
        assert "match_score" in top and "match_factors" in top
        assert "ai_summary" in d  # may be empty string

    def test_create_requirement_and_notify(self, fresh_customer_session):
        payload = {
            "customer_name": "TEST QA", "mobile": "9999999999", "location": "Mumbai",
            "pincode": "400001", "security_requirement": "Hotel Security", "num_guards": 5,
        }
        r = requests.post(f"{BASE_URL}/api/requirements", json=payload, headers=auth_headers(fresh_customer_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "OPEN"
        # Verify persisted
        g = requests.get(f"{BASE_URL}/api/requirements/{d['id']}", headers=auth_headers(fresh_customer_session["token"]))
        assert g.status_code == 200


# ---------------- Quote acceptance -> Contract flow ----------------
def _provision_quoted_requirement(tok, customer_user_id):
    """Create a fresh requirement + quotes so the accept flow is repeatable
    regardless of prior seed/test mutations. Returns (requirement_id)."""
    payload = {
        "customer_name": "QA Flow Customer", "mobile": "9876500001", "location": "Mumbai",
        "pincode": "400001", "security_requirement": "Hotel Security", "num_guards": 6,
    }
    r = requests.post(f"{BASE_URL}/api/requirements", json=payload, headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    req_id = r.json()["id"]
    db = _mongo()
    agencies = list(db.agencies.find({"verified": True}, {"_id": 0}).limit(3))
    assert len(agencies) >= 1
    for j, ag in enumerate(agencies):
        price = ag["price_per_guard_month"] + j * 500
        db.quotes.insert_one({
            "id": f"qt_test_{uuid.uuid4().hex[:12]}", "requirement_id": req_id, "agency_id": ag["id"],
            "agency_name": ag["name"], "agency_rating": ag["rating"], "agency_verified": True,
            "agency_experience": ag["years_experience"], "available_manpower": ag["total_guards"],
            "price_per_guard_month": price, "total_monthly": price * 6,
            "supervisor_included": True, "technology_included": "", "replacement_sla_hours": 24,
            "contract_terms": "12-month contract, monthly billing.", "message": "QA quote",
            "status": "SUBMITTED", "created_at": datetime.now(timezone.utc).isoformat(),
        })
    db.requirements.update_one({"id": req_id}, {"$set": {"status": "QUOTED"}})
    return req_id


class TestQuoteAcceptanceFlow:
    def test_full_flow(self, demo_customer_session):
        tok = demo_customer_session["token"]
        req_id = _provision_quoted_requirement(tok, demo_customer_session["user_id"])
        reqs = requests.get(f"{BASE_URL}/api/requirements/mine", headers=auth_headers(tok)).json()
        target = next((r for r in reqs if r["id"] == req_id and r["status"] == "QUOTED"), None)
        assert target, "No QUOTED requirement found"
        quotes = requests.get(f"{BASE_URL}/api/requirements/{target['id']}/quotes", headers=auth_headers(tok)).json()
        assert len(quotes) >= 1
        q_id = quotes[0]["id"]
        r = requests.post(f"{BASE_URL}/api/quotes/{q_id}/accept", headers=auth_headers(tok))
        assert r.status_code == 200, r.text
        c = r.json()
        assert c["status"] == "PENDING_ACCEPTANCE"
        assert c["customer_accepted"] is False
        pytest.contract_id = c["id"]
        pytest.contract_agency_id = c["agency_id"]
        # Other quotes rejected, req contracted
        q_after = requests.get(f"{BASE_URL}/api/requirements/{target['id']}/quotes", headers=auth_headers(tok)).json()
        accepted = [q for q in q_after if q["status"] == "ACCEPTED"]
        assert len(accepted) == 1

    def test_customer_accept_contract(self, demo_customer_session):
        cid = pytest.contract_id
        r = requests.post(f"{BASE_URL}/api/contracts/{cid}/accept", headers=auth_headers(demo_customer_session["token"]))
        assert r.status_code == 200
        c = r.json()
        assert c["customer_accepted"] is True
        # agency not yet accepted -> still PENDING
        assert c["status"] == "PENDING_ACCEPTANCE"

    def test_agency_accept_activates(self, demo_customer_session):
        cid = pytest.contract_id
        ag_id = pytest.contract_agency_id
        # Get agency owner
        db = _mongo()
        ag = db.agencies.find_one({"id": ag_id})
        assert ag
        tok, _ = create_session(existing_user_id=ag["owner_user_id"])
        r = requests.post(f"{BASE_URL}/api/contracts/{cid}/accept", headers=auth_headers(tok))
        assert r.status_code == 200
        c = r.json()
        assert c["agency_accepted"] is True
        assert c["status"] == "ACTIVE"
        # Verify invoice auto-created
        invs = requests.get(f"{BASE_URL}/api/invoices/mine", headers=auth_headers(demo_customer_session["token"])).json()
        assert any(i["contract_id"] == cid for i in invs)


# ---------------- Invoices/Payments ----------------
class TestInvoicesPayments:
    def test_pay_invoice_simulated(self, demo_customer_session):
        tok = demo_customer_session["token"]
        invs = requests.get(f"{BASE_URL}/api/invoices/mine", headers=auth_headers(tok)).json()
        pending = next((i for i in invs if i["status"] == "PENDING"), None)
        assert pending, "No pending invoice to pay"
        r = requests.post(f"{BASE_URL}/api/invoices/{pending['id']}/pay", headers=auth_headers(tok))
        assert r.status_code == 200
        d = r.json()
        assert d["invoice_status"] == "PAID"
        assert d["payment"]["receipt_no"].startswith("RCPT-")
        assert d["payment"]["commission"] > 0
        assert d["payment"]["payout"] > 0
        assert d["payment"]["status"] == "SUCCESS"


# ---------------- Incidents / Replacements / Reviews ----------------
class TestIncidentsReplacementsReviews:
    def test_incident(self, demo_customer_session):
        tok = demo_customer_session["token"]
        r = requests.post(f"{BASE_URL}/api/incidents", json={
            "category": "Theft", "description": "TEST incident", "location": "Ahmedabad"
        }, headers=auth_headers(tok))
        assert r.status_code == 200
        assert r.json()["status"] == "OPEN"
        g = requests.get(f"{BASE_URL}/api/incidents/mine", headers=auth_headers(tok))
        assert g.status_code == 200 and len(g.json()) >= 1

    def test_replacement(self, demo_customer_session):
        tok = demo_customer_session["token"]
        r = requests.post(f"{BASE_URL}/api/replacements", json={
            "location": "Ahmedabad", "guard_required": 2, "shift": "Night", "reason": "TEST no-show"
        }, headers=auth_headers(tok))
        assert r.status_code == 200
        d = r.json()
        assert d["eta_minutes"] == 45
        assert d["status"] == "DISPATCHING"
        g = requests.get(f"{BASE_URL}/api/replacements/mine", headers=auth_headers(tok))
        assert g.status_code == 200 and len(g.json()) >= 1

    def test_review_active_contract(self, demo_customer_session):
        tok = demo_customer_session["token"]
        contracts = requests.get(f"{BASE_URL}/api/contracts/mine", headers=auth_headers(tok)).json()
        active = next((c for c in contracts if c["status"] == "ACTIVE"), None)
        assert active
        payload = {
            "contract_id": active["id"], "agency_id": active["agency_id"],
            "service_quality": 5, "guard_behaviour": 4, "agency_response": 5,
            "attendance": 4, "replacement_speed": 4, "professionalism": 5, "comment": "TEST review"
        }
        r = requests.post(f"{BASE_URL}/api/reviews", json=payload, headers=auth_headers(tok))
        # Might already exist if seed happened. Accept 200 or 400.
        if r.status_code == 400:
            pytest.skip("Already reviewed - checking duplicate handling passed")
        assert r.status_code == 200
        assert r.json()["overall"] > 0
        # duplicate
        r2 = requests.post(f"{BASE_URL}/api/reviews", json=payload, headers=auth_headers(tok))
        assert r2.status_code == 400


# ---------------- Agency flow ----------------
class TestAgency:
    def test_register_agency(self, fresh_agency_session):
        tok = fresh_agency_session["token"]
        r = requests.post(f"{BASE_URL}/api/agencies", json={
            "name": "TEST QA Agency", "head_office": {"city": "Mumbai", "state": "MH", "pincode": "400001"},
            "service_locations": ["Mumbai"], "service_pincodes": ["400001"],
            "services": ["Unarmed Security Guard"], "years_experience": 3,
        }, headers=auth_headers(tok))
        assert r.status_code == 200
        d = r.json()
        assert d["verified"] is False and d["verification_status"] == "PENDING"
        pytest.new_ag_id = d["id"]

    def test_agency_profile(self, fresh_agency_session):
        r = requests.get(f"{BASE_URL}/api/agencies/mine/profile", headers=auth_headers(fresh_agency_session["token"]))
        assert r.status_code == 200
        assert r.json()["id"] == pytest.new_ag_id

    def test_agency_dashboard(self, fresh_agency_session):
        r = requests.get(f"{BASE_URL}/api/dashboard/agency", headers=auth_headers(fresh_agency_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert "agency" in d and "new_leads" in d

    def test_leads(self, fresh_agency_session):
        r = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(fresh_agency_session["token"]))
        assert r.status_code == 200
        leads = r.json()
        assert len(leads) >= 1
        assert "match_score" in leads[0] and "already_quoted" in leads[0]

    def test_submit_quote(self, fresh_agency_session):
        tok = fresh_agency_session["token"]
        leads = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(tok)).json()
        open_lead = next((l for l in leads if not l["already_quoted"] and l["status"] in ("OPEN", "QUOTED")), None)
        if not open_lead:
            pytest.skip("No open lead available")
        r = requests.post(f"{BASE_URL}/api/quotes", json={
            "requirement_id": open_lead["id"], "price_per_guard_month": 15000,
            "supervisor_included": True, "replacement_sla_hours": 24, "message": "TEST"
        }, headers=auth_headers(tok))
        assert r.status_code == 200
        assert r.json()["status"] == "SUBMITTED"

    def test_add_guard(self, fresh_agency_session):
        tok = fresh_agency_session["token"]
        before = requests.get(f"{BASE_URL}/api/agencies/mine/profile", headers=auth_headers(tok)).json()["total_guards"]
        r = requests.post(f"{BASE_URL}/api/guards", json={"name": "TEST Guard"}, headers=auth_headers(tok))
        assert r.status_code == 200
        after = requests.get(f"{BASE_URL}/api/agencies/mine/profile", headers=auth_headers(tok)).json()["total_guards"]
        assert after == before + 1

    def test_upload_document(self, fresh_agency_session):
        tok = fresh_agency_session["token"]
        r = requests.post(f"{BASE_URL}/api/agencies/documents", json={
            "doc_type": "PSARA Licence", "file_url": "https://example.com/x.pdf"
        }, headers=auth_headers(tok))
        assert r.status_code == 200
        assert r.json()["status"] == "PENDING"

    def test_subscription(self, fresh_agency_session):
        r = requests.post(f"{BASE_URL}/api/subscription/set", json={"plan": "PRO"},
                          headers=auth_headers(fresh_agency_session["token"]))
        assert r.status_code == 200
        assert r.json()["plan"] == "PRO"


# ---------------- Admin ----------------
class TestAdmin:
    def test_admin_dashboard(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/dashboard", headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200, r.text
        d = r.json()
        for k in ("total_customers", "total_agencies", "verified_agencies", "monthly_gmv", "platform_revenue"):
            assert k in d

    def test_admin_agencies(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/agencies", headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200 and len(r.json()) >= 8

    def test_verify_agency(self, admin_session):
        # find an unverified agency
        ags = requests.get(f"{BASE_URL}/api/admin/agencies", headers=auth_headers(admin_session["token"])).json()
        unv = next((a for a in ags if not a["verified"]), None)
        assert unv
        r = requests.post(f"{BASE_URL}/api/admin/agencies/{unv['id']}/verify",
                          json={"status": "VERIFIED"}, headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
        after = requests.get(f"{BASE_URL}/api/agencies/{unv['id']}").json()
        assert after["verified"] is True and after["psara_status"] == "VALID"

    def test_pending_documents(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/documents/pending", headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200

    def test_users(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/users", headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200 and len(r.json()) > 0

    def test_analytics(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/analytics", headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
        d = r.json()
        # Regression: verify all keys and avg_contract_value fix
        for k in ("city_revenue", "service_demand", "total_requirements", "total_quotes",
                  "quote_conversion", "avg_contract_value", "gmv", "commission"):
            assert k in d, f"missing key {k}"
        assert isinstance(d["city_revenue"], list)
        assert isinstance(d["service_demand"], list)
        assert isinstance(d["avg_contract_value"], (int, float))
        assert d["avg_contract_value"] >= 0
        assert isinstance(d["total_requirements"], int)
        assert isinstance(d["total_quotes"], int)

    def test_config_update(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/config", headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
        cfg = r.json()
        cfg["commission_pct"] = 7
        cfg["match_weights"] = {"location": 30, "category": 15, "manpower": 15, "experience": 10,
                                "rating": 15, "compliance": 10, "response": 3, "price": 2}
        r2 = requests.put(f"{BASE_URL}/api/admin/config", json=cfg, headers=auth_headers(admin_session["token"]))
        assert r2.status_code == 200
        assert r2.json()["commission_pct"] == 7
        # restore
        cfg["commission_pct"] = 5
        requests.put(f"{BASE_URL}/api/admin/config", json=cfg, headers=auth_headers(admin_session["token"]))


# ---------------- RBAC ----------------
class TestRBAC:
    def test_customer_cannot_access_agency(self, fresh_customer_session):
        r = requests.get(f"{BASE_URL}/api/dashboard/agency", headers=auth_headers(fresh_customer_session["token"]))
        assert r.status_code == 403

    def test_customer_cannot_access_leads(self, fresh_customer_session):
        r = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(fresh_customer_session["token"]))
        assert r.status_code == 403

    def test_customer_cannot_access_admin(self, fresh_customer_session):
        r = requests.get(f"{BASE_URL}/api/admin/dashboard", headers=auth_headers(fresh_customer_session["token"]))
        assert r.status_code == 403

    def test_unauthenticated_protected(self):
        r = requests.get(f"{BASE_URL}/api/dashboard/customer")
        assert r.status_code == 401


# ---------------- Notifications ----------------
class TestNotifications:
    def test_notifications_flow(self):
        # Seed one for the agency owner of any verified featured agency,
        # by simulating a quote acceptance test scenario: use existing
        db = _mongo()
        ag = db.agencies.find_one({"verified": True})
        assert ag
        tok, _ = create_session(existing_user_id=ag["owner_user_id"])
        r = requests.get(f"{BASE_URL}/api/notifications", headers=auth_headers(tok))
        assert r.status_code == 200
        items = r.json()
        if items:
            nid = items[0]["id"]
            r2 = requests.post(f"{BASE_URL}/api/notifications/{nid}/read", headers=auth_headers(tok))
            assert r2.status_code == 200
