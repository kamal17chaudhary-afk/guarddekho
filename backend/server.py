import os
import re
import uuid
import asyncio
import logging
import secrets
import bcrypt
from typing import List, Optional
from datetime import datetime, timezone, timedelta

import httpx
from fastapi import FastAPI, APIRouter, Request, Response, HTTPException, Depends, Cookie, Header, UploadFile, File, Form, Query
from starlette.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pymongo import ReturnDocument

from db import db, now_iso, now_dt, ADMIN_EMAIL
from ai import rank_agencies, llm_recommendation, DEFAULT_WEIGHTS
import seed as seed_module
from email_service import (send_enquiry_alert, send_lead_forward_email,
                           send_agency_registration_admin_alert,
                           send_agency_registration_confirmation)
import storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("guarddekho")

app = FastAPI(title="GuardDekho API")
api = APIRouter(prefix="/api")

EMERGENT_SESSION_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _mask_phone(v) -> str:
    v = str(v or "")
    digits = "".join(ch for ch in v if ch.isdigit())
    if len(digits) <= 4:
        return "•••••••"
    return digits[:2] + "•" * (len(digits) - 4) + digits[-2:]


def _mask_email(v) -> str:
    v = str(v or "")
    if "@" not in v:
        return "•••••@•••••"
    name, dom = v.split("@", 1)
    masked = (name[0] + "•" * max(2, len(name) - 1)) if name else "•••"
    return f"{masked}@{dom}"


REPORT_FLAG_THRESHOLD = 3


async def _open_report_counts(agency_ids=None) -> dict:
    match = {"status": "OPEN"}
    if agency_ids is not None:
        match["agency_id"] = {"$in": agency_ids}
    pipeline = [{"$match": match}, {"$group": {"_id": "$agency_id", "c": {"$sum": 1}}}]
    return {d["_id"]: d["c"] for d in await db.reports.aggregate(pipeline).to_list(None)}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


async def create_session(user_id: str, response: Response) -> str:
    token = secrets.token_urlsafe(32)
    expires = now_dt() + timedelta(days=7)
    await db.user_sessions.insert_one({
        "user_id": user_id, "session_token": token,
        "expires_at": expires.isoformat(), "created_at": now_iso(),
    })
    response.set_cookie(key="session_token", value=token, httponly=True,
                        secure=True, samesite="none", path="/", max_age=7 * 24 * 3600)
    return token


# ----------------------------- Auth helpers -----------------------------
async def get_current_user(session_token: Optional[str] = Cookie(None),
                           authorization: Optional[str] = Header(None)):
    token = session_token
    if not token and authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    sess = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not sess:
        raise HTTPException(status_code=401, detail="Invalid session")
    expires_at = sess["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Session expired")
    # Sliding refresh: keep active users signed in (throttled to ~once/day).
    if expires_at - datetime.now(timezone.utc) < timedelta(days=6):
        new_expiry = now_dt() + timedelta(days=7)
        await db.user_sessions.update_one(
            {"session_token": token}, {"$set": {"expires_at": new_expiry.isoformat()}})
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_roles(*roles):
    async def dep(user: dict = Depends(get_current_user)):
        if not any(r in user.get("roles", []) for r in roles):
            raise HTTPException(status_code=403, detail="Forbidden: insufficient role")
        return user
    return dep


# admin OR lead_manager may access lead-management operations
async def require_lead_access(user: dict = Depends(get_current_user)):
    if not any(r in user.get("roles", []) for r in ("admin", "lead_manager")):
        raise HTTPException(status_code=403, detail="Forbidden: lead management access required")
    return user


LEAD_STATUSES = ["New", "Under Review", "Unassigned", "Forwarded", "Viewed", "Interested",
                 "Accepted", "Customer Contacted", "Converted", "Rejected", "Closed", "Lost"]

# agency response -> lead pipeline status
RESPONSE_STATUS_MAP = {"ACCEPTED": "Accepted", "INTERESTED": "Interested",
                       "CONTACTED": "Customer Contacted", "REJECTED": "Rejected",
                       "NOT_AVAILABLE": "Forwarded"}


async def next_lead_no() -> str:
    year = datetime.now(timezone.utc).year
    doc = await db.counters.find_one_and_update(
        {"id": "lead_no"}, {"$inc": {"seq": 1}},
        upsert=True, return_document=ReturnDocument.AFTER)
    return f"GD-{year}-{doc['seq']:06d}"


async def lead_activity(lead_id: str, actor: str, actor_name: str, action: str, meta: dict = None):
    await db.lead_activities.insert_one({
        "id": uid("lac"), "lead_id": lead_id, "actor": actor, "actor_name": actor_name or "",
        "action": action, "meta": meta or {}, "timestamp": now_iso(),
    })


async def notify_admins(ntype: str, title: str, message: str):
    admins = await db.users.find({"roles": "admin"}, {"_id": 0, "user_id": 1}).to_list(50)
    for a in admins:
        await notify(a["user_id"], ntype, title, message)


def _lead_view_for_agency(req: dict, share_mode: str) -> dict:
    """Return the requirement as an agency should see it. Basic mode hides the phone
    number only (name/email/details visible); Full mode reveals the phone too."""
    r = dict(req)
    if share_mode == "full":
        r["contact_unlocked"] = True
    else:
        r["mobile"] = _mask_phone(r.get("mobile"))
        r["contact_unlocked"] = False
    return r


async def get_my_agency(user: dict):
    return await db.agencies.find_one({"owner_user_id": user["user_id"]}, {"_id": 0})


async def notify(user_id: str, ntype: str, title: str, message: str):
    await db.notifications.insert_one({
        "id": uid("ntf"), "user_id": user_id, "type": ntype, "title": title,
        "message": message, "read": False, "created_at": now_iso(),
    })


async def audit(user_id: str, action: str, entity: str, meta: dict = None):
    await db.audit_logs.insert_one({
        "id": uid("aud"), "user_id": user_id, "action": action, "entity": entity,
        "meta": meta or {}, "timestamp": now_iso(),
    })


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s or "agency"


def listing_eligibility(ag: dict):
    """Composite public-visibility rule. Returns (is_listed, reasons, state_label)."""
    reasons = []
    if ag.get("listing_enabled", True) is False:
        reasons.append("Listing turned off by admin")
    if ag.get("suspended"):
        reasons.append("Agency suspended")
    if ag.get("verification_status") != "VERIFIED":
        reasons.append("Verification pending")
    if (ag.get("subscription_status") or "ACTIVE") == "EXPIRED":
        reasons.append("Package expired")
    is_listed = len(reasons) == 0
    if is_listed:
        state = "Featured" if ag.get("featured") else "Active"
    elif ag.get("suspended"):
        state = "Suspended"
    elif ag.get("listing_enabled", True) is False:
        state = "Hidden"
    elif ag.get("verification_status") in (None, "", "PENDING", "UNDER_REVIEW"):
        state = "Pending Verification"
    elif ag.get("verification_status") == "REJECTED":
        state = "Rejected"
    elif (ag.get("subscription_status") or "ACTIVE") == "EXPIRED":
        state = "Expired"
    else:
        state = "Draft"
    return is_listed, reasons, state


# ----------------------------- Auth routes -----------------------------
@api.post("/auth/session")
async def process_session(request: Request, response: Response):
    body = await request.json()
    session_id = body.get("session_id")
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id required")
    async with httpx.AsyncClient() as hc:
        r = await hc.get(EMERGENT_SESSION_URL, headers={"X-Session-ID": session_id})
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid session_id")
    data = r.json()
    email = data["email"]
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        roles = existing.get("roles", ["customer"])
        upd = {"name": data.get("name"), "picture": data.get("picture")}
        if email == ADMIN_EMAIL and "admin" not in roles:
            roles.append("admin")
            upd["active_role"] = "admin"   # granting admin must also switch the active portal, or the UI keeps showing /dashboard
        upd["roles"] = roles
        await db.users.update_one({"user_id": user_id}, {"$set": upd})
    else:
        user_id = uid("user")
        roles = ["admin", "customer"] if email == ADMIN_EMAIL else ["customer"]
        await db.users.insert_one({
            "user_id": user_id, "email": email, "name": data.get("name"),
            "picture": data.get("picture"), "roles": roles, "active_role": roles[0],
            "phone": None, "created_at": now_iso(),
        })
    session_token = data["session_token"]
    expires = now_dt() + timedelta(days=7)
    await db.user_sessions.insert_one({
        "user_id": user_id, "session_token": session_token,
        "expires_at": expires.isoformat(), "created_at": now_iso(),
    })
    response.set_cookie(key="session_token", value=session_token, httponly=True,
                        secure=True, samesite="none", path="/", max_age=7 * 24 * 3600)
    return await db.users.find_one({"user_id": user_id}, {"_id": 0})


@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    if "agency" in user.get("roles", []):
        user["agency"] = await get_my_agency(user)
    return user


@api.post("/auth/logout")
async def logout(response: Response, session_token: Optional[str] = Cookie(None),
                 authorization: Optional[str] = Header(None)):
    token = session_token or (authorization.split(" ", 1)[1] if authorization and authorization.startswith("Bearer ") else None)
    if token:
        await db.user_sessions.delete_many({"session_token": token})
    response.delete_cookie("session_token", path="/")
    return {"ok": True}


@api.post("/auth/active-role")
async def set_active_role(request: Request, user: dict = Depends(get_current_user)):
    body = await request.json()
    role = body.get("role")
    if role not in user.get("roles", []):
        raise HTTPException(status_code=400, detail="Role not assigned to user")
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"active_role": role}})
    return {"ok": True, "active_role": role}


class RegisterIn(BaseModel):
    name: str
    email: str
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


@api.post("/auth/register")
async def register(body: RegisterIn, response: Response):
    email = body.email.lower().strip()
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="An account with this email already exists. Please log in.")
    user_id = uid("user")
    roles = ["admin", "customer"] if email == ADMIN_EMAIL else ["customer"]
    await db.users.insert_one({
        "user_id": user_id, "email": email, "name": body.name.strip() or email.split("@")[0],
        "picture": None, "roles": roles, "active_role": roles[0], "phone": None,
        "password_hash": hash_password(body.password), "created_at": now_iso(),
    })
    await create_session(user_id, response)
    user = await db.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
    return user


@api.post("/auth/login")
async def login(body: LoginIn, response: Response):
    email = body.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not user.get("password_hash") or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    await create_session(user["user_id"], response)
    if email == ADMIN_EMAIL and "admin" not in user.get("roles", []):
        await db.users.update_one({"user_id": user["user_id"]}, {"$addToSet": {"roles": "admin"}, "$set": {"active_role": "admin"}})
    return await db.users.find_one({"user_id": user["user_id"]}, {"_id": 0, "password_hash": 0})


# ----------------------------- Public routes -----------------------------
@api.get("/services")
async def services():
    return seed_module.SERVICE_CATEGORIES


@api.get("/cities")
async def cities():
    return seed_module.CITIES


@api.get("/stats")
async def stats():
    verified = await db.agencies.count_documents({"verified": True})
    total_ag = await db.agencies.count_documents({})
    guards = await db.guards.count_documents({})
    contracts = await db.contracts.count_documents({})
    reviews = await db.reviews.count_documents({})
    cities_covered = len(await db.agencies.distinct("head_office.city"))
    return {
        "verified_agencies": verified, "total_agencies": total_ag,
        "security_professionals": guards, "contracts_facilitated": contracts,
        "customer_reviews": reviews, "cities_covered": cities_covered,
    }


@api.get("/agencies")
async def list_agencies(city: Optional[str] = None, pincode: Optional[str] = None,
                        category: Optional[str] = None, verified: Optional[bool] = None,
                        min_rating: Optional[float] = None, q: Optional[str] = None,
                        sort: Optional[str] = "rating"):
    query = {}
    if verified is not None:
        query["verified"] = verified
    if min_rating:
        query["rating"] = {"$gte": min_rating}
    if category:
        query["services"] = {"$elemMatch": {"$regex": re.escape(category.strip()), "$options": "i"}}
    if q:
        query["name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    ags = await db.agencies.find(query, {"_id": 0}).to_list(500)
    if city:
        cl = city.lower().strip()
        ags = [a for a in ags if cl in (a.get("head_office", {}).get("city", "").lower())
               or any(cl in s.lower() for s in a.get("service_locations", []))]
    if pincode:
        ags = [a for a in ags if str(pincode) in [str(p) for p in a.get("service_pincodes", [])]]
    # Public marketplace shows only agencies eligible under the composite listing rules.
    ags = [a for a in ags if listing_eligibility(a)[0]]
    if sort == "rating":
        ags.sort(key=lambda a: a.get("rating", 0), reverse=True)
        ags.sort(key=lambda a: (not a.get("featured", False)))
    elif sort == "experience":
        ags.sort(key=lambda a: a.get("years_experience", 0), reverse=True)
    elif sort == "price":
        ags.sort(key=lambda a: a.get("price_per_guard_month", 999999))
    counts = await _open_report_counts([a["id"] for a in ags])
    for a in ags:
        a["under_review"] = counts.get(a["id"], 0) >= REPORT_FLAG_THRESHOLD
    return ags


@api.get("/agencies/{agency_id}")
async def agency_detail(agency_id: str):
    ag = await db.agencies.find_one({"$or": [{"id": agency_id}, {"slug": agency_id}]}, {"_id": 0})
    if not ag:
        raise HTTPException(status_code=404, detail="Agency not found")
    ag["reviews"] = await db.reviews.find({"agency_id": ag["id"], "verified": True}, {"_id": 0}).sort("created_at", -1).to_list(50)
    open_reports = await db.reports.count_documents({"agency_id": ag["id"], "status": "OPEN"})
    ag["under_review"] = open_reports >= REPORT_FLAG_THRESHOLD
    is_listed, reasons, state = listing_eligibility(ag)
    ag["is_listed"] = is_listed
    ag["listing_state"] = state
    return ag


# ----------------------------- Requirements (customer) -----------------------------
class RequirementIn(BaseModel):
    customer_name: str
    company_name: Optional[str] = ""
    mobile: str
    email: Optional[str] = ""
    location: str
    pincode: Optional[str] = ""
    property_type: Optional[str] = ""
    security_requirement: str
    num_guards: int = 1
    gender_pref: Optional[str] = "Any"
    armed: Optional[str] = "Unarmed"
    shift_duration: Optional[int] = 12
    num_shifts: Optional[int] = 1
    supervisor_required: Optional[bool] = False
    cctv_required: Optional[bool] = False
    patrolling_required: Optional[bool] = False
    contract_duration_months: Optional[int] = 12
    start_date: Optional[str] = ""
    budget_range: Optional[str] = ""
    special_instructions: Optional[str] = ""


@api.post("/requirements")
async def create_requirement(body: RequirementIn, user: dict = Depends(get_current_user)):
    doc = body.model_dump()
    lead_no = await next_lead_no()
    doc.update({"id": uid("req"), "customer_user_id": user["user_id"],
                "status": "OPEN", "lead_no": lead_no, "lead_status": "New",
                "lead_source": "Website", "assigned_admin_id": None, "created_at": now_iso()})
    await db.requirements.insert_one(doc)
    await audit(user["user_id"], "create", "requirement", {"id": doc["id"]})
    await lead_activity(doc["id"], "customer", doc.get("customer_name") or user.get("name"), "Lead received")
    await notify_admins("lead", "New lead received",
                        f"{lead_no}: {doc['num_guards']} guards in {doc['location']} — {doc['security_requirement']}")
    ags = await db.agencies.find({}, {"_id": 0}).to_list(500)
    for a in rank_agencies(ags, doc, DEFAULT_WEIGHTS)[:8]:
        if a.get("match_score", 0) > 20:
            await notify(a["owner_user_id"], "lead", "New security lead",
                         f"{doc['num_guards']} guards in {doc['location']} — {doc['security_requirement']}")
    doc.pop("_id", None)
    return doc


@api.get("/requirements/mine")
async def my_requirements(user: dict = Depends(get_current_user)):
    return await db.requirements.find({"customer_user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/requirements/{req_id}")
async def get_requirement(req_id: str, user: dict = Depends(get_current_user)):
    r = await db.requirements.find_one({"id": req_id}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Not found")
    is_owner = r.get("customer_user_id") == user["user_id"]
    is_admin = "admin" in user.get("roles", [])
    if is_owner or is_admin:
        r["contact_unlocked"] = True
        return r
    # Any other viewer (e.g. an agency) only sees contact after they've quoted
    ag = await get_my_agency(user)
    unlocked = bool(ag) and await db.quotes.find_one(
        {"requirement_id": req_id, "agency_id": ag["id"]}, {"_id": 0}) is not None
    r["contact_unlocked"] = unlocked
    if not unlocked:
        r["mobile"] = _mask_phone(r.get("mobile"))
        r["email"] = _mask_email(r.get("email"))
    return r


@api.get("/requirements/{req_id}/quotes")
async def requirement_quotes(req_id: str, user: dict = Depends(get_current_user)):
    return await db.quotes.find({"requirement_id": req_id}, {"_id": 0}).sort("price_per_guard_month", 1).to_list(100)


@api.post("/requirements/{req_id}/match")
async def match_requirement(req_id: str, user: dict = Depends(get_current_user)):
    req = await db.requirements.find_one({"id": req_id}, {"_id": 0})
    if not req:
        raise HTTPException(status_code=404, detail="Requirement not found")
    cfg = await db.config.find_one({"id": "platform"}, {"_id": 0}) or {}
    weights = cfg.get("match_weights", DEFAULT_WEIGHTS)
    ags = await db.agencies.find({}, {"_id": 0}).to_list(500)
    ranked = rank_agencies(ags, req, weights)[:6]
    summary = await llm_recommendation(req, ranked)
    return {"recommended": ranked, "ai_summary": summary, "weights": weights}


# ----------------------------- Quotes (agency) -----------------------------
class QuoteIn(BaseModel):
    requirement_id: str
    price_per_guard_month: float
    supervisor_included: bool = False
    technology_included: Optional[str] = ""
    replacement_sla_hours: int = 24
    contract_terms: Optional[str] = ""
    message: Optional[str] = ""


@api.post("/quotes")
async def submit_quote(body: QuoteIn, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=400, detail="Create an agency profile first")
    req = await db.requirements.find_one({"id": body.requirement_id}, {"_id": 0})
    if not req:
        raise HTTPException(status_code=404, detail="Requirement not found")
    doc = body.model_dump()
    total = body.price_per_guard_month * (req.get("num_guards") or 1)
    doc.update({"id": uid("qt"), "agency_id": ag["id"], "agency_name": ag["name"],
                "agency_rating": ag.get("rating"), "agency_verified": ag.get("verified"),
                "agency_experience": ag.get("years_experience"), "available_manpower": ag.get("total_guards"),
                "total_monthly": total, "status": "SUBMITTED", "created_at": now_iso()})
    await db.quotes.insert_one(doc)
    await db.requirements.update_one({"id": body.requirement_id}, {"$set": {"status": "QUOTED"}})
    await notify(req["customer_user_id"], "quote", "New quotation received",
                 f"{ag['name']} quoted Rs {body.price_per_guard_month:,.0f}/guard/month")
    await audit(user["user_id"], "create", "quote", {"id": doc["id"]})
    doc.pop("_id", None)
    return doc


@api.get("/quotes/mine")
async def my_quotes(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    return await db.quotes.find({"agency_id": ag["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.post("/quotes/{quote_id}/accept")
async def accept_quote(quote_id: str, user: dict = Depends(get_current_user)):
    quote = await db.quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    req = await db.requirements.find_one({"id": quote["requirement_id"]}, {"_id": 0})
    if req["customer_user_id"] != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your requirement")
    ag = await db.agencies.find_one({"id": quote["agency_id"]}, {"_id": 0})
    start = req.get("start_date") or now_iso()[:10]
    contract = {
        "id": uid("ctr"), "requirement_id": req["id"], "quote_id": quote_id,
        "customer_user_id": user["user_id"], "customer_name": req["customer_name"],
        "agency_id": ag["id"], "agency_name": ag["name"],
        "service_location": req["location"], "num_guards": req["num_guards"],
        "shift_timing": f"{req.get('shift_duration',12)} hours x {req.get('num_shifts',1)} shift(s)",
        "monthly_charges": quote["total_monthly"], "price_per_guard_month": quote["price_per_guard_month"],
        "contract_duration_months": req.get("contract_duration_months", 12),
        "replacement_terms": f"Replacement within {quote.get('replacement_sla_hours',24)} hours",
        "attendance_terms": "Daily digital attendance via QR/GPS check-in.",
        "sla": "99% guard availability; escalation within 2 hours.",
        "payment_terms": "Monthly invoice, payable within 15 days.",
        "termination_terms": "30 days written notice by either party.",
        "status": "PENDING_ACCEPTANCE", "customer_accepted": False, "agency_accepted": False,
        "start_date": start, "created_at": now_iso(),
    }
    await db.contracts.insert_one(contract)
    await db.quotes.update_one({"id": quote_id}, {"$set": {"status": "ACCEPTED"}})
    await db.quotes.update_many({"requirement_id": req["id"], "id": {"$ne": quote_id}}, {"$set": {"status": "REJECTED"}})
    await db.requirements.update_one({"id": req["id"]}, {"$set": {"status": "CONTRACTED"}})
    await notify(ag["owner_user_id"], "quote_accepted", "Quotation accepted!",
                 f"{req['customer_name']} accepted your quote. A contract is pending your acceptance.")
    await audit(user["user_id"], "accept", "quote", {"id": quote_id, "contract": contract["id"]})
    contract.pop("_id", None)
    return contract


# ----------------------------- Contracts -----------------------------
@api.get("/contracts/mine")
async def customer_contracts(user: dict = Depends(get_current_user)):
    return await db.contracts.find({"customer_user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/contracts/agency")
async def agency_contracts(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    return await db.contracts.find({"agency_id": ag["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/contracts/{cid}")
async def contract_detail(cid: str, user: dict = Depends(get_current_user)):
    c = await db.contracts.find_one({"id": cid}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Not found")
    return c


@api.post("/contracts/{cid}/accept")
async def contract_accept(cid: str, user: dict = Depends(get_current_user)):
    c = await db.contracts.find_one({"id": cid}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Not found")
    ag = await get_my_agency(user) if "agency" in user.get("roles", []) else None
    update = {}
    if c["customer_user_id"] == user["user_id"]:
        update["customer_accepted"] = True
    if ag and ag["id"] == c["agency_id"]:
        update["agency_accepted"] = True
    if not update:
        raise HTTPException(status_code=403, detail="Not a party to this contract")
    await db.contracts.update_one({"id": cid}, {"$set": update})
    c = await db.contracts.find_one({"id": cid}, {"_id": 0})
    if c["customer_accepted"] and c["agency_accepted"] and c["status"] == "PENDING_ACCEPTANCE":
        await db.contracts.update_one({"id": cid}, {"$set": {"status": "ACTIVE"}})
        c["status"] = "ACTIVE"
        await db.agencies.update_one({"id": c["agency_id"]}, {"$inc": {"contracts_completed": 1}})
        await _create_invoice(c)
    return c


async def _create_invoice(contract: dict):
    amount = contract["monthly_charges"]
    tax = round(amount * 0.18, 2)
    inv = {
        "id": uid("inv"), "invoice_no": f"GX-{uuid.uuid4().hex[:6].upper()}",
        "contract_id": contract["id"], "customer_user_id": contract["customer_user_id"],
        "agency_id": contract["agency_id"], "agency_name": contract["agency_name"],
        "customer_name": contract["customer_name"],
        "amount": amount, "tax": tax, "total": round(amount + tax, 2),
        "status": "PENDING", "issued_date": now_iso()[:10],
        "due_date": (now_dt() + timedelta(days=15)).isoformat()[:10],
        "paid_date": None, "created_at": now_iso(),
    }
    await db.invoices.insert_one(inv)
    await notify(contract["customer_user_id"], "invoice", "New invoice",
                 f"Invoice {inv['invoice_no']} for Rs {inv['total']:,.0f} is due.")
    inv.pop("_id", None)
    return inv


# ----------------------------- Guards -----------------------------
class GuardIn(BaseModel):
    name: str
    photo: Optional[str] = ""
    id_verified: bool = False
    training_status: Optional[str] = "Pending"
    joining_date: Optional[str] = ""
    experience_years: Optional[int] = 0
    gender: Optional[str] = "Male"
    armed: Optional[bool] = False
    assigned_location: Optional[str] = ""
    shift: Optional[str] = ""
    status: Optional[str] = "ACTIVE"


@api.get("/guards")
async def list_guards(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    return await db.guards.find({"agency_id": ag["id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)


@api.post("/guards")
async def add_guard(body: GuardIn, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=400, detail="Create agency profile first")
    doc = body.model_dump()
    doc.update({"id": uid("grd"), "agency_id": ag["id"], "created_at": now_iso()})
    await db.guards.insert_one(doc)
    await db.agencies.update_one({"id": ag["id"]}, {"$inc": {"total_guards": 1}})
    doc.pop("_id", None)
    return doc


@api.put("/guards/{gid}")
async def update_guard(gid: str, body: GuardIn, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    await db.guards.update_one({"id": gid, "agency_id": ag["id"]}, {"$set": body.model_dump()})
    return await db.guards.find_one({"id": gid}, {"_id": 0})


# ----------------------------- Attendance -----------------------------
@api.get("/attendance/contract/{cid}")
async def attendance_for_contract(cid: str, user: dict = Depends(get_current_user)):
    return await db.attendance.find({"contract_id": cid}, {"_id": 0}).sort("date", -1).to_list(500)


class AttendanceIn(BaseModel):
    contract_id: str
    guard_id: str
    guard_name: str
    date: str
    status: str = "PRESENT"
    method: Optional[str] = "QR Code"
    check_in: Optional[str] = ""
    check_out: Optional[str] = ""


@api.post("/attendance")
async def mark_attendance(body: AttendanceIn, user: dict = Depends(require_roles("agency"))):
    doc = body.model_dump()
    doc.update({"id": uid("att"), "created_at": now_iso()})
    await db.attendance.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ----------------------------- Incidents -----------------------------
class IncidentIn(BaseModel):
    contract_id: Optional[str] = ""
    category: str
    description: str
    location: str
    incident_datetime: Optional[str] = ""
    guard_name: Optional[str] = ""
    supervisor: Optional[str] = ""
    photos: List[str] = []


@api.post("/incidents")
async def report_incident(body: IncidentIn, user: dict = Depends(get_current_user)):
    doc = body.model_dump()
    doc.update({"id": uid("inc"), "customer_user_id": user["user_id"], "status": "OPEN", "created_at": now_iso()})
    await db.incidents.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.get("/incidents/mine")
async def my_incidents(user: dict = Depends(get_current_user)):
    return await db.incidents.find({"customer_user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


# ----------------------------- Emergency Replacement -----------------------------
class ReplacementIn(BaseModel):
    contract_id: Optional[str] = ""
    location: str
    guard_required: int = 1
    shift: str
    reason: str
    required_by: Optional[str] = ""


@api.post("/replacements")
async def request_replacement(body: ReplacementIn, user: dict = Depends(get_current_user)):
    doc = body.model_dump()
    doc.update({"id": uid("rep"), "customer_user_id": user["user_id"], "status": "DISPATCHING",
                "eta_minutes": 45, "created_at": now_iso()})
    await db.replacements.insert_one(doc)
    if body.contract_id:
        c = await db.contracts.find_one({"id": body.contract_id}, {"_id": 0})
        if c:
            ag = await db.agencies.find_one({"id": c["agency_id"]}, {"_id": 0})
            if ag:
                await notify(ag["owner_user_id"], "replacement", "Emergency replacement requested",
                             f"{body.guard_required} guard(s) needed at {body.location} — {body.reason}")
    doc.pop("_id", None)
    return doc


@api.get("/replacements/mine")
async def my_replacements(user: dict = Depends(get_current_user)):
    return await db.replacements.find({"customer_user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/replacements/agency")
async def agency_replacements(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    contracts = await db.contracts.find({"agency_id": ag["id"]}, {"_id": 0}).to_list(500)
    cids = [c["id"] for c in contracts]
    return await db.replacements.find({"contract_id": {"$in": cids}}, {"_id": 0}).sort("created_at", -1).to_list(200)


# ----------------------------- Invoices & Payments -----------------------------
@api.get("/invoices/mine")
async def customer_invoices(user: dict = Depends(get_current_user)):
    return await db.invoices.find({"customer_user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


@api.get("/invoices/agency")
async def agency_invoices(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    return await db.invoices.find({"agency_id": ag["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)


class InvoiceIn(BaseModel):
    contract_id: str


@api.post("/invoices")
async def raise_invoice(body: InvoiceIn, user: dict = Depends(require_roles("agency"))):
    c = await db.contracts.find_one({"id": body.contract_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Contract not found")
    return await _create_invoice(c)


@api.post("/invoices/{inv_id}/pay")
async def pay_invoice(inv_id: str, user: dict = Depends(get_current_user)):
    inv = await db.invoices.find_one({"id": inv_id}, {"_id": 0})
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if inv["status"] == "PAID":
        return {"invoice_status": "PAID"}
    cfg = await db.config.find_one({"id": "platform"}, {"_id": 0}) or {}
    commission_pct = cfg.get("commission_pct", 5)
    commission = round(inv["amount"] * commission_pct / 100, 2)
    await db.invoices.update_one({"id": inv_id}, {"$set": {"status": "PAID", "paid_date": now_iso()[:10]}})
    payment = {
        "id": uid("pay"), "invoice_id": inv_id, "amount": inv["total"],
        "commission": commission, "payout": round(inv["amount"] - commission, 2),
        "method": "UPI", "gateway": "razorpay(simulated)", "status": "SUCCESS",
        "receipt_no": f"RCPT-{uuid.uuid4().hex[:8].upper()}",
        "customer_user_id": inv["customer_user_id"], "agency_id": inv["agency_id"],
        "created_at": now_iso(),
    }
    await db.payments.insert_one(payment)
    ag = await db.agencies.find_one({"id": inv["agency_id"]}, {"_id": 0})
    if ag:
        await notify(ag["owner_user_id"], "payment", "Payment received",
                     f"Invoice {inv['invoice_no']} paid. Payout Rs {payment['payout']:,.0f} after commission.")
    payment.pop("_id", None)
    return {"invoice_status": "PAID", "payment": payment}


# ----------------------------- Reviews -----------------------------
class ReviewIn(BaseModel):
    contract_id: str
    agency_id: str
    service_quality: int
    guard_behaviour: int
    agency_response: int
    attendance: int
    replacement_speed: int
    professionalism: int
    comment: Optional[str] = ""


@api.post("/reviews")
async def create_review(body: ReviewIn, user: dict = Depends(get_current_user)):
    c = await db.contracts.find_one({"id": body.contract_id}, {"_id": 0})
    if not c or c["customer_user_id"] != user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only review your own contracts")
    if await db.reviews.find_one({"contract_id": body.contract_id, "customer_user_id": user["user_id"]}):
        raise HTTPException(status_code=400, detail="Already reviewed this contract")
    scores = [body.service_quality, body.guard_behaviour, body.agency_response,
              body.attendance, body.replacement_speed, body.professionalism]
    overall = round(sum(scores) / len(scores), 1)
    doc = body.model_dump()
    doc.update({"id": uid("rev"), "customer_user_id": user["user_id"], "customer_name": c["customer_name"],
                "overall": overall, "verified": True, "created_at": now_iso()})
    await db.reviews.insert_one(doc)
    revs = await db.reviews.find({"agency_id": body.agency_id, "verified": True}, {"_id": 0}).to_list(1000)
    avg = round(sum(r["overall"] for r in revs) / len(revs), 1)
    await db.agencies.update_one({"id": body.agency_id}, {"$set": {"rating": avg}})
    doc.pop("_id", None)
    return doc


# ----------------------------- Messaging -----------------------------
class MessageIn(BaseModel):
    thread_id: str
    to_user_id: Optional[str] = ""
    text: str


@api.get("/messages/{thread_id}")
async def get_messages(thread_id: str, user: dict = Depends(get_current_user)):
    return await db.messages.find({"thread_id": thread_id}, {"_id": 0}).sort("created_at", 1).to_list(500)


@api.post("/messages")
async def send_message(body: MessageIn, user: dict = Depends(get_current_user)):
    doc = {"id": uid("msg"), "thread_id": body.thread_id, "from_user_id": user["user_id"],
           "from_name": user.get("name"), "to_user_id": body.to_user_id, "text": body.text, "created_at": now_iso()}
    await db.messages.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ----------------------------- Notifications -----------------------------
@api.get("/notifications")
async def get_notifications(user: dict = Depends(get_current_user)):
    return await db.notifications.find({"user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)


@api.post("/notifications/{nid}/read")
async def read_notification(nid: str, user: dict = Depends(get_current_user)):
    await db.notifications.update_one({"id": nid, "user_id": user["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


# ----------------------------- Agency management -----------------------------
class AgencyIn(BaseModel):
    name: str
    logo: Optional[str] = ""
    description: Optional[str] = ""
    established_year: Optional[int] = 2015
    owner_name: Optional[str] = ""
    contact_person: Optional[str] = ""
    mobile: Optional[str] = ""
    email: Optional[str] = ""
    business_type: Optional[str] = ""
    registration_number: Optional[str] = ""
    license_validity: Optional[str] = ""
    head_office: dict = {}
    district: Optional[str] = ""
    pincode: Optional[str] = ""
    service_locations: List[str] = []
    service_pincodes: List[str] = []
    service_states: List[str] = []
    service_cities: List[str] = []
    service_districts: List[str] = []
    psara_number: Optional[str] = ""
    gst_number: Optional[str] = ""
    pan: Optional[str] = ""
    industries: List[str] = []
    services: List[str] = []
    certifications: List[str] = []
    training_standards: Optional[str] = ""
    insurance: Optional[str] = ""
    years_experience: Optional[int] = 0
    male_guards: Optional[int] = 0
    female_guards: Optional[int] = 0
    supervisors: Optional[int] = 0
    bouncers: Optional[int] = 0
    armed_personnel: Optional[int] = 0
    available_guards: Optional[int] = 0
    price_per_guard_month: Optional[float] = 15000
    replacement_sla_hours: Optional[int] = 24
    response_time_mins: Optional[int] = 60


class AgencySignupIn(BaseModel):
    account: Optional[dict] = None  # {name, email, password} for new owners
    agency: AgencyIn


async def _get_optional_user(session_token, authorization):
    token = session_token or (authorization.split(" ", 1)[1] if authorization and authorization.startswith("Bearer ") else None)
    if not token:
        return None
    sess = await db.user_sessions.find_one({"session_token": token})
    if not sess:
        return None
    return await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})


@api.post("/agencies/signup")
async def agency_signup(body: AgencySignupIn, response: Response,
                        session_token: Optional[str] = Cookie(None),
                        authorization: Optional[str] = Header(None)):
    """Public: create account (if new) + agency + session in one step."""
    user = await _get_optional_user(session_token, authorization)
    if not user:
        acc = body.account or {}
        email = (acc.get("email") or "").lower().strip()
        password = acc.get("password") or ""
        name = (acc.get("name") or "").strip()
        if "@" not in email or "." not in email:
            raise HTTPException(status_code=400, detail="Please enter a valid email address")
        if len(password) < 6:
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
        if await db.users.find_one({"email": email}):
            raise HTTPException(status_code=400, detail="An account with this email already exists. Please log in first, then register your agency.")
        user_id = uid("user")
        roles = ["admin", "customer"] if email == ADMIN_EMAIL else ["customer"]
        await db.users.insert_one({
            "user_id": user_id, "email": email, "name": name or email.split("@")[0],
            "picture": None, "roles": roles, "active_role": roles[0], "phone": None,
            "password_hash": hash_password(password), "created_at": now_iso(),
        })
        user = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if await get_my_agency(user):
        raise HTTPException(status_code=400, detail="You already have an agency profile")
    doc = body.agency.model_dump()
    total = doc.get("available_guards") or (doc.get("male_guards", 0) + doc.get("female_guards", 0))
    ref_id = f"GD-AGENCY-{uuid.uuid4().hex[:6].upper()}"
    doc.update({"id": uid("ag"), "owner_user_id": user["user_id"], "reference_id": ref_id,
                "verification_status": "PENDING", "verified": False,
                "psara_status": "PENDING", "gst_verified": False,
                "total_guards": total, "rating": 0, "contracts_completed": 0,
                "response_rate": 90, "subscription_plan": "FREE", "featured": False,
                "management_team": [], "client_categories": [], "created_at": now_iso()})
    await db.agencies.insert_one(doc)
    roles = user.get("roles", [])
    if "agency" not in roles:
        roles.append("agency")
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"roles": roles, "active_role": "agency"}})
    await create_session(user["user_id"], response)
    await notify_admins("verification", "New agency registered", f"{doc['name']} ({ref_id}) awaits verification.")
    owner_email = user.get("email", "")
    asyncio.create_task(send_agency_registration_admin_alert(doc, owner_email))
    asyncio.create_task(send_agency_registration_confirmation(owner_email, doc, ref_id))
    return {"ok": True, "reference_id": ref_id, "agency_id": doc["id"],
            "user": await db.users.find_one({"user_id": user["user_id"]}, {"_id": 0, "password_hash": 0})}


@api.post("/agencies")
async def register_agency(body: AgencyIn, user: dict = Depends(get_current_user)):
    if await get_my_agency(user):
        raise HTTPException(status_code=400, detail="You already have an agency profile")
    doc = body.model_dump()
    total = doc.get("available_guards") or (doc.get("male_guards", 0) + doc.get("female_guards", 0))
    ref_id = f"GD-AGENCY-{uuid.uuid4().hex[:6].upper()}"
    doc.update({"id": uid("ag"), "owner_user_id": user["user_id"], "reference_id": ref_id,
                "verification_status": "PENDING", "verified": False,
                "psara_status": "PENDING", "gst_verified": False,
                "total_guards": total, "rating": 0, "contracts_completed": 0,
                "response_rate": 90, "subscription_plan": "FREE", "featured": False,
                "management_team": [], "client_categories": [], "created_at": now_iso()})
    await db.agencies.insert_one(doc)
    roles = user.get("roles", [])
    if "agency" not in roles:
        roles.append("agency")
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"roles": roles, "active_role": "agency"}})
    admin = await db.users.find_one({"email": ADMIN_EMAIL}, {"_id": 0})
    if admin:
        await notify(admin["user_id"], "verification", "New agency registered", f"{doc['name']} awaits verification.")
    owner_email = user.get("email", "")
    asyncio.create_task(send_agency_registration_admin_alert(doc, owner_email))
    asyncio.create_task(send_agency_registration_confirmation(owner_email, doc, doc.get("reference_id", doc["id"])))
    doc.pop("_id", None)
    return doc


@api.get("/agencies/mine/profile")
async def my_agency_profile(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=404, detail="No agency profile")
    return ag


@api.put("/agencies/mine/profile")
async def update_my_agency(body: AgencyIn, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=404, detail="No agency profile")
    await db.agencies.update_one({"id": ag["id"]}, {"$set": body.model_dump()})
    return await db.agencies.find_one({"id": ag["id"]}, {"_id": 0})


class DocIn(BaseModel):
    doc_type: str
    file_url: str
    file_path: Optional[str] = ""
    file_id: Optional[str] = ""
    original_filename: Optional[str] = ""
    expiry_date: Optional[str] = ""


@api.post("/agencies/documents")
async def upload_document(body: DocIn, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    doc = {"id": uid("doc"), "agency_id": ag["id"], "doc_type": body.doc_type,
           "file_url": body.file_url, "file_path": body.file_path, "file_id": body.file_id,
           "original_filename": body.original_filename, "expiry_date": body.expiry_date,
           "status": "PENDING", "is_deleted": False, "uploaded_at": now_iso()}
    await db.agency_documents.insert_one(doc)
    # Mark the backing file as a private document owned by this agency owner.
    if body.file_path:
        await db.files.update_one({"storage_path": body.file_path},
                                  {"$set": {"kind": "document", "agency_owner_user_id": ag["owner_user_id"]}})
    await db.agencies.update_one({"id": ag["id"]}, {"$set": {"verification_status": "UNDER_REVIEW"}})
    doc.pop("_id", None)
    return doc


@api.delete("/agencies/documents/{doc_id}")
async def delete_document(doc_id: str, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    await db.agency_documents.update_one({"id": doc_id, "agency_id": ag["id"]}, {"$set": {"is_deleted": True}})
    return {"ok": True}


@api.get("/agencies/documents/mine")
async def my_documents(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    return await db.agency_documents.find({"agency_id": ag["id"], "is_deleted": {"$ne": True}}, {"_id": 0}).to_list(100)


@api.post("/uploads")
async def upload_file(file: UploadFile = File(...), kind: str = Form("image"),
                     user: dict = Depends(get_current_user)):
    ext = (file.filename.rsplit(".", 1)[-1] if "." in (file.filename or "") else "bin").lower()
    if ext not in storage.MIME_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported file type. Use PNG, JPG, WEBP or PDF.")
    data = await file.read()
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 8MB)")
    ctype = file.content_type or storage.MIME_TYPES.get(ext, "application/octet-stream")
    path = f"{storage.APP_NAME}/agency/{user['user_id']}/{uuid.uuid4().hex}.{ext}"
    try:
        result = storage.put_object(path, data, ctype)
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=502, detail="Upload failed, please try again")
    stored = result.get("path", path)
    file_kind = "document" if kind == "document" else ("logo" if kind == "logo" else "image")
    rec = {"id": uid("file"), "storage_path": stored, "original_filename": file.filename,
           "content_type": ctype, "size": result.get("size", len(data)), "kind": file_kind,
           "owner_user_id": user["user_id"],
           "agency_owner_user_id": user["user_id"] if file_kind == "document" else None,
           "is_deleted": False, "created_at": now_iso()}
    await db.files.insert_one(rec)
    # Documents are private; expose them only via the authenticated /files/doc/{id} route.
    url = f"/api/files/doc/{rec['id']}" if file_kind == "document" else f"/api/files/{stored}"
    return {"id": rec["id"], "path": stored, "url": url,
            "original_filename": file.filename, "content_type": ctype}


@api.get("/files/doc/{file_id}")
async def serve_document(file_id: str, user: dict = Depends(get_current_user)):
    rec = await db.files.find_one({"id": file_id}, {"_id": 0})
    if not rec or rec.get("is_deleted"):
        raise HTTPException(status_code=404, detail="File not found")
    is_admin = "admin" in user.get("roles", [])
    is_owner = user["user_id"] in (rec.get("owner_user_id"), rec.get("agency_owner_user_id"))
    if not (is_admin or is_owner):
        raise HTTPException(status_code=403, detail="Forbidden: not allowed to view this document")
    try:
        content, ctype = storage.get_object(rec["storage_path"])
    except Exception:
        raise HTTPException(status_code=404, detail="File not found")
    return Response(content=content, media_type=rec.get("content_type", ctype))


@api.get("/files/{path:path}")
async def serve_file(path: str):
    rec = await db.files.find_one({"storage_path": path}, {"_id": 0})
    if not rec:
        raise HTTPException(status_code=404, detail="File not found")
    # Private documents are never served publicly — use /files/doc/{id} (authenticated).
    if rec.get("kind") == "document":
        raise HTTPException(status_code=404, detail="File not found")
    try:
        content, ctype = storage.get_object(path)
    except Exception:
        raise HTTPException(status_code=404, detail="File not found")
    return Response(content=content, media_type=rec.get("content_type", ctype))


@api.get("/leads")
async def agency_leads(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    reqs = await db.requirements.find({"status": {"$in": ["OPEN", "QUOTED"]}}, {"_id": 0}).sort("created_at", -1).to_list(200)
    quoted = set(q["requirement_id"] for q in await db.quotes.find({"agency_id": ag["id"]}, {"_id": 0}).to_list(500))
    req_ids = [r["id"] for r in reqs]
    qcounts = {d["_id"]: d["count"] for d in await db.quotes.aggregate(
        [{"$match": {"requirement_id": {"$in": req_ids}}},
         {"$group": {"_id": "$requirement_id", "count": {"$sum": 1}}}]).to_list(None)}
    out = []
    for r in reqs:
        s = rank_agencies([ag], r, DEFAULT_WEIGHTS)[0]
        r["match_score"] = s["match_score"]
        r["quote_count"] = qcounts.get(r["id"], 0)
        unlocked = r["id"] in quoted
        r["already_quoted"] = unlocked
        r["contact_unlocked"] = unlocked
        if not unlocked:
            r["mobile"] = _mask_phone(r.get("mobile"))
            r["email"] = _mask_email(r.get("email"))
        out.append(r)
    out.sort(key=lambda x: x["match_score"], reverse=True)
    return out


@api.post("/subscription/set")
async def set_subscription(request: Request, user: dict = Depends(require_roles("agency"))):
    body = await request.json()
    q = {"id": body["package_id"]} if body.get("package_id") else {"code": slugify(body.get("code") or body.get("plan", ""))}
    pkg = await db.packages.find_one(q, {"_id": 0})
    if not pkg or pkg.get("status") != "ACTIVE":
        raise HTTPException(status_code=400, detail="Invalid or inactive package")
    ag = await get_my_agency(user)
    sub = await _assign_package(ag, pkg, user["user_id"], "self_serve")
    # Featured is a separate admin-controlled flag — subscribing never auto-features an agency.
    return {"ok": True, "plan": pkg["name"], "package_code": pkg["code"], "subscription": sub}


# ----------------------------- Dashboards -----------------------------
@api.get("/dashboard/customer")
async def customer_dashboard(user: dict = Depends(get_current_user)):
    u = user["user_id"]
    contracts = await db.contracts.find({"customer_user_id": u}, {"_id": 0}).to_list(500)
    active = [c for c in contracts if c["status"] == "ACTIVE"]
    invoices = await db.invoices.find({"customer_user_id": u}, {"_id": 0}).to_list(500)
    pending_inv = [i for i in invoices if i["status"] != "PAID"]
    return {
        "active_contracts": len(active),
        "security_guards": sum(c["num_guards"] for c in active),
        "monthly_security_cost": sum(c["monthly_charges"] for c in active),
        "open_incidents": await db.incidents.count_documents({"customer_user_id": u}),
        "replacement_requests": await db.replacements.count_documents({"customer_user_id": u}),
        "pending_invoices": len(pending_inv), "total_invoices": len(invoices),
        "contracts": contracts[:10], "invoices": invoices[:10],
    }


@api.get("/dashboard/agency")
async def agency_dashboard(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=404, detail="No agency profile")
    contracts = await db.contracts.find({"agency_id": ag["id"]}, {"_id": 0}).to_list(500)
    active = [c for c in contracts if c["status"] == "ACTIVE"]
    quotes = await db.quotes.find({"agency_id": ag["id"]}, {"_id": 0}).to_list(500)
    invoices = await db.invoices.find({"agency_id": ag["id"]}, {"_id": 0}).to_list(500)
    return {
        "agency": ag,
        "active_customers": len(set(c["customer_user_id"] for c in active)),
        "active_contracts": len(active),
        "total_guards": await db.guards.count_documents({"agency_id": ag["id"]}),
        "monthly_revenue": sum(c["monthly_charges"] for c in active),
        "total_revenue": sum(i["total"] for i in invoices if i["status"] == "PAID"),
        "pending_quotations": len([q for q in quotes if q["status"] == "SUBMITTED"]),
        "new_leads": await db.requirements.count_documents({"status": {"$in": ["OPEN", "QUOTED"]}}),
        "rating": ag.get("rating"), "contracts": contracts[:10], "quotes": quotes[:10],
    }


# ----------------------------- Admin -----------------------------
@api.get("/admin/dashboard")
async def admin_dashboard(user: dict = Depends(require_roles("admin"))):
    payments = await db.payments.find({"status": "SUCCESS"}, {"_id": 0}).to_list(1000)
    return {
        "total_customers": await db.users.count_documents({"roles": "customer"}),
        "total_agencies": await db.agencies.count_documents({}),
        "verified_agencies": await db.agencies.count_documents({"verified": True}),
        "total_guards": await db.guards.count_documents({}),
        "active_contracts": await db.contracts.count_documents({"status": "ACTIVE"}),
        "pending_verification": await db.agencies.count_documents({"verification_status": {"$in": ["PENDING", "UNDER_REVIEW"]}}),
        "replacement_requests": await db.replacements.count_documents({}),
        "open_complaints": await db.incidents.count_documents({}),
        "monthly_gmv": sum(p["amount"] for p in payments),
        "platform_revenue": sum(p.get("commission", 0) for p in payments),
    }


@api.get("/admin/analytics")
async def admin_analytics(user: dict = Depends(require_roles("admin"))):
    contracts = await db.contracts.find({}, {"_id": 0}).to_list(1000)
    payments = await db.payments.find({"status": "SUCCESS"}, {"_id": 0}).to_list(1000)
    reqs = await db.requirements.find({}, {"_id": 0}).to_list(1000)
    city_rev, svc = {}, {}
    for c in contracts:
        city_rev[c["service_location"]] = city_rev.get(c["service_location"], 0) + c["monthly_charges"]
    for r in reqs:
        svc[r["security_requirement"]] = svc.get(r["security_requirement"], 0) + 1
    quotes = await db.quotes.count_documents({})
    accepted = await db.quotes.count_documents({"status": "ACCEPTED"})
    avg_contract_value = round(sum(x["monthly_charges"] for x in contracts) / len(contracts), 0) if contracts else 0
    return {
        "city_revenue": [{"city": k, "revenue": v} for k, v in sorted(city_rev.items(), key=lambda x: -x[1])],
        "service_demand": [{"service": k, "count": v} for k, v in sorted(svc.items(), key=lambda x: -x[1])],
        "total_requirements": len(reqs), "total_quotes": quotes,
        "quote_conversion": round((accepted / quotes * 100) if quotes else 0, 1),
        "avg_contract_value": avg_contract_value,
        "gmv": sum(p["amount"] for p in payments),
        "commission": sum(p.get("commission", 0) for p in payments),
    }


@api.get("/admin/agencies")
async def admin_agencies(user: dict = Depends(require_roles("admin"))):
    ags = await db.agencies.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    counts = {d["_id"]: d["count"] for d in await db.reviews.aggregate(
        [{"$match": {"verified": True}}, {"$group": {"_id": "$agency_id", "count": {"$sum": 1}}}]).to_list(None)}
    for a in ags:
        is_listed, reasons, state = listing_eligibility(a)
        a["is_listed"] = is_listed
        a["listing_reasons"] = reasons
        a["listing_state"] = state
        a["reviews_count"] = counts.get(a["id"], 0)
    return ags


@api.get("/admin/agencies/{agency_id}/documents")
async def admin_agency_documents(agency_id: str, user: dict = Depends(require_roles("admin"))):
    ag = await db.agencies.find_one({"id": agency_id}, {"_id": 0, "id": 1, "name": 1})
    if not ag:
        raise HTTPException(status_code=404, detail="Agency not found")
    docs = await db.agency_documents.find(
        {"agency_id": agency_id, "is_deleted": {"$ne": True}}, {"_id": 0}).sort("uploaded_at", -1).to_list(200)
    for d in docs:
        d["view_url"] = f"/api/files/doc/{d['file_id']}" if d.get("file_id") else None
    return {"agency": ag, "documents": docs}


@api.post("/admin/agencies/{agency_id}/verify")
async def verify_agency(agency_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    status = body.get("status")
    if status not in ["VERIFIED", "REJECTED", "UNDER_REVIEW", "PENDING", "EXPIRED"]:
        raise HTTPException(status_code=400, detail="Invalid status")
    update = {"verification_status": status, "verified": status == "VERIFIED"}
    if status == "VERIFIED":
        update["psara_status"] = "VALID"
        update["gst_verified"] = True
    ag = await db.agencies.find_one({"id": agency_id}, {"_id": 0})
    await db.agencies.update_one({"id": agency_id}, {"$set": update})
    if ag:
        await notify(ag["owner_user_id"], "verification", f"Verification {status}",
                     f"Your agency verification status is now {status}.")
    await audit(user["user_id"], "verify", "agency", {"id": agency_id, "status": status})
    return {"ok": True, "status": status}


@api.get("/admin/documents/pending")
async def pending_documents(user: dict = Depends(require_roles("admin"))):
    docs = await db.agency_documents.find({"status": {"$in": ["PENDING", "UNDER_REVIEW"]}}, {"_id": 0}).to_list(500)
    agency_ids = list({d["agency_id"] for d in docs})
    agencies = {a["id"]: a["name"] for a in await db.agencies.find(
        {"id": {"$in": agency_ids}}, {"_id": 0, "id": 1, "name": 1}).to_list(None)}
    for d in docs:
        d["agency_name"] = agencies.get(d["agency_id"], "Unknown")
        d["view_url"] = f"/api/files/doc/{d['file_id']}" if d.get("file_id") else None
    return docs


@api.post("/admin/documents/{doc_id}/review")
async def review_document(doc_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    await db.agency_documents.update_one({"id": doc_id}, {"$set": {"status": body.get("status")}})
    return {"ok": True}


@api.get("/admin/users")
async def admin_users(user: dict = Depends(require_roles("admin"))):
    return await db.users.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.get("/admin/contracts")
async def admin_contracts(user: dict = Depends(require_roles("admin"))):
    return await db.contracts.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.get("/admin/requirements")
async def admin_requirements(user: dict = Depends(require_roles("admin"))):
    reqs = await db.requirements.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    counts = {doc["_id"]: doc["count"] for doc in await db.quotes.aggregate(
        [{"$group": {"_id": "$requirement_id", "count": {"$sum": 1}}}]).to_list(None)}
    for r in reqs:
        r["quote_count"] = counts.get(r["id"], 0)
    return reqs


@api.get("/admin/config")
async def get_config(user: dict = Depends(require_roles("admin"))):
    cfg = await db.config.find_one({"id": "platform"}, {"_id": 0})
    return cfg or {"id": "platform", "commission_pct": 5, "match_weights": DEFAULT_WEIGHTS, "plans": seed_module.PLANS}


@api.put("/admin/config")
async def update_config(request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    body["id"] = "platform"
    await db.config.update_one({"id": "platform"}, {"$set": body}, upsert=True)
    return await db.config.find_one({"id": "platform"}, {"_id": 0})


# ----------------------------- Phase 1.1: Package Master -----------------------------
class PackageIn(BaseModel):
    code: str
    name: str
    price: float = 0
    currency: Optional[str] = "INR"
    billing_period: Optional[str] = "monthly"
    description: Optional[str] = ""
    features: List[str] = []
    benefits: List[str] = []
    limits: dict = {}
    listing_rules: dict = {}
    highlight: Optional[bool] = False
    status: Optional[str] = "ACTIVE"
    sort_order: Optional[int] = 0


def _pkg_public(p: dict) -> dict:
    return {k: p.get(k) for k in ("id", "code", "name", "price", "currency", "billing_period",
            "description", "features", "benefits", "limits", "listing_rules", "highlight", "status", "sort_order")}


@api.get("/packages")
async def public_packages():
    pkgs = await db.packages.find({"status": "ACTIVE"}, {"_id": 0}).sort("sort_order", 1).to_list(100)
    return [_pkg_public(p) for p in pkgs]


@api.get("/sitemap-agencies.xml")
async def sitemap_agencies():
    """Dynamic sitemap of publicly-listed agency profiles (eligible = indexable)."""
    ags = await db.agencies.find({}, {"_id": 0}).to_list(2000)
    base = os.environ.get("PUBLIC_SITE_URL", "https://guarddekho.com").rstrip("/")
    urls = []
    for a in ags:
        if listing_eligibility(a)[0]:
            loc = f"{base}/agencies/{a.get('slug') or a['id']}"
            urls.append(f"  <url><loc>{loc}</loc><changefreq>weekly</changefreq><priority>0.7</priority></url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(urls) + "\n</urlset>")
    return Response(content=xml, media_type="application/xml")


@api.get("/admin/packages")
async def admin_list_packages(user: dict = Depends(require_roles("admin"))):
    return await db.packages.find({"status": {"$ne": "ARCHIVED"}}, {"_id": 0}).sort("sort_order", 1).to_list(100)


@api.post("/admin/packages")
async def admin_create_package(body: PackageIn, user: dict = Depends(require_roles("admin"))):
    code = slugify(body.code or body.name)
    if await db.packages.find_one({"code": code}):
        raise HTTPException(status_code=400, detail="A package with this code already exists")
    doc = body.model_dump()
    doc.update({"id": uid("pkg"), "code": code, "created_at": now_iso(), "updated_at": now_iso()})
    await db.packages.insert_one(doc)
    await audit(user["user_id"], "package_create", "package", {"code": code, "name": body.name, "price": body.price})
    doc.pop("_id", None)
    return _pkg_public(doc)


@api.put("/admin/packages/{package_id}")
async def admin_update_package(package_id: str, body: PackageIn, user: dict = Depends(require_roles("admin"))):
    existing = await db.packages.find_one({"id": package_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Package not found")
    update = body.model_dump()
    update["code"] = existing["code"]  # code is immutable once created (keeps references stable)
    update["updated_at"] = now_iso()
    await db.packages.update_one({"id": package_id}, {"$set": update})
    changes = {k: {"from": existing.get(k), "to": update.get(k)} for k in ("name", "price", "billing_period", "status")
               if existing.get(k) != update.get(k)}
    await audit(user["user_id"], "package_update", "package", {"id": package_id, "code": existing["code"], "changes": changes})
    return _pkg_public({**existing, **update})


@api.post("/admin/packages/{package_id}/status")
async def admin_package_status(package_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    status = body.get("status")
    if status not in ("ACTIVE", "INACTIVE", "ARCHIVED"):
        raise HTTPException(status_code=400, detail="Invalid status")
    existing = await db.packages.find_one({"id": package_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Package not found")
    if status == "ARCHIVED":
        in_use = await db.agencies.count_documents({"package_id": package_id})
        if in_use:
            # Never delete/break a package referenced by agencies — deactivate instead.
            status = "INACTIVE"
    await db.packages.update_one({"id": package_id}, {"$set": {"status": status, "updated_at": now_iso()}})
    await audit(user["user_id"], "package_status", "package",
                {"id": package_id, "code": existing["code"], "from": existing.get("status"), "to": status})
    return {"ok": True, "status": status}


# ----------------------------- Phase 1.1: Agency Management -----------------------------
async def _agency_or_404(agency_id: str) -> dict:
    ag = await db.agencies.find_one({"id": agency_id}, {"_id": 0})
    if not ag:
        raise HTTPException(status_code=404, detail="Agency not found")
    return ag


async def _assign_package(ag: dict, pkg: dict, assigned_by: str, source: str, duration_days: int = 30):
    """Create a subscription ledger record with a price snapshot and point the agency at it.
    Historical records are never rewritten — each assignment stores its own snapshot."""
    cfg = await db.config.find_one({"id": "platform"}, {"_id": 0}) or {}
    start = datetime.now(timezone.utc)
    end = start + timedelta(days=duration_days) if (pkg.get("price") or 0) > 0 else None
    sub = {
        "id": uid("sub"), "agency_id": ag["id"],
        "package_id": pkg["id"], "package_code": pkg["code"], "package_name": pkg["name"],
        "price": pkg.get("price", 0), "currency": pkg.get("currency", "INR"),
        "billing_period": pkg.get("billing_period", "monthly"),
        "commission_pct": cfg.get("commission_pct", 5),
        "start_date": start.isoformat(), "end_date": end.isoformat() if end else None,
        "status": "ACTIVE", "source": source,
        "assigned_by": assigned_by, "assigned_at": now_iso(),
        "reference": f"SUB-{uuid.uuid4().hex[:8].upper()}",
    }
    # Supersede any currently-active subscription (does NOT modify its snapshot values).
    await db.agency_subscriptions.update_many(
        {"agency_id": ag["id"], "status": "ACTIVE"}, {"$set": {"status": "SUPERSEDED"}})
    await db.agency_subscriptions.insert_one(sub)
    await db.agencies.update_one({"id": ag["id"]}, {"$set": {
        "package_id": pkg["id"], "package_code": pkg["code"], "subscription_plan": pkg["name"],
        "current_package_price": pkg.get("price", 0), "subscription_status": "ACTIVE",
        "subscription_start": sub["start_date"], "subscription_expiry": sub["end_date"],
    }})
    sub.pop("_id", None)
    return sub


@api.get("/admin/agencies/{agency_id}/detail")
async def admin_agency_detail(agency_id: str, user: dict = Depends(require_roles("admin"))):
    ag = await _agency_or_404(agency_id)
    is_listed, reasons, state = listing_eligibility(ag)
    ag["is_listed"], ag["listing_reasons"], ag["listing_state"] = is_listed, reasons, state
    ag["reviews_count"] = await db.reviews.count_documents({"agency_id": agency_id, "verified": True})
    docs = await db.agency_documents.find(
        {"agency_id": agency_id, "is_deleted": {"$ne": True}}, {"_id": 0}).sort("uploaded_at", -1).to_list(200)
    for d in docs:
        d["view_url"] = f"/api/files/doc/{d['file_id']}" if d.get("file_id") else None
    subs = await db.agency_subscriptions.find({"agency_id": agency_id}, {"_id": 0}).sort("assigned_at", -1).to_list(100)
    current = next((s for s in subs if s["status"] == "ACTIVE"), None)
    activity = await db.audit_logs.find(
        {"entity": "agency", "meta.id": agency_id}, {"_id": 0}).sort("timestamp", -1).to_list(50)
    return {"agency": ag, "documents": docs, "current_subscription": current,
            "subscription_history": subs, "activity": activity}


@api.post("/admin/agencies/{agency_id}/score")
async def admin_set_score(agency_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    try:
        score = float(body.get("score"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Score must be a number between 0 and 5")
    if score < 0 or score > 5:
        raise HTTPException(status_code=400, detail="Score must be between 0 and 5")
    ag = await _agency_or_404(agency_id)
    prev = ag.get("admin_verification_score", 0)
    notes = body.get("notes", ag.get("verification_notes", ""))
    await db.agencies.update_one({"id": agency_id}, {"$set": {
        "admin_verification_score": score, "verification_notes": notes,
        "scored_by": user["user_id"], "scored_at": now_iso()}})
    await audit(user["user_id"], "score_change", "agency",
                {"id": agency_id, "from": prev, "to": score, "notes": notes})
    return {"ok": True, "admin_verification_score": score, "verification_notes": notes}


@api.post("/admin/agencies/{agency_id}/assign-package")
async def admin_assign_package(agency_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    ag = await _agency_or_404(agency_id)
    q = {"id": body["package_id"]} if body.get("package_id") else {"code": slugify(body.get("code", ""))}
    pkg = await db.packages.find_one(q, {"_id": 0})
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found")
    if pkg.get("status") != "ACTIVE":
        raise HTTPException(status_code=400, detail="Only active packages can be assigned")
    prev = ag.get("subscription_plan")
    sub = await _assign_package(ag, pkg, user["user_id"], "admin_assign",
                                int(body.get("duration_days", 30)))
    await audit(user["user_id"], "package_assign", "agency",
                {"id": agency_id, "from": prev, "to": pkg["name"], "price": pkg.get("price"), "reference": sub["reference"]})
    return {"ok": True, "subscription": sub}


@api.post("/admin/agencies/{agency_id}/listing")
async def admin_set_listing(agency_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    ag = await _agency_or_404(agency_id)
    update, changes = {}, {}
    for key in ("listing_enabled", "featured", "suspended"):
        if key in body:
            new_val = bool(body[key])
            if ag.get(key) != new_val:
                changes[key] = {"from": ag.get(key), "to": new_val}
            update[key] = new_val
    if "subscription_status" in body and body["subscription_status"] in ("ACTIVE", "EXPIRED"):
        if ag.get("subscription_status") != body["subscription_status"]:
            changes["subscription_status"] = {"from": ag.get("subscription_status"), "to": body["subscription_status"]}
        update["subscription_status"] = body["subscription_status"]
    if update:
        await db.agencies.update_one({"id": agency_id}, {"$set": update})
    if changes:
        await audit(user["user_id"], "listing_change", "agency", {"id": agency_id, "changes": changes})
    merged = {**ag, **update}
    is_listed, reasons, state = listing_eligibility(merged)
    return {"ok": True, "is_listed": is_listed, "listing_reasons": reasons, "listing_state": state, **update}


@api.get("/pricing")
async def pricing():
    pkgs = await db.packages.find({"status": "ACTIVE"}, {"_id": 0}).sort("sort_order", 1).to_list(100)
    cfg = await db.config.find_one({"id": "platform"}, {"_id": 0})
    return {"plans": [_pkg_public(p) for p in pkgs],
            "commission_pct": (cfg or {}).get("commission_pct", 5)}


# ----------------------------- Content: About / Contact / FAQ -----------------------------
@api.get("/content/about")
async def public_about():
    doc = await db.content.find_one({"id": "about"}, {"_id": 0})
    if not doc:
        return seed_module.ABOUT_CONTENT
    return doc.get("published") or doc.get("draft") or seed_module.ABOUT_CONTENT


@api.get("/content/contact")
async def public_contact():
    doc = await db.content.find_one({"id": "contact"}, {"_id": 0})
    if doc:
        doc.pop("id", None)
        doc.pop("updated_at", None)
    return doc or {}


@api.get("/faqs")
async def public_faqs():
    items = await db.faqs.find({"enabled": True}, {"_id": 0}).sort("order", 1).to_list(500)
    return items


class EnquiryIn(BaseModel):
    name: str
    mobile: str
    email: Optional[str] = ""
    city: Optional[str] = ""
    user_type: Optional[str] = "Customer"
    requirement: Optional[str] = ""
    message: Optional[str] = ""


@api.post("/enquiries")
async def submit_enquiry(body: EnquiryIn):
    if not body.name.strip() or not body.mobile.strip():
        raise HTTPException(status_code=400, detail="Name and mobile number are required")
    doc = {
        "id": uid("enq"), "name": body.name.strip(), "mobile": body.mobile.strip(),
        "email": (body.email or "").strip(), "city": (body.city or "").strip(),
        "user_type": body.user_type or "Customer", "requirement": (body.requirement or "").strip(),
        "message": (body.message or "").strip(), "status": "NEW", "created_at": now_iso(),
    }
    await db.enquiries.insert_one(doc)
    doc.pop("_id", None)
    asyncio.create_task(send_enquiry_alert(doc))
    return {"ok": True, "message": "Thank you. Your enquiry has been submitted successfully. Our team will contact you shortly."}


# ----------------------------- Agency profile reports -----------------------------
class ReportIn(BaseModel):
    reason: str
    details: Optional[str] = ""
    reporter_name: Optional[str] = ""
    reporter_contact: Optional[str] = ""


@api.post("/agencies/{agency_id}/report")
async def report_agency(agency_id: str, body: ReportIn):
    ag = await db.agencies.find_one({"id": agency_id}, {"_id": 0, "name": 1, "id": 1})
    if not ag:
        raise HTTPException(status_code=404, detail="Agency not found")
    if not body.reason.strip():
        raise HTTPException(status_code=400, detail="Please select a reason")
    doc = {
        "id": uid("rpt"), "agency_id": agency_id, "agency_name": ag.get("name", ""),
        "reason": body.reason.strip(), "details": (body.details or "").strip(),
        "reporter_name": (body.reporter_name or "").strip(),
        "reporter_contact": (body.reporter_contact or "").strip(),
        "status": "OPEN", "created_at": now_iso(),
    }
    await db.reports.insert_one(doc)
    return {"ok": True, "message": "Thank you for the report. Our team will review this profile."}


@api.get("/admin/reports")
async def admin_list_reports(user: dict = Depends(require_roles("admin"))):
    return await db.reports.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.put("/admin/reports/{report_id}")
async def admin_update_report(report_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    status = body.get("status", "OPEN")
    if status not in ("OPEN", "REVIEWED", "DISMISSED"):
        raise HTTPException(status_code=400, detail="Invalid status")
    await db.reports.update_one({"id": report_id}, {"$set": {"status": status}})
    return {"ok": True, "status": status}


# ----- Admin: About -----
@api.get("/admin/content/about")
async def admin_get_about(user: dict = Depends(require_roles("admin"))):
    doc = await db.content.find_one({"id": "about"}, {"_id": 0})
    return doc or {}


@api.put("/admin/content/about")
async def admin_save_about_draft(request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    await db.content.update_one({"id": "about"},
                                {"$set": {"draft": body, "has_draft": True, "updated_at": now_iso()}}, upsert=True)
    await audit(user["user_id"], "save_draft", "content", {"id": "about"})
    return await db.content.find_one({"id": "about"}, {"_id": 0})


@api.post("/admin/content/about/publish")
async def admin_publish_about(user: dict = Depends(require_roles("admin"))):
    doc = await db.content.find_one({"id": "about"}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="About content not found")
    await db.content.update_one({"id": "about"},
                                {"$set": {"published": doc.get("draft", doc.get("published", {})),
                                          "has_draft": False, "updated_at": now_iso()}})
    await audit(user["user_id"], "publish", "content", {"id": "about"})
    return await db.content.find_one({"id": "about"}, {"_id": 0})


# ----- Admin: Contact -----
@api.get("/admin/content/contact")
async def admin_get_contact(user: dict = Depends(require_roles("admin"))):
    doc = await db.content.find_one({"id": "contact"}, {"_id": 0})
    return doc or {}


@api.put("/admin/content/contact")
async def admin_save_contact(request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    body["id"] = "contact"
    body["updated_at"] = now_iso()
    await db.content.update_one({"id": "contact"}, {"$set": body}, upsert=True)
    await audit(user["user_id"], "update", "content", {"id": "contact"})
    return await db.content.find_one({"id": "contact"}, {"_id": 0})


# ----- Admin: FAQs -----
@api.get("/admin/faqs")
async def admin_list_faqs(user: dict = Depends(require_roles("admin"))):
    return await db.faqs.find({}, {"_id": 0}).sort("order", 1).to_list(500)


class FaqIn(BaseModel):
    category: str = "customer"
    question: str
    answer: str
    enabled: bool = True


@api.post("/admin/faqs")
async def admin_create_faq(body: FaqIn, user: dict = Depends(require_roles("admin"))):
    if body.category not in ("customer", "agency"):
        raise HTTPException(status_code=400, detail="category must be 'customer' or 'agency'")
    last = await db.faqs.find({}, {"order": 1}).sort("order", -1).to_list(1)
    order = (last[0]["order"] + 1) if last else 0
    doc = {"id": uid("faq"), "category": body.category, "question": body.question.strip(),
           "answer": body.answer.strip(), "order": order, "enabled": body.enabled, "created_at": now_iso()}
    await db.faqs.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/admin/faqs/{faq_id}")
async def admin_update_faq(faq_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    allowed = {k: v for k, v in body.items() if k in ("category", "question", "answer", "enabled", "order")}
    await db.faqs.update_one({"id": faq_id}, {"$set": allowed})
    return await db.faqs.find_one({"id": faq_id}, {"_id": 0})


@api.delete("/admin/faqs/{faq_id}")
async def admin_delete_faq(faq_id: str, user: dict = Depends(require_roles("admin"))):
    await db.faqs.delete_one({"id": faq_id})
    return {"ok": True}


@api.post("/admin/faqs/reorder")
async def admin_reorder_faqs(request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    for item in body.get("order", []):
        await db.faqs.update_one({"id": item["id"]}, {"$set": {"order": item["order"]}})
    return {"ok": True}


# ----- Admin: Enquiries -----
@api.get("/admin/enquiries")
async def admin_list_enquiries(user: dict = Depends(require_roles("admin"))):
    return await db.enquiries.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)


@api.put("/admin/enquiries/{enq_id}")
async def admin_update_enquiry(enq_id: str, request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    await db.enquiries.update_one({"id": enq_id}, {"$set": {"status": body.get("status", "NEW")}})
    return {"ok": True}


# ============================ Lead Management System ============================
# Admin-controlled lead distribution layer on top of the open marketplace.

@api.get("/admin/leadmgr/settings")
async def leadmgr_get_settings(user: dict = Depends(require_lead_access)):
    cfg = await db.config.find_one({"id": "platform"}, {"_id": 0}) or {}
    return {"lead_sharing_default": cfg.get("lead_sharing_default", "basic")}


@api.put("/admin/leadmgr/settings")
async def leadmgr_set_settings(request: Request, user: dict = Depends(require_roles("admin"))):
    body = await request.json()
    mode = body.get("lead_sharing_default", "basic")
    if mode not in ("basic", "full"):
        raise HTTPException(status_code=400, detail="Invalid sharing mode")
    await db.config.update_one({"id": "platform"}, {"$set": {"lead_sharing_default": mode}}, upsert=True)
    return {"lead_sharing_default": mode}


@api.get("/admin/leadmgr/leads")
async def leadmgr_list(status: Optional[str] = None, city: Optional[str] = None,
                       service: Optional[str] = None, q: Optional[str] = None,
                       agency_id: Optional[str] = None, response_status: Optional[str] = None,
                       user: dict = Depends(require_lead_access)):
    query = {}
    if status:
        query["lead_status"] = status
    if service:
        query["security_requirement"] = service
    if city:
        query["location"] = {"$regex": f"^{city}$", "$options": "i"}
    reqs = await db.requirements.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    if q:
        ql = q.lower()
        reqs = [r for r in reqs if ql in " ".join(str(r.get(k, "")) for k in
                ("lead_no", "customer_name", "mobile", "location", "company_name")).lower()]
    lead_ids = [r["id"] for r in reqs]
    assigns = await db.lead_assignments.find({"lead_id": {"$in": lead_ids}}, {"_id": 0}).to_list(5000)
    by_lead = {}
    for a in assigns:
        by_lead.setdefault(a["lead_id"], []).append(a)
    out = []
    for r in reqs:
        al = by_lead.get(r["id"], [])
        if agency_id and not any(a["agency_id"] == agency_id for a in al):
            continue
        if response_status and not any(a.get("response") == response_status for a in al):
            continue
        r["forwarded_count"] = len(al)
        r["viewed_count"] = sum(1 for a in al if a.get("viewed"))
        r["accepted_count"] = sum(1 for a in al if a.get("response") == "ACCEPTED")
        r["lead_status"] = r.get("lead_status", "New")
        out.append(r)
    return out


@api.get("/admin/leadmgr/stats")
async def leadmgr_stats(user: dict = Depends(require_lead_access)):
    reqs = await db.requirements.find({}, {"_id": 0, "lead_status": 1}).to_list(5000)
    counts = {s: 0 for s in LEAD_STATUSES}
    for r in reqs:
        s = r.get("lead_status", "New")
        counts[s] = counts.get(s, 0) + 1
    total_forwarded = await db.lead_assignments.count_documents({})
    return {"total": len(reqs), "by_status": counts, "forwarded_assignments": total_forwarded,
            "unforwarded": sum(1 for r in reqs if r.get("lead_status", "New") in ("New", "Under Review", "Unassigned"))}


@api.get("/admin/leadmgr/leads/{lead_id}")
async def leadmgr_detail(lead_id: str, user: dict = Depends(require_lead_access)):
    r = await db.requirements.find_one({"id": lead_id}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Lead not found")
    r["assignments"] = await db.lead_assignments.find({"lead_id": lead_id}, {"_id": 0}).sort("created_at", 1).to_list(500)
    r["notes"] = await db.lead_notes.find({"lead_id": lead_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    r["activities"] = await db.lead_activities.find({"lead_id": lead_id}, {"_id": 0}).sort("timestamp", 1).to_list(1000)
    r["quote_count"] = await db.quotes.count_documents({"requirement_id": lead_id})
    return r


@api.get("/admin/leadmgr/agencies")
async def leadmgr_agencies(lead_id: Optional[str] = None, city: Optional[str] = None,
                           pincode: Optional[str] = None, service: Optional[str] = None,
                           verified: Optional[bool] = None, q: Optional[str] = None,
                           min_guards: Optional[int] = None, user: dict = Depends(require_lead_access)):
    query = {}
    if verified is not None:
        query["verified"] = verified
    if service:
        query["services"] = service
    if q:
        query["name"] = {"$regex": q, "$options": "i"}
    if min_guards:
        query["total_guards"] = {"$gte": min_guards}
    ags = await db.agencies.find(query, {"_id": 0}).to_list(500)
    if city:
        cl = city.lower()
        ags = [a for a in ags if cl == a.get("head_office", {}).get("city", "").lower()
               or cl in [s.lower() for s in a.get("service_locations", [])]]
    if pincode:
        ags = [a for a in ags if str(pincode) in [str(p) for p in a.get("service_pincodes", [])]]
    already = set()
    if lead_id:
        already = set(a["agency_id"] for a in await db.lead_assignments.find(
            {"lead_id": lead_id}, {"_id": 0, "agency_id": 1}).to_list(500))
    for a in ags:
        a["already_forwarded"] = a["id"] in already
    ags.sort(key=lambda a: (a["already_forwarded"], not a.get("verified", False)))
    return ags


class ForwardIn(BaseModel):
    agency_ids: List[str]
    share_mode: str = "basic"
    message: Optional[str] = ""
    resend: bool = False
    channels: Optional[List[str]] = None


@api.post("/admin/leadmgr/leads/{lead_id}/forward")
async def leadmgr_forward(lead_id: str, body: ForwardIn, user: dict = Depends(require_lead_access)):
    r = await db.requirements.find_one({"id": lead_id}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Lead not found")
    if body.share_mode not in ("basic", "full"):
        raise HTTPException(status_code=400, detail="Invalid sharing mode")
    if not body.agency_ids:
        raise HTTPException(status_code=400, detail="Select at least one agency")
    channels = body.channels or ["inapp"]
    send_email = "email" in channels
    forwarded, skipped = [], []
    for ag_id in body.agency_ids:
        ag = await db.agencies.find_one({"id": ag_id}, {"_id": 0})
        if not ag:
            continue
        existing = await db.lead_assignments.find_one({"lead_id": lead_id, "agency_id": ag_id}, {"_id": 0})
        if existing and not body.resend:
            skipped.append(ag["name"])
            continue
        if existing and body.resend:
            await db.lead_assignments.update_one({"id": existing["id"]}, {"$set": {
                "delivery_status": "SENT", "share_mode": body.share_mode, "resent_at": now_iso()}})
            await lead_activity(lead_id, "admin", user.get("name"), f"Resent lead to {ag['name']}")
        else:
            await db.lead_assignments.insert_one({
                "id": uid("las"), "lead_id": lead_id, "lead_no": r.get("lead_no"),
                "agency_id": ag_id, "agency_name": ag["name"],
                "assigned_by": user["user_id"], "assigned_by_name": user.get("name"),
                "share_mode": body.share_mode, "delivery_status": "SENT",
                "viewed": False, "viewed_at": None, "response": "PENDING", "responded_at": None,
                "message": body.message or "", "channels": channels, "active": True, "created_at": now_iso(),
            })
            await lead_activity(lead_id, "admin", user.get("name"),
                                f"Forwarded lead to {ag['name']} ({body.share_mode} sharing, via {', '.join(channels)})")
        await notify(ag["owner_user_id"], "lead", "New security requirement",
                     f"You received a new customer requirement via GuardDekho: {r['num_guards']} guards "
                     f"in {r['location']} — {r['security_requirement']}. Review it under My Leads.")
        if send_email:
            owner = await db.users.find_one({"user_id": ag["owner_user_id"]}, {"_id": 0, "email": 1})
            if owner and owner.get("email"):
                asyncio.create_task(send_lead_forward_email(owner["email"], ag["name"], r))
        forwarded.append(ag["name"])
    if forwarded and r.get("lead_status") in ("New", "Under Review", "Unassigned", None):
        await db.requirements.update_one({"id": lead_id}, {"$set": {"lead_status": "Forwarded"}})
    await audit(user["user_id"], "forward", "lead", {"lead_id": lead_id, "agencies": forwarded, "channels": channels})
    return {"forwarded": forwarded, "skipped_existing": skipped, "channels": channels}


class AssignShareIn(BaseModel):
    share_mode: str


@api.put("/admin/leadmgr/assignments/{asn_id}/share-mode")
async def leadmgr_set_share(asn_id: str, body: AssignShareIn, user: dict = Depends(require_lead_access)):
    if body.share_mode not in ("basic", "full"):
        raise HTTPException(status_code=400, detail="Invalid sharing mode")
    asn = await db.lead_assignments.find_one({"id": asn_id}, {"_id": 0})
    if not asn:
        raise HTTPException(status_code=404, detail="Assignment not found")
    await db.lead_assignments.update_one({"id": asn_id}, {"$set": {"share_mode": body.share_mode}})
    await lead_activity(asn["lead_id"], "admin", user.get("name"),
                        f"Set {body.share_mode} contact sharing for {asn['agency_name']}")
    ag = await db.agencies.find_one({"id": asn["agency_id"]}, {"_id": 0, "owner_user_id": 1})
    if ag and body.share_mode == "full":
        await notify(ag["owner_user_id"], "lead", "Full customer contact unlocked",
                     f"Admin has shared full customer contact for lead {asn.get('lead_no')}.")
    return {"ok": True, "share_mode": body.share_mode}


@api.post("/admin/leadmgr/assignments/{asn_id}/remind")
async def leadmgr_remind(asn_id: str, user: dict = Depends(require_lead_access)):
    asn = await db.lead_assignments.find_one({"id": asn_id}, {"_id": 0})
    if not asn:
        raise HTTPException(status_code=404, detail="Assignment not found")
    ag = await db.agencies.find_one({"id": asn["agency_id"]}, {"_id": 0, "owner_user_id": 1})
    if ag:
        await notify(ag["owner_user_id"], "lead", "Reminder: pending lead",
                     f"Please respond to lead {asn.get('lead_no')} in your My Leads dashboard.")
    await lead_activity(asn["lead_id"], "admin", user.get("name"), f"Sent reminder to {asn['agency_name']}")
    return {"ok": True}


class LeadStatusIn(BaseModel):
    status: str


@api.put("/admin/leadmgr/leads/{lead_id}/status")
async def leadmgr_set_status(lead_id: str, body: LeadStatusIn, user: dict = Depends(require_lead_access)):
    if body.status not in LEAD_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid lead status")
    r = await db.requirements.find_one({"id": lead_id}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Lead not found")
    await db.requirements.update_one({"id": lead_id}, {"$set": {"lead_status": body.status}})
    await lead_activity(lead_id, "admin", user.get("name"), f"Status changed to {body.status}")
    return {"ok": True, "lead_status": body.status}


class LeadNoteIn(BaseModel):
    note: str


@api.post("/admin/leadmgr/leads/{lead_id}/notes")
async def leadmgr_add_note(lead_id: str, body: LeadNoteIn, user: dict = Depends(require_lead_access)):
    if not body.note.strip():
        raise HTTPException(status_code=400, detail="Note cannot be empty")
    doc = {"id": uid("lnt"), "lead_id": lead_id, "admin_user_id": user["user_id"],
           "admin_name": user.get("name"), "note": body.note.strip(), "created_at": now_iso()}
    await db.lead_notes.insert_one(doc)
    await lead_activity(lead_id, "admin", user.get("name"), "Added an internal note")
    doc.pop("_id", None)
    return doc


@api.put("/admin/leadmgr/leads/{lead_id}/archive")
async def leadmgr_archive(lead_id: str, user: dict = Depends(require_roles("admin"))):
    await db.requirements.update_one({"id": lead_id}, {"$set": {"lead_status": "Closed", "archived": True}})
    await lead_activity(lead_id, "admin", user.get("name"), "Lead archived/closed")
    return {"ok": True}


# ----- Super-admin: grant/revoke Lead Manager role -----
class RoleToggleIn(BaseModel):
    enabled: bool


@api.put("/admin/users/{target_user_id}/lead-manager")
async def set_lead_manager(target_user_id: str, body: RoleToggleIn, user: dict = Depends(require_roles("admin"))):
    target = await db.users.find_one({"user_id": target_user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    op = {"$addToSet": {"roles": "lead_manager"}} if body.enabled else {"$pull": {"roles": "lead_manager"}}
    await db.users.update_one({"user_id": target_user_id}, op)
    await audit(user["user_id"], "role_change", "user", {"target": target_user_id, "lead_manager": body.enabled})
    return await db.users.find_one({"user_id": target_user_id}, {"_id": 0, "password_hash": 0})


# ----- Agency: My Leads (admin-forwarded) -----
@api.get("/agency/my-leads")
async def agency_my_leads(user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        return []
    asns = await db.lead_assignments.find({"agency_id": ag["id"], "active": True}, {"_id": 0}).sort("created_at", -1).to_list(500)
    out = []
    for a in asns:
        req = await db.requirements.find_one({"id": a["lead_id"]}, {"_id": 0})
        if not req:
            continue
        out.append({"assignment": a, "lead": _lead_view_for_agency(req, a.get("share_mode", "basic"))})
    return out


@api.get("/agency/my-leads/{asn_id}")
async def agency_my_lead_detail(asn_id: str, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=400, detail="Create an agency profile first")
    a = await db.lead_assignments.find_one({"id": asn_id, "agency_id": ag["id"]}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Lead not found")
    if not a.get("viewed"):
        await db.lead_assignments.update_one({"id": asn_id}, {"$set": {"viewed": True, "viewed_at": now_iso()}})
        a["viewed"] = True
        a["viewed_at"] = now_iso()
        await db.requirements.update_one({"id": a["lead_id"], "lead_status": "Forwarded"}, {"$set": {"lead_status": "Viewed"}})
        await lead_activity(a["lead_id"], "agency", ag["name"], f"{ag['name']} viewed the lead")
        if a.get("assigned_by"):
            await notify(a["assigned_by"], "lead", "Agency viewed lead", f"{ag['name']} viewed lead {a.get('lead_no')}")
    req = await db.requirements.find_one({"id": a["lead_id"]}, {"_id": 0})
    return {"assignment": a, "lead": _lead_view_for_agency(req, a.get("share_mode", "basic"))}


class RespondIn(BaseModel):
    response: str


@api.post("/agency/my-leads/{asn_id}/respond")
async def agency_my_lead_respond(asn_id: str, body: RespondIn, user: dict = Depends(require_roles("agency"))):
    ag = await get_my_agency(user)
    if not ag:
        raise HTTPException(status_code=400, detail="Create an agency profile first")
    if body.response not in RESPONSE_STATUS_MAP:
        raise HTTPException(status_code=400, detail="Invalid response")
    a = await db.lead_assignments.find_one({"id": asn_id, "agency_id": ag["id"]}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Lead not found")
    await db.lead_assignments.update_one({"id": asn_id}, {"$set": {
        "response": body.response, "responded_at": now_iso(), "viewed": True}})
    new_status = RESPONSE_STATUS_MAP[body.response]
    if body.response != "NOT_AVAILABLE":
        await db.requirements.update_one({"id": a["lead_id"]}, {"$set": {"lead_status": new_status}})
    label = body.response.replace("_", " ").title()
    await lead_activity(a["lead_id"], "agency", ag["name"], f"{ag['name']} responded: {label}")
    if a.get("assigned_by"):
        await notify(a["assigned_by"], "lead", f"Agency {label.lower()} lead",
                     f"{ag['name']} responded '{label}' on lead {a.get('lead_no')}")
    return {"ok": True, "response": body.response}


@api.get("/")
async def root():
    return {"message": "GuardDekho API", "status": "ok"}


app.include_router(api)

# CORS: wildcard "*" is invalid with credentials. Prefer explicit origins from
# CORS_ORIGINS; otherwise reflect the request origin (credential-safe) so cookies
# work on both the Emergent preview and the custom domain.
_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]
if _cors_origins and _cors_origins != ["*"]:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


async def ensure_admin():
    """Idempotent: ensure the ADMIN_EMAIL account exists with admin role + password login."""
    pw = os.environ.get("ADMIN_PASSWORD")
    if not ADMIN_EMAIL or not pw:
        return
    existing = await db.users.find_one({"email": ADMIN_EMAIL})
    if not existing:
        await db.users.insert_one({
            "user_id": uid("user"), "email": ADMIN_EMAIL, "name": "GuardDekho Admin",
            "picture": None, "roles": ["admin", "customer"], "active_role": "admin",
            "phone": None, "password_hash": hash_password(pw), "created_at": now_iso(),
        })
    else:
        upd = {}
        if "admin" not in existing.get("roles", []):
            upd["roles"] = list(set(existing.get("roles", []) + ["admin", "customer"]))
        if not existing.get("password_hash") or not verify_password(pw, existing["password_hash"]):
            upd["password_hash"] = hash_password(pw)
        if upd:
            await db.users.update_one({"email": ADMIN_EMAIL}, {"$set": upd})


@app.on_event("startup")
async def startup():
    await seed_module.ensure_seed(db)
    await seed_module.ensure_content(db)
    await ensure_lead_fields()
    await ensure_document_links()
    await ensure_phase11()
    await ensure_admin()
    try:
        storage.init_storage()
        logger.info("Object storage initialized")
    except Exception as e:
        logger.error(f"Storage init failed (uploads may not work): {e}")
    logger.info("GuardDekho startup complete")


async def ensure_document_links():
    """Idempotent: link legacy agency documents to their backing file records and
    mark those files private (kind=document) so they stop being publicly served."""
    files = await db.files.find({}, {"_id": 0, "id": 1, "storage_path": 1}).to_list(None)
    by_path = {f["storage_path"]: f["id"] for f in files if f.get("storage_path")}
    docs = await db.agency_documents.find(
        {}, {"_id": 0, "id": 1, "file_path": 1, "file_id": 1, "agency_id": 1}).to_list(None)
    owners = {a["id"]: a.get("owner_user_id") for a in await db.agencies.find(
        {}, {"_id": 0, "id": 1, "owner_user_id": 1}).to_list(None)}
    doc_paths, linked = [], 0
    for d in docs:
        fp = d.get("file_path")
        if not fp:
            continue
        doc_paths.append(fp)
        if not d.get("file_id") and fp in by_path:
            await db.agency_documents.update_one({"id": d["id"]}, {"$set": {"file_id": by_path[fp]}})
            linked += 1
        await db.files.update_one(
            {"storage_path": fp},
            {"$set": {"kind": "document", "agency_owner_user_id": owners.get(d.get("agency_id"))}})
    # Any remaining untagged files are logos/images -> public by default.
    await db.files.update_many({"kind": {"$exists": False}}, {"$set": {"kind": "image"}})
    if linked:
        logger.info(f"Linked {linked} legacy documents to file records")


# Default package limits used when seeding the Package Master from legacy plans.
_PKG_LIMITS = {"FREE": {"leads": 5, "quotations": 2}, "PRO": {"leads": 50, "quotations": -1},
               "PREMIUM": {"leads": -1, "quotations": -1}}


async def ensure_phase11():
    """Idempotent, additive migration for Phase 1.1 (Package Master + agency management).
    Never deletes or rewrites existing data."""
    # 1) Seed the Package Master from legacy config.plans / PLANS if empty.
    if await db.packages.count_documents({}) == 0:
        cfg = await db.config.find_one({"id": "platform"}, {"_id": 0}) or {}
        plans = cfg.get("plans") or seed_module.PLANS
        for i, p in enumerate(plans):
            code = slugify(p.get("name", f"plan-{i}"))
            await db.packages.insert_one({
                "id": uid("pkg"), "code": code, "name": p.get("name", code.upper()),
                "price": p.get("price", 0), "currency": "INR", "billing_period": "monthly",
                "description": "", "features": p.get("features", []), "benefits": [],
                "limits": _PKG_LIMITS.get(p.get("name", "").upper(), {}),
                "listing_rules": {"featured_eligible": code in ("pro", "premium")},
                "highlight": code == "pro", "status": "ACTIVE", "sort_order": i,
                "created_at": now_iso(), "updated_at": now_iso(),
            })
        logger.info("Package Master seeded from legacy plans")
    pkg_by_code = {p["code"]: p for p in await db.packages.find({}, {"_id": 0}).to_list(100)}

    # 2) Backfill agency management fields (only set when missing — idempotent).
    used_slugs = set()
    for ag in await db.agencies.find({}, {"_id": 0}).to_list(2000):
        upd = {}
        if "listing_enabled" not in ag:
            upd["listing_enabled"] = True
        if "suspended" not in ag:
            upd["suspended"] = False
        if "admin_verification_score" not in ag:
            upd["admin_verification_score"] = 0
        if "verification_notes" not in ag:
            upd["verification_notes"] = ""
        if "subscription_status" not in ag:
            upd["subscription_status"] = "ACTIVE"
        if "current_package_price" not in ag:
            code = slugify(ag.get("subscription_plan", "FREE"))
            pkg = pkg_by_code.get(code)
            upd["current_package_price"] = pkg.get("price", 0) if pkg else 0
        if not ag.get("package_code"):
            code = slugify(ag.get("subscription_plan", "FREE"))
            pkg = pkg_by_code.get(code)
            if pkg:
                upd["package_code"] = pkg["code"]
                upd["package_id"] = pkg["id"]
        # Unique SEO slug per agency.
        slug = ag.get("slug")
        if not slug:
            base = slugify(ag.get("name", "agency"))
            slug = base
            n = 2
            while slug in used_slugs or await db.agencies.find_one({"slug": slug, "id": {"$ne": ag["id"]}}, {"_id": 1}):
                slug = f"{base}-{n}"
                n += 1
            upd["slug"] = slug
        used_slugs.add(slug)
        if upd:
            await db.agencies.update_one({"id": ag["id"]}, {"$set": upd})
    logger.info("Phase 1.1 agency fields backfilled")


async def ensure_lead_fields():
    """Idempotent: backfill lead_no/lead_status/lead_source on requirements missing them."""
    missing = await db.requirements.find({"lead_no": {"$exists": False}}, {"_id": 0, "id": 1}).sort("created_at", 1).to_list(2000)
    for r in missing:
        no = await next_lead_no()
        await db.requirements.update_one({"id": r["id"]}, {"$set": {
            "lead_no": no, "lead_status": "New", "lead_source": "Website", "assigned_admin_id": None}})
    if missing:
        logger.info(f"Backfilled lead fields for {len(missing)} requirements")


@app.on_event("shutdown")
async def shutdown():
    from db import client
    client.close()
