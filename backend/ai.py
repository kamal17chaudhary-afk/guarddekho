import os
from emergentintegrations.llm.chat import LlmChat, UserMessage

EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")

# Default, admin-configurable scoring weights (transparent ranking)
DEFAULT_WEIGHTS = {
    "location": 25,
    "category": 15,
    "manpower": 15,
    "experience": 10,
    "rating": 15,
    "compliance": 10,
    "response": 5,
    "price": 5,
}


def score_agency(agency: dict, requirement: dict, weights: dict) -> dict:
    """Transparent rule-based scoring. Returns score + factor breakdown."""
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    factors = {}

    # Location match (city / pincode / service areas)
    loc = 0
    req_city = (requirement.get("location") or "").strip().lower()
    areas = [a.lower() for a in agency.get("service_locations", [])]
    head_city = (agency.get("head_office", {}).get("city") or "").lower()
    if req_city and (req_city in areas or req_city == head_city):
        loc = w["location"]
    elif req_city and any(req_city in a or a in req_city for a in areas):
        loc = w["location"] * 0.7
    req_pin = str(requirement.get("pincode") or "")
    if req_pin and req_pin in [str(p) for p in agency.get("service_pincodes", [])]:
        loc = w["location"]
    factors["location"] = round(loc, 1)

    # Category / service match
    cat = 0
    req_cat = requirement.get("security_requirement") or ""
    if req_cat and req_cat in agency.get("services", []):
        cat = w["category"]
    elif agency.get("services"):
        cat = w["category"] * 0.4
    factors["category"] = round(cat, 1)

    # Manpower availability
    need = int(requirement.get("num_guards") or 0)
    have = int(agency.get("total_guards") or 0)
    man = w["manpower"] if have >= need and need > 0 else (w["manpower"] * (have / need) if need else w["manpower"] * 0.5)
    man = min(man, w["manpower"])
    factors["manpower"] = round(man, 1)

    # Experience
    yrs = int(agency.get("years_experience") or 0)
    factors["experience"] = round(min(w["experience"], w["experience"] * (yrs / 15)), 1)

    # Rating
    rating = float(agency.get("rating") or 0)
    factors["rating"] = round(w["rating"] * (rating / 5), 1)

    # Compliance (verified + psara + gst)
    comp = 0
    if agency.get("verified"):
        comp += w["compliance"] * 0.5
    if agency.get("psara_status") == "VALID":
        comp += w["compliance"] * 0.3
    if agency.get("gst_verified"):
        comp += w["compliance"] * 0.2
    factors["compliance"] = round(comp, 1)

    # Response time (lower is better)
    rt = int(agency.get("response_time_mins") or 120)
    factors["response"] = round(max(0, w["response"] * (1 - min(rt, 240) / 240)), 1)

    # Price (lower price per guard scores higher, relative to budget)
    price = float(agency.get("price_per_guard_month") or 0)
    factors["price"] = round(w["price"] * (1 - min(price, 30000) / 30000), 1) if price else 0

    total = round(sum(factors.values()), 1)
    return {"score": total, "factors": factors}


def rank_agencies(agencies: list, requirement: dict, weights: dict) -> list:
    scored = []
    for a in agencies:
        s = score_agency(a, requirement, weights)
        item = {**a, "match_score": s["score"], "match_factors": s["factors"]}
        scored.append(item)
    scored.sort(key=lambda x: x["match_score"], reverse=True)
    return scored


async def llm_recommendation(requirement: dict, top_agencies: list) -> str:
    """LLM-powered natural language recommendation summary."""
    if not EMERGENT_LLM_KEY:
        return ""
    try:
        lines = []
        for a in top_agencies[:5]:
            lines.append(
                f"- {a.get('name')}: rating {a.get('rating')}/5, {a.get('years_experience')}yrs exp, "
                f"{a.get('total_guards')} guards, ₹{a.get('price_per_guard_month')}/guard/mo, "
                f"verified={a.get('verified')}, PSARA={a.get('psara_status')}, match_score={a.get('match_score')}"
            )
        prompt = (
            f"A customer needs security services:\n"
            f"Location: {requirement.get('location')}, Guards: {requirement.get('num_guards')}, "
            f"Category: {requirement.get('security_requirement')}, "
            f"Shift: {requirement.get('shift_duration')}h, Duration: {requirement.get('contract_duration_months')} months, "
            f"Budget: {requirement.get('budget_range')}.\n\n"
            f"Ranked candidate agencies:\n" + "\n".join(lines) + "\n\n"
            "In 3-4 concise sentences, recommend the best-fit agencies and explain the key trade-offs "
            "(price vs experience vs compliance). Be transparent and practical. Do not invent facts."
        )
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"match-{requirement.get('id','x')}",
            system_message="You are GuardDekho's security procurement advisor for an Indian B2B marketplace.",
        ).with_model("anthropic", "claude-sonnet-4-6")
        resp = await chat.send_message(UserMessage(text=prompt))
        return resp if isinstance(resp, str) else str(resp)
    except Exception as e:
        return f""
