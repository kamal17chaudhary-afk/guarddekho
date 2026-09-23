import os
import sys
import subprocess
import time
import uuid
from datetime import datetime, timezone, timedelta

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://guard-connect-16.preview.emergentagent.com").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")


def _mongo():
    from pymongo import MongoClient
    return MongoClient(MONGO_URL)[DB_NAME]


def create_session(roles=None, email=None, existing_user_id=None):
    """Insert a user + session in Mongo and return (token, user_id)."""
    db = _mongo()
    if existing_user_id:
        user_id = existing_user_id
    else:
        user_id = f"user_test_{uuid.uuid4().hex[:10]}"
        db.users.insert_one({
            "user_id": user_id,
            "email": email or f"qa_{uuid.uuid4().hex[:6]}@guardx.in",
            "name": "QA User",
            "roles": roles or ["customer"],
            "active_role": (roles or ["customer"])[0],
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    tok = f"test_session_{uuid.uuid4().hex}"
    db.user_sessions.insert_one({
        "user_id": user_id,
        "session_token": tok,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return tok, user_id


@pytest.fixture(scope="session")
def base_url():
    return BASE_URL


@pytest.fixture(scope="session")
def demo_customer_session():
    db = _mongo()
    u = db.users.find_one({"email": "demo.customer@guardx.in"})
    assert u, "Seeded demo customer missing"
    tok, uid = create_session(existing_user_id=u["user_id"])
    return {"token": tok, "user_id": uid}


@pytest.fixture(scope="session")
def fresh_customer_session():
    tok, uid = create_session(roles=["customer"])
    return {"token": tok, "user_id": uid}


@pytest.fixture(scope="session")
def fresh_agency_session():
    tok, uid = create_session(roles=["customer"])  # agency role added by POST /api/agencies
    return {"token": tok, "user_id": uid}


@pytest.fixture(scope="session")
def admin_session():
    db = _mongo()
    u = db.users.find_one({"email": os.environ.get("ADMIN_EMAIL", "kamal.17chaudhary@gmail.com")})
    if u:
        tok, uid = create_session(existing_user_id=u["user_id"])
    else:
        tok, uid = create_session(roles=["admin", "customer"], email="kamal.17chaudhary@gmail.com")
    return {"token": tok, "user_id": uid}


def auth_headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
