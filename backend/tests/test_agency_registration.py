"""Tests for new Agency Registration + Uploads + Docs + verified-badge gating."""
import io
import os
import uuid
import time
import requests
import pytest
from conftest import BASE_URL, create_session, auth_headers, _mongo


PNG_1x1 = bytes.fromhex(
    "89504E470D0A1A0A0000000D49484452000000010000000108060000001F15C4"
    "890000000A49444154789C6300010000000500010D0A2DB40000000049454E44AE426082"
)


# ---------------- File upload endpoints ----------------
class TestUploads:
    def setup_method(self):
        self.tok, self.uid = create_session(roles=["customer"])
        self.h = {"Authorization": f"Bearer {self.tok}"}

    def test_upload_png_ok(self):
        r = requests.post(f"{BASE_URL}/api/uploads",
                          files={"file": ("t.png", PNG_1x1, "image/png")},
                          headers=self.h, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["path"] and d["url"].startswith("/api/files/")
        assert d["content_type"].startswith("image/")
        # Serve the file
        r2 = requests.get(f"{BASE_URL}{d['url']}", timeout=30)
        assert r2.status_code == 200
        assert r2.headers.get("content-type", "").startswith("image/")
        assert r2.content == PNG_1x1

    def test_upload_rejects_bad_type(self):
        r = requests.post(f"{BASE_URL}/api/uploads",
                          files={"file": ("t.exe", b"MZ..", "application/octet-stream")},
                          headers=self.h, timeout=30)
        assert r.status_code == 400

    def test_upload_requires_auth(self):
        r = requests.post(f"{BASE_URL}/api/uploads",
                          files={"file": ("t.png", PNG_1x1, "image/png")}, timeout=30)
        assert r.status_code in (401, 403)


# ---------------- Agency registration ----------------
class TestAgencyRegistration:
    def setup_method(self):
        self.tok, self.uid = create_session(roles=["customer"])
        self.headers = auth_headers(self.tok)

    def _payload(self, name):
        return {
            "name": name,
            "owner_name": "TEST Owner",
            "contact_person": "TEST CP",
            "mobile": "9876543210",
            "email": "TEST_agency@example.com",
            "business_type": "Proprietorship",
            "registration_number": "REG-TEST-001",
            "pan": "ABCDE1234F",
            "gst_number": "22ABCDE1234F1Z5",
            "psara_number": "PSARA/TEST/001",
            "license_validity": "2027-12-31",
            "head_office": {"address": "1 Test St", "state": "Delhi", "city": "New Delhi",
                            "district": "Central", "pincode": "110001"},
            "service_locations": ["New Delhi"],
            "service_states": ["Delhi"],
            "service_cities": ["New Delhi"],
            "service_districts": ["Central"],
            "service_pincodes": ["110001"],
            "services": ["Society Security", "Corporate Security"],
            "male_guards": 20, "female_guards": 5, "supervisors": 3,
            "bouncers": 1, "armed_personnel": 0, "available_guards": 30,
            "price_per_guard_month": 18000,
            "description": "Test agency",
            "logo": "/api/files/foo/bar.png",
        }

    def test_register_creates_pending_unverified_and_grants_role(self):
        name = f"TEST_Agency_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{BASE_URL}/api/agencies", json=self._payload(name),
                          headers=self.headers, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["name"] == name
        assert d["verification_status"] == "PENDING"
        assert d["verified"] is False
        assert d["total_guards"] == 30  # available_guards
        assert d["owner_user_id"] == self.uid
        # Role granted
        me = requests.get(f"{BASE_URL}/api/auth/me", headers=self.headers, timeout=30).json()
        assert "agency" in me.get("roles", [])
        assert me.get("active_role") == "agency"
        # Mine profile accessible now
        prof = requests.get(f"{BASE_URL}/api/agencies/mine/profile", headers=self.headers, timeout=30)
        assert prof.status_code == 200
        assert prof.json()["id"] == d["id"]

    def test_register_total_guards_from_male_female_when_available_zero(self):
        p = self._payload(f"TEST_Agency_{uuid.uuid4().hex[:6]}")
        p["available_guards"] = 0
        p["male_guards"] = 7
        p["female_guards"] = 3
        r = requests.post(f"{BASE_URL}/api/agencies", json=p, headers=self.headers, timeout=30)
        assert r.status_code == 200
        assert r.json()["total_guards"] == 10

    def test_register_duplicate_returns_400(self):
        p = self._payload(f"TEST_Agency_{uuid.uuid4().hex[:6]}")
        r1 = requests.post(f"{BASE_URL}/api/agencies", json=p, headers=self.headers, timeout=30)
        assert r1.status_code == 200
        r2 = requests.post(f"{BASE_URL}/api/agencies", json=p, headers=self.headers, timeout=30)
        assert r2.status_code == 400

    def test_register_requires_auth(self):
        r = requests.post(f"{BASE_URL}/api/agencies", json=self._payload("TEST_x"), timeout=30)
        assert r.status_code in (401, 403)


# ---------------- Documents + verified gating + admin approval ----------------
class TestDocumentsAndVerificationFlow:
    def setup_method(self):
        self.tok, self.uid = create_session(roles=["customer"])
        self.h = auth_headers(self.tok)
        # register agency
        payload = {
            "name": f"TEST_AgencyDocs_{uuid.uuid4().hex[:6]}",
            "owner_name": "Owner", "mobile": "9000000000",
            "head_office": {"city": "Mumbai", "state": "Maharashtra", "pincode": "400001"},
            "services": ["Society Security"], "available_guards": 15,
        }
        r = requests.post(f"{BASE_URL}/api/agencies", json=payload, headers=self.h, timeout=30)
        assert r.status_code == 200, r.text
        self.agency_id = r.json()["id"]

    def test_document_upload_lists_and_soft_delete(self):
        # Upload real file first
        up = requests.post(f"{BASE_URL}/api/uploads",
                           files={"file": ("psara.png", PNG_1x1, "image/png")},
                           headers={"Authorization": f"Bearer {self.tok}"}, timeout=60)
        assert up.status_code == 200, up.text
        f = up.json()

        doc = {"doc_type": "PSARA_LICENSE", "file_url": f["url"], "file_path": f["path"],
               "original_filename": f["original_filename"]}
        r = requests.post(f"{BASE_URL}/api/agencies/documents", json=doc, headers=self.h, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "PENDING"
        assert d["file_url"] == f["url"]
        assert d["is_deleted"] is False

        # Agency now UNDER_REVIEW
        prof = requests.get(f"{BASE_URL}/api/agencies/mine/profile", headers=self.h).json()
        assert prof["verification_status"] == "UNDER_REVIEW"
        assert prof["verified"] is False  # still not verified

        # Listing
        lst = requests.get(f"{BASE_URL}/api/agencies/documents/mine", headers=self.h).json()
        assert any(x["id"] == d["id"] for x in lst)

        # Soft-delete
        r2 = requests.delete(f"{BASE_URL}/api/agencies/documents/{d['id']}", headers=self.h, timeout=30)
        assert r2.status_code == 200
        lst2 = requests.get(f"{BASE_URL}/api/agencies/documents/mine", headers=self.h).json()
        assert not any(x["id"] == d["id"] for x in lst2)

    def test_admin_approval_flips_verified(self):
        # admin session
        db = _mongo()
        au = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        assert au, "admin user must be seeded"
        atok, _ = create_session(existing_user_id=au["user_id"])
        ah = auth_headers(atok)

        # agency currently PENDING, verified False
        pre = requests.get(f"{BASE_URL}/api/agencies/{self.agency_id}").json()
        assert pre["verified"] is False

        r = requests.post(f"{BASE_URL}/api/admin/agencies/{self.agency_id}/verify",
                          json={"status": "VERIFIED"}, headers=ah, timeout=30)
        assert r.status_code == 200, r.text

        post = requests.get(f"{BASE_URL}/api/agencies/{self.agency_id}").json()
        assert post["verified"] is True
        assert post["verification_status"] == "VERIFIED"


# ---------------- RBAC / privacy ----------------
class TestRBAC:
    def test_mine_profile_requires_agency_role(self):
        tok, _ = create_session(roles=["customer"])
        r = requests.get(f"{BASE_URL}/api/agencies/mine/profile",
                         headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        assert r.status_code in (401, 403)

    def test_docs_endpoint_requires_agency_role(self):
        tok, _ = create_session(roles=["customer"])
        r = requests.get(f"{BASE_URL}/api/agencies/documents/mine",
                         headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        assert r.status_code in (401, 403)


# ---------------- Lead Management regression ----------------
class TestAdminLeadMgrRegression:
    def test_admin_leadmgr_leads_list(self):
        db = _mongo()
        au = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        assert au
        tok, _ = create_session(existing_user_id=au["user_id"])
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/leads",
                         headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_admin_leadmgr_stats(self):
        db = _mongo()
        au = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
        tok, _ = create_session(existing_user_id=au["user_id"])
        r = requests.get(f"{BASE_URL}/api/admin/leadmgr/stats",
                         headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        assert r.status_code == 200
