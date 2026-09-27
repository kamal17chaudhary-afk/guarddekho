"""Regression: /auth/me, /auth/active-role, /auth/logout after AuthContext refactor."""
import requests
import pytest
from conftest import BASE_URL, auth_headers, create_session


class TestAuthRegression:
    def test_me_with_valid_bearer(self):
        tok, uid = create_session(roles=["admin", "customer"])
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=auth_headers(tok))
        assert r.status_code == 200
        d = r.json()
        assert d["user_id"] == uid
        assert "admin" in d["roles"] and "customer" in d["roles"]

    def test_active_role_success(self):
        tok, _ = create_session(roles=["admin", "customer"])
        r = requests.post(f"{BASE_URL}/api/auth/active-role", json={"role": "customer"},
                          headers=auth_headers(tok))
        assert r.status_code == 200
        # verify via /me
        me = requests.get(f"{BASE_URL}/api/auth/me", headers=auth_headers(tok)).json()
        assert me["active_role"] == "customer"

    def test_active_role_forbidden_role(self):
        tok, _ = create_session(roles=["customer"])
        r = requests.post(f"{BASE_URL}/api/auth/active-role", json={"role": "admin"},
                          headers=auth_headers(tok))
        assert r.status_code == 400

    def test_logout_invalidates_session(self):
        tok, _ = create_session(roles=["customer"])
        # confirm session valid
        assert requests.get(f"{BASE_URL}/api/auth/me", headers=auth_headers(tok)).status_code == 200
        # logout
        r = requests.post(f"{BASE_URL}/api/auth/logout", headers=auth_headers(tok))
        assert r.status_code == 200
        # subsequent /me must be 401
        r2 = requests.get(f"{BASE_URL}/api/auth/me", headers=auth_headers(tok))
        assert r2.status_code == 401


class TestProtectedRoutesRegression:
    def test_customer_dashboard_no_token(self):
        r = requests.get(f"{BASE_URL}/api/dashboard/customer")
        assert r.status_code == 401

    def test_customer_dashboard_valid(self):
        # Use demo customer for KPI structure
        import os
        from pymongo import MongoClient
        db = MongoClient(os.environ.get("MONGO_URL"))[os.environ.get("DB_NAME", "test_database")]
        u = db.users.find_one({"email": "demo.customer@guardx.in"})
        assert u
        tok, _ = create_session(existing_user_id=u["user_id"])
        r = requests.get(f"{BASE_URL}/api/dashboard/customer", headers=auth_headers(tok))
        assert r.status_code == 200
        d = r.json()
        # KPIs present
        assert "active_contracts" in d and "total_invoices" in d

    def test_admin_dashboard_forbidden_for_customer(self):
        tok, _ = create_session(roles=["customer"])
        r = requests.get(f"{BASE_URL}/api/admin/dashboard", headers=auth_headers(tok))
        assert r.status_code == 403

    def test_admin_dashboard_ok_for_admin(self):
        tok, _ = create_session(roles=["admin", "customer"])
        r = requests.get(f"{BASE_URL}/api/admin/dashboard", headers=auth_headers(tok))
        assert r.status_code == 200


class TestPublicSmoke:
    def test_stats(self):
        r = requests.get(f"{BASE_URL}/api/stats")
        assert r.status_code == 200 and r.json().get("total_agencies", 0) > 0

    def test_agencies(self):
        r = requests.get(f"{BASE_URL}/api/agencies")
        assert r.status_code == 200 and len(r.json()) > 0

    def test_pricing(self):
        r = requests.get(f"{BASE_URL}/api/pricing")
        assert r.status_code == 200 and "plans" in r.json()
