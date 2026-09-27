"""End-to-end tests for Admin Lead Forwarding & Distribution (Phase 1).

Covers: lead_no assignment, admin lead list/stats/detail, smart agency search,
forward (basic/full + dup protection + resend), agency my-leads privacy,
view/respond flow, admin tracking + timeline + notes + status change,
Super Admin vs Lead Manager RBAC, and RBAC/privacy for customers.
"""
import os
import uuid
import requests
import pytest
from conftest import BASE_URL, create_session, auth_headers, _mongo


# -------------------- helpers --------------------

def _register_customer():
    email = f"qa_cust_{uuid.uuid4().hex[:8]}@guardx.in"
    tok, _uid = create_session(roles=["customer"], email=email)
    return tok, email


def _create_lead(token, mobile="9999999999", email="customer@qa.in"):
    body = {
        "customer_name": "TEST QA Customer", "mobile": mobile, "email": email,
        "location": "Bengaluru", "pincode": "560001",
        "security_requirement": "Guard", "num_guards": 3,
    }
    r = requests.post(f"{BASE_URL}/api/requirements", json=body,
                      headers=auth_headers(token))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def admin_tok():
    db = _mongo()
    u = db.users.find_one({"email": "kamal.17chaudhary@gmail.com"})
    assert u, "admin missing"
    tok, _ = create_session(existing_user_id=u["user_id"])
    return tok


@pytest.fixture(scope="module")
def agency_tok():
    db = _mongo()
    ag = db.agencies.find_one({"verified": True})
    assert ag, "no verified agency in db"
    owner_id = ag["owner_user_id"]
    # ensure owner has 'agency' role
    db.users.update_one({"user_id": owner_id},
                        {"$addToSet": {"roles": "agency"}})
    tok, _ = create_session(existing_user_id=owner_id)
    return tok, ag


@pytest.fixture(scope="module")
def customer_tok():
    tok, email = _register_customer()
    return tok


@pytest.fixture(scope="module")
def fresh_lead(customer_tok):
    return _create_lead(customer_tok, mobile="9876500011")


# =========================================================
# 1. Lead numbering & backfill
# =========================================================
class TestLeadNumbering:
    def test_new_requirement_has_lead_no_and_status(self, fresh_lead):
        assert fresh_lead.get("lead_no", "").startswith("GD-"), fresh_lead
        assert fresh_lead["lead_status"] == "New"

    def test_backfill_no_missing_lead_no(self):
        db = _mongo()
        missing = db.requirements.count_documents({"lead_no": {"$exists": False}})
        assert missing == 0


# =========================================================
# 2. Admin list / stats / detail
# =========================================================
class TestAdminListing:
    def test_list_leads_returns_counts(self, admin_tok, fresh_lead):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) >= 1
        target = next((x for x in data if x["id"] == fresh_lead["id"]), None)
        assert target, "created lead missing from admin list"
        for k in ("forwarded_count", "viewed_count", "accepted_count", "lead_status"):
            assert k in target

    def test_list_search_by_lead_no(self, admin_tok, fresh_lead):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         params={"q": fresh_lead["lead_no"]},
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        assert any(x["id"] == fresh_lead["id"] for x in r.json())

    def test_list_filter_status(self, admin_tok):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         params={"status": "New"},
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        assert all(x["lead_status"] == "New" for x in r.json())

    def test_stats(self, admin_tok):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/stats",
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        data = r.json()
        assert "total" in data and "by_status" in data
        assert "forwarded_assignments" in data
        for s in ("New", "Forwarded", "Viewed", "Accepted"):
            assert s in data["by_status"]

    def test_detail(self, admin_tok, fresh_lead):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}",
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        data = r.json()
        for k in ("assignments", "notes", "activities", "quote_count"):
            assert k in data


# =========================================================
# 3. Smart agency search
# =========================================================
class TestAgencySearch:
    def test_agency_search_flag(self, admin_tok, fresh_lead):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/agencies",
                         params={"lead_id": fresh_lead["id"], "verified": True},
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        ags = r.json()
        assert isinstance(ags, list) and ags, "expected verified agencies"
        assert all("already_forwarded" in a for a in ags)


# =========================================================
# 4. Forward — basic mode, duplicate protection, resend
# =========================================================
class TestForward:
    def test_forward_basic_and_dup(self, admin_tok, agency_tok, fresh_lead):
        _, ag = agency_tok
        r = requests.post(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/forward",
            json={"agency_ids": [ag["id"]], "share_mode": "basic",
                  "message": "please review"},
            headers=auth_headers(admin_tok))
        assert r.status_code == 200, r.text
        assert ag["name"] in r.json()["forwarded"]

        # dup (no resend)
        r2 = requests.post(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/forward",
            json={"agency_ids": [ag["id"]], "share_mode": "basic"},
            headers=auth_headers(admin_tok))
        assert r2.status_code == 200
        assert ag["name"] in r2.json()["skipped_existing"]
        assert ag["name"] not in r2.json()["forwarded"]

        # resend=True
        r3 = requests.post(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/forward",
            json={"agency_ids": [ag["id"]], "share_mode": "basic", "resend": True},
            headers=auth_headers(admin_tok))
        assert r3.status_code == 200
        assert ag["name"] in r3.json()["forwarded"]

        # lead_status should now be Forwarded (or later)
        det = requests.get(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}",
            headers=auth_headers(admin_tok)).json()
        assert det["lead_status"] in ("Forwarded", "Viewed", "Accepted",
                                      "Interested", "Customer Contacted")

    def test_forward_bad_share_mode(self, admin_tok, agency_tok, fresh_lead):
        _, ag = agency_tok
        r = requests.post(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/forward",
            json={"agency_ids": [ag["id"]], "share_mode": "weird"},
            headers=auth_headers(admin_tok))
        assert r.status_code == 400


# =========================================================
# 5. Agency my-leads privacy + view + respond
# =========================================================
class TestAgencyMyLeads:
    def test_basic_mode_masks_phone_only(self, agency_tok, fresh_lead):
        tok, ag = agency_tok
        r = requests.get(f"{BASE_URL}/api/agency/my-leads",
                         headers=auth_headers(tok))
        assert r.status_code == 200, r.text
        rows = r.json()
        mine = next((x for x in rows if x["assignment"]["lead_id"] == fresh_lead["id"]), None)
        assert mine, "agency my-leads missing forwarded lead"
        lead = mine["lead"]
        assert lead["contact_unlocked"] is False
        assert "•" in lead["mobile"] or "*" in lead["mobile"] or lead["mobile"] != "9876500011"
        # customer_name & email must be visible in basic
        assert lead["customer_name"] == "TEST QA Customer"
        assert lead["email"] == "customer@qa.in"
        # privacy: only this agency's assignment returned
        for row in rows:
            assert row["assignment"]["agency_id"] == ag["id"]

    def test_agency_view_marks_viewed_and_bumps_status(self, admin_tok, agency_tok, fresh_lead):
        tok, ag = agency_tok
        rows = requests.get(f"{BASE_URL}/api/agency/my-leads",
                            headers=auth_headers(tok)).json()
        asn = next(x["assignment"] for x in rows if x["assignment"]["lead_id"] == fresh_lead["id"])
        r = requests.get(f"{BASE_URL}/api/agency/my-leads/{asn['id']}",
                         headers=auth_headers(tok))
        assert r.status_code == 200
        assert r.json()["assignment"]["viewed"] is True
        det = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}",
                           headers=auth_headers(admin_tok)).json()
        # status was Forwarded -> Viewed
        assert det["lead_status"] in ("Viewed", "Accepted", "Interested", "Customer Contacted")
        acts = [a["action"] for a in det["activities"]]
        assert any("viewed" in a.lower() for a in acts)

    def test_agency_respond_accepted(self, admin_tok, agency_tok, fresh_lead):
        tok, ag = agency_tok
        rows = requests.get(f"{BASE_URL}/api/agency/my-leads",
                            headers=auth_headers(tok)).json()
        asn = next(x["assignment"] for x in rows if x["assignment"]["lead_id"] == fresh_lead["id"])
        r = requests.post(f"{BASE_URL}/api/agency/my-leads/{asn['id']}/respond",
                          json={"response": "ACCEPTED"},
                          headers=auth_headers(tok))
        assert r.status_code == 200
        det = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}",
                           headers=auth_headers(admin_tok)).json()
        assert det["lead_status"] == "Accepted"
        assert det["assignments"][0]["response"] == "ACCEPTED"
        assert det["accepted_count"] if "accepted_count" in det else True

    def test_full_mode_reveals_phone(self, admin_tok, agency_tok, customer_tok):
        tok, ag = agency_tok
        # fresh lead for isolated test
        lead = _create_lead(customer_tok, mobile="9111122223")
        requests.post(
            f"{BASE_URL}/api/admin/leadmgr/leads/{lead['id']}/forward",
            json={"agency_ids": [ag["id"]], "share_mode": "basic"},
            headers=auth_headers(admin_tok))
        # find the assignment
        det = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads/{lead['id']}",
                           headers=auth_headers(admin_tok)).json()
        asn_id = det["assignments"][0]["id"]
        # switch to full
        r = requests.put(
            f"{BASE_URL}/api/admin/leadmgr/assignments/{asn_id}/share-mode",
            json={"share_mode": "full"},
            headers=auth_headers(admin_tok))
        assert r.status_code == 200
        # agency view should now show full phone
        rows = requests.get(f"{BASE_URL}/api/agency/my-leads",
                            headers=auth_headers(tok)).json()
        mine = next(x for x in rows if x["assignment"]["lead_id"] == lead["id"])
        assert mine["lead"]["contact_unlocked"] is True
        assert mine["lead"]["mobile"] == "9111122223"


# =========================================================
# 6. Admin: notes, status, reminder
# =========================================================
class TestAdminOps:
    def test_add_note_and_status_change(self, admin_tok, fresh_lead, agency_tok):
        r = requests.post(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/notes",
            json={"note": "TEST internal note"},
            headers=auth_headers(admin_tok))
        assert r.status_code == 200
        # notes must NOT surface in agency my-leads
        tok, ag = agency_tok
        rows = requests.get(f"{BASE_URL}/api/agency/my-leads",
                            headers=auth_headers(tok)).json()
        mine = next(x for x in rows if x["assignment"]["lead_id"] == fresh_lead["id"])
        # `lead` dict must not contain "notes" leak
        for row in rows:
            assert "notes" not in row  # top-level
        assert "notes" not in mine["lead"] or mine["lead"].get("notes") in (None, [])

        # status change
        r = requests.put(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/status",
            json={"status": "Customer Contacted"},
            headers=auth_headers(admin_tok))
        assert r.status_code == 200
        assert r.json()["lead_status"] == "Customer Contacted"

        # invalid status
        r = requests.put(
            f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}/status",
            json={"status": "Foo"},
            headers=auth_headers(admin_tok))
        assert r.status_code == 400

    def test_reminder(self, admin_tok, agency_tok, fresh_lead):
        det = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads/{fresh_lead['id']}",
                           headers=auth_headers(admin_tok)).json()
        asn_id = det["assignments"][0]["id"]
        r = requests.post(
            f"{BASE_URL}/api/admin/leadmgr/assignments/{asn_id}/remind",
            headers=auth_headers(admin_tok))
        assert r.status_code == 200


# =========================================================
# 7. RBAC: super-admin vs lead_manager vs customer vs unauth
# =========================================================
class TestRBAC:
    def test_unauth_returns_401(self):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads")
        assert r.status_code == 401
        r = requests.get(f"{BASE_URL}/api/agency/my-leads")
        assert r.status_code == 401

    def test_customer_forbidden(self, customer_tok):
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         headers=auth_headers(customer_tok))
        assert r.status_code == 403
        r = requests.get(f"{BASE_URL}/api/agency/my-leads",
                         headers=auth_headers(customer_tok))
        assert r.status_code == 403

    def test_lead_manager_can_access_but_not_super_admin_routes(self, admin_tok):
        # create a fresh user, grant lead_manager
        db = _mongo()
        uid = f"user_test_lm_{uuid.uuid4().hex[:8]}"
        db.users.insert_one({"user_id": uid, "email": f"{uid}@guardx.in",
                             "name": "TEST LM", "roles": ["customer"],
                             "active_role": "customer"})
        r = requests.put(f"{BASE_URL}/api/admin/users/{uid}/lead-manager",
                         json={"enabled": True},
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        assert "lead_manager" in r.json()["roles"]
        lm_tok, _ = create_session(existing_user_id=uid)

        # LM can access lead-mgr list & detail & notes
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         headers=auth_headers(lm_tok))
        assert r.status_code == 200
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/stats",
                         headers=auth_headers(lm_tok))
        assert r.status_code == 200

        # LM CANNOT toggle role / change global settings / archive
        r = requests.put(f"{BASE_URL}/api/admin/users/{uid}/lead-manager",
                         json={"enabled": False},
                         headers=auth_headers(lm_tok))
        assert r.status_code == 403
        r = requests.put(f"{BASE_URL}/api/admin/leadmgr/settings",
                         json={"lead_sharing_default": "basic"},
                         headers=auth_headers(lm_tok))
        assert r.status_code == 403

        # revoke — check role removed
        r = requests.put(f"{BASE_URL}/api/admin/users/{uid}/lead-manager",
                         json={"enabled": False},
                         headers=auth_headers(admin_tok))
        assert r.status_code == 200
        assert "lead_manager" not in r.json().get("roles", [])
        # and now LM token gets 403
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         headers=auth_headers(lm_tok))
        assert r.status_code == 403


# =========================================================
# 8. Regression — open marketplace still works
# =========================================================
class TestRegression:
    def test_get_leads_agency(self, agency_tok):
        tok, _ = agency_tok
        r = requests.get(f"{BASE_URL}/api/leads", headers=auth_headers(tok))
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            # quote_count present and contact masked-until-quote
            assert "quote_count" in data[0]

    def test_public_endpoints(self):
        for path in ("/api/agencies", "/api/stats", "/api/faqs",
                     "/api/content/about"):
            r = requests.get(f"{BASE_URL}{path}")
            assert r.status_code == 200, f"{path} failed: {r.status_code}"
