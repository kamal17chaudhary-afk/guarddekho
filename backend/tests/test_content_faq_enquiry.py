"""Tests for new GuardDekho content (About/Contact/FAQ), Enquiries, and admin CRUD."""
import uuid
import pytest
import requests
from conftest import BASE_URL, auth_headers, create_session


# ------------------- Public content -------------------
class TestPublicContent:
    def test_about_public(self):
        r = requests.get(f"{BASE_URL}/api/content/about")
        assert r.status_code == 200
        d = r.json()
        # Published content should have expected sections
        assert isinstance(d, dict)
        # Content seeded from ABOUT_CONTENT — at least a few keys expected
        assert len(d.keys()) > 0

    def test_contact_public(self):
        r = requests.get(f"{BASE_URL}/api/content/contact")
        assert r.status_code == 200
        d = r.json()
        assert isinstance(d, dict)
        # Should contain email/phone fields (seeded)
        # loose check — at least one contact-related key
        assert any(k in d for k in ("email", "phone", "whatsapp", "address"))

    def test_faqs_public(self):
        r = requests.get(f"{BASE_URL}/api/faqs")
        assert r.status_code == 200
        items = r.json()
        assert isinstance(items, list)
        # Seed has 17 FAQs (11 customer + 6 agency)
        assert len(items) >= 15
        cats = {i["category"] for i in items}
        assert "customer" in cats and "agency" in cats
        # unpublished FAQs must not appear
        for it in items:
            assert it.get("enabled", True) is True


# ------------------- Enquiries -------------------
class TestEnquiries:
    def test_submit_enquiry_success(self):
        payload = {
            "name": f"TEST User {uuid.uuid4().hex[:6]}",
            "mobile": "9998887777",
            "email": "test_enq@example.com",
            "city": "Mumbai",
            "user_type": "Customer",
            "requirement": "Hotel Security",
            "message": "Need 5 guards for a hotel",
        }
        r = requests.post(f"{BASE_URL}/api/enquiries", json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("ok") is True
        assert "successfully" in d.get("message", "")

    def test_submit_enquiry_missing_name(self):
        r = requests.post(f"{BASE_URL}/api/enquiries", json={"name": "", "mobile": "9999999999"})
        assert r.status_code in (400, 422)

    def test_submit_enquiry_missing_mobile(self):
        r = requests.post(f"{BASE_URL}/api/enquiries", json={"name": "TEST X", "mobile": ""})
        assert r.status_code in (400, 422)


# ------------------- Admin content CRUD -------------------
@pytest.fixture(scope="module", autouse=True)
def _restore_content_after_module():
    """Ensure About/Contact seeded content is restored after mutating tests."""
    yield
    try:
        from conftest import _mongo
        import sys, os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
        sys.path.insert(0, "/app/backend")
        from seed import ABOUT_CONTENT, CONTACT_CONTENT
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        db = _mongo()
        db.content.update_one({"id": "about"},
            {"$set": {"draft": ABOUT_CONTENT, "published": ABOUT_CONTENT,
                      "has_draft": False, "updated_at": now}}, upsert=True)
        db.content.update_one({"id": "contact"},
            {"$set": {"id": "contact", **CONTACT_CONTENT, "updated_at": now}}, upsert=True)
    except Exception as e:
        print("restore skipped:", e)


class TestAdminContent:
    def test_admin_get_about(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/content/about",
                         headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert "published" in d or "draft" in d

    def test_admin_about_draft_then_publish(self, admin_session):
        # Save draft
        marker = f"TEST_MARKER_{uuid.uuid4().hex[:8]}"
        draft = {"heading": marker, "intro": ["p1", "p2"]}
        r = requests.put(f"{BASE_URL}/api/admin/content/about", json=draft,
                         headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
        d = r.json()
        assert d.get("draft", {}).get("heading") == marker
        # Public should NOT yet reflect
        pub = requests.get(f"{BASE_URL}/api/content/about").json()
        assert pub.get("heading") != marker
        # Publish
        r2 = requests.post(f"{BASE_URL}/api/admin/content/about/publish",
                           headers=auth_headers(admin_session["token"]))
        assert r2.status_code == 200
        # Public reflects now
        pub2 = requests.get(f"{BASE_URL}/api/content/about").json()
        assert pub2.get("heading") == marker

    def test_admin_get_contact(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/content/contact",
                         headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200

    def test_admin_update_contact(self, admin_session):
        marker_email = f"test_{uuid.uuid4().hex[:6]}@guarddekho.com"
        payload = {"email": marker_email, "phone": "+91 99999 00000",
                   "whatsapp": "+91 99999 00000", "address": "Test Addr", "form_enabled": True}
        r = requests.put(f"{BASE_URL}/api/admin/content/contact", json=payload,
                         headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
        # Reflect on public
        pub = requests.get(f"{BASE_URL}/api/content/contact").json()
        assert pub.get("email") == marker_email


# ------------------- Admin FAQs CRUD -------------------
class TestAdminFAQs:
    def test_admin_faq_lifecycle(self, admin_session):
        h = auth_headers(admin_session["token"])
        # Create
        payload = {"category": "customer", "question": f"TEST Q {uuid.uuid4().hex[:6]}?",
                   "answer": "TEST answer", "enabled": True}
        r = requests.post(f"{BASE_URL}/api/admin/faqs", json=payload, headers=h)
        assert r.status_code == 200
        faq = r.json()
        assert faq["id"].startswith("faq")
        fid = faq["id"]
        # List
        r_list = requests.get(f"{BASE_URL}/api/admin/faqs", headers=h)
        assert r_list.status_code == 200
        assert any(f["id"] == fid for f in r_list.json())
        # Update
        r_upd = requests.put(f"{BASE_URL}/api/admin/faqs/{fid}",
                             json={"answer": "TEST updated"}, headers=h)
        assert r_upd.status_code == 200
        assert r_upd.json()["answer"] == "TEST updated"
        # Toggle disabled — should disappear from public /faqs
        requests.put(f"{BASE_URL}/api/admin/faqs/{fid}", json={"enabled": False}, headers=h)
        pub = requests.get(f"{BASE_URL}/api/faqs").json()
        assert all(f["id"] != fid for f in pub)
        # Toggle enabled back
        requests.put(f"{BASE_URL}/api/admin/faqs/{fid}", json={"enabled": True}, headers=h)
        pub2 = requests.get(f"{BASE_URL}/api/faqs").json()
        assert any(f["id"] == fid for f in pub2)
        # Reorder
        r_re = requests.post(f"{BASE_URL}/api/admin/faqs/reorder",
                             json={"order": [{"id": fid, "order": 0}]}, headers=h)
        assert r_re.status_code == 200
        # Delete
        r_del = requests.delete(f"{BASE_URL}/api/admin/faqs/{fid}", headers=h)
        assert r_del.status_code == 200

    def test_admin_faq_invalid_category(self, admin_session):
        r = requests.post(f"{BASE_URL}/api/admin/faqs",
                          json={"category": "bogus", "question": "?", "answer": "!"},
                          headers=auth_headers(admin_session["token"]))
        assert r.status_code == 400


# ------------------- Admin Enquiries -------------------
class TestAdminEnquiries:
    def test_admin_list_and_update(self, admin_session):
        h = auth_headers(admin_session["token"])
        # Submit one first (public)
        marker = f"TEST_ENQ_{uuid.uuid4().hex[:8]}"
        requests.post(f"{BASE_URL}/api/enquiries", json={
            "name": marker, "mobile": "9111122222", "email": "e@e.com",
            "city": "Delhi", "user_type": "Customer", "requirement": "R", "message": "M"
        })
        # List
        r = requests.get(f"{BASE_URL}/api/admin/enquiries", headers=h)
        assert r.status_code == 200
        items = r.json()
        found = next((i for i in items if i["name"] == marker), None)
        assert found, "Enquiry did not appear in admin list"
        # Update status
        eid = found["id"]
        r2 = requests.put(f"{BASE_URL}/api/admin/enquiries/{eid}",
                          json={"status": "CONTACTED"}, headers=h)
        assert r2.status_code == 200
        # Verify persisted
        items2 = requests.get(f"{BASE_URL}/api/admin/enquiries", headers=h).json()
        updated = next(i for i in items2 if i["id"] == eid)
        assert updated["status"] == "CONTACTED"


# ------------------- RBAC -------------------
class TestNewFeatureRBAC:
    @pytest.fixture(scope="class")
    def customer_tok(self):
        tok, _ = create_session(roles=["customer"])
        return tok

    def test_customer_forbidden_admin_about(self, customer_tok):
        r = requests.get(f"{BASE_URL}/api/admin/content/about",
                         headers=auth_headers(customer_tok))
        assert r.status_code == 403

    def test_customer_forbidden_admin_contact_put(self, customer_tok):
        r = requests.put(f"{BASE_URL}/api/admin/content/contact",
                         json={"email": "x@x.com"}, headers=auth_headers(customer_tok))
        assert r.status_code == 403

    def test_customer_forbidden_admin_faqs(self, customer_tok):
        r = requests.get(f"{BASE_URL}/api/admin/faqs",
                         headers=auth_headers(customer_tok))
        assert r.status_code == 403

    def test_customer_forbidden_admin_enquiries(self, customer_tok):
        r = requests.get(f"{BASE_URL}/api/admin/enquiries",
                         headers=auth_headers(customer_tok))
        assert r.status_code == 403

    def test_unauth_admin_about(self):
        r = requests.get(f"{BASE_URL}/api/admin/content/about")
        assert r.status_code == 401

    def test_unauth_admin_faqs(self):
        r = requests.get(f"{BASE_URL}/api/admin/faqs")
        assert r.status_code == 401

    def test_unauth_admin_enquiries(self):
        r = requests.get(f"{BASE_URL}/api/admin/enquiries")
        assert r.status_code == 401


# ------------------- Regression -------------------
class TestRegression:
    def test_agencies(self):
        r = requests.get(f"{BASE_URL}/api/agencies")
        assert r.status_code == 200 and len(r.json()) >= 8

    def test_stats(self):
        r = requests.get(f"{BASE_URL}/api/stats")
        assert r.status_code == 200

    def test_admin_dashboard(self, admin_session):
        r = requests.get(f"{BASE_URL}/api/admin/dashboard",
                         headers=auth_headers(admin_session["token"]))
        assert r.status_code == 200
