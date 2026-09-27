"""Tests for the new email/password auth (register, login, logout, /me, admin seeding, security)."""
import os
import uuid
import requests
import pytest
from pymongo import MongoClient

BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://guard-connect-16.preview.emergentagent.com").rstrip("/")
API = f"{BASE}/api"
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")
ADMIN_EMAIL = "kamal.17chaudhary@gmail.com"
ADMIN_PASSWORD = "GuardDekho@2026"


def _db():
    return MongoClient(MONGO_URL)[DB_NAME]


def _uniq_email():
    return f"test_{uuid.uuid4().hex[:10]}@guardx.test"


@pytest.fixture(scope="module")
def cleanup_emails():
    created = []
    yield created
    db = _db()
    if created:
        db.users.delete_many({"email": {"$in": created}})


# ---------------- Register ----------------
class TestRegister:
    def test_register_success_sets_cookie_and_returns_user_without_hash(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        r = requests.post(f"{API}/auth/register", json={"name": "Test User", "email": email, "password": "secret123"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["email"] == email
        assert data["name"] == "Test User"
        assert "customer" in data["roles"]
        assert "password_hash" not in data
        assert "session_token" in r.cookies, f"Cookie missing: {r.cookies}"
        # Verify hash persisted in DB starts with $2b$
        u = _db().users.find_one({"email": email})
        assert u and u.get("password_hash", "").startswith("$2b$"), "bcrypt hash not saved"

    def test_register_duplicate_email_400(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        r1 = requests.post(f"{API}/auth/register", json={"name": "A", "email": email, "password": "secret123"})
        assert r1.status_code == 200
        r2 = requests.post(f"{API}/auth/register", json={"name": "A", "email": email, "password": "secret123"})
        assert r2.status_code == 400

    def test_register_short_password_400(self):
        r = requests.post(f"{API}/auth/register", json={"name": "A", "email": _uniq_email(), "password": "abc"})
        assert r.status_code == 400

    def test_register_invalid_email_400(self):
        r = requests.post(f"{API}/auth/register", json={"name": "A", "email": "not-an-email", "password": "secret123"})
        assert r.status_code == 400


# ---------------- Login ----------------
class TestLogin:
    def test_login_success(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        pw = "secret123"
        requests.post(f"{API}/auth/register", json={"name": "L", "email": email, "password": pw})
        r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 200
        data = r.json()
        assert data["email"] == email
        assert "password_hash" not in data
        assert "session_token" in r.cookies

    def test_login_wrong_password_401(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        requests.post(f"{API}/auth/register", json={"name": "L", "email": email, "password": "secret123"})
        r = requests.post(f"{API}/auth/login", json={"email": email, "password": "WRONGpass"})
        assert r.status_code == 401

    def test_login_unknown_email_401(self):
        r = requests.post(f"{API}/auth/login", json={"email": _uniq_email(), "password": "whatever123"})
        assert r.status_code == 401

    def test_google_only_user_cannot_password_login(self):
        # Create a user via mongo w/ NO password_hash (simulates Google-only)
        db = _db()
        email = _uniq_email()
        uid_val = f"user_google_{uuid.uuid4().hex[:8]}"
        db.users.insert_one({
            "user_id": uid_val, "email": email, "name": "G", "roles": ["customer"],
            "active_role": "customer",
        })
        try:
            r = requests.post(f"{API}/auth/login", json={"email": email, "password": "anything123"})
            assert r.status_code == 401
        finally:
            db.users.delete_one({"email": email})


# ---------------- /me + cookie + bearer + logout ----------------
class TestSession:
    def test_cookie_and_bearer_both_work_and_logout(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        s = requests.Session()
        r = s.post(f"{API}/auth/register", json={"name": "S", "email": email, "password": "secret123"})
        assert r.status_code == 200
        token = s.cookies.get("session_token")
        assert token

        # Cookie-based /me
        r_me = s.get(f"{API}/auth/me")
        assert r_me.status_code == 200
        assert r_me.json()["email"] == email
        assert "password_hash" not in r_me.json()

        # Bearer-based /me (fresh session, no cookie)
        r_bearer = requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r_bearer.status_code == 200
        assert r_bearer.json()["email"] == email

        # Logout
        r_out = s.post(f"{API}/auth/logout")
        assert r_out.status_code == 200
        # Subsequent /me with same token 401
        r_after = requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r_after.status_code == 401


# ---------------- Admin seeding + regression ----------------
class TestAdminAndRegression:
    def test_admin_login_has_admin_role(self):
        r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        assert r.status_code == 200, r.text
        data = r.json()
        assert "admin" in data["roles"]
        assert "customer" in data["roles"]
        assert "password_hash" not in data
        token = r.cookies.get("session_token")
        assert token
        # admin-only endpoint
        r_admin = requests.get(f"{API}/admin/requirements", headers={"Authorization": f"Bearer {token}"})
        assert r_admin.status_code == 200

    def test_customer_forbidden_on_admin_route(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        r = requests.post(f"{API}/auth/register", json={"name": "C", "email": email, "password": "secret123"})
        token = r.cookies.get("session_token")
        r_admin = requests.get(f"{API}/admin/requirements", headers={"Authorization": f"Bearer {token}"})
        assert r_admin.status_code == 403

    def test_customer_dashboard_requires_auth(self):
        r = requests.get(f"{API}/dashboard/customer")
        assert r.status_code == 401

    def test_customer_dashboard_with_valid_session(self, cleanup_emails):
        email = _uniq_email(); cleanup_emails.append(email)
        r = requests.post(f"{API}/auth/register", json={"name": "C", "email": email, "password": "secret123"})
        token = r.cookies.get("session_token")
        r_dash = requests.get(f"{API}/dashboard/customer", headers={"Authorization": f"Bearer {token}"})
        assert r_dash.status_code == 200

    def test_google_session_endpoint_exists(self):
        # Should exist but return 400/401 without session_id (regression)
        r = requests.post(f"{API}/auth/session", json={})
        assert r.status_code in (400, 401, 422)
