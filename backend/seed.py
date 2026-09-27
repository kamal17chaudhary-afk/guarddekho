"""Seed data for GuardDekho marketplace."""
import uuid
from datetime import datetime, timezone, timedelta


def _id(p):
    return f"{p}_{uuid.uuid4().hex[:12]}"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


SERVICE_CATEGORIES = [
    {"group": "Security Guards", "icon": "shield", "services": [
        "Unarmed Security Guard", "Armed Security Guard", "Male Security Guard",
        "Female Security Guard", "Security Supervisor", "Bouncer", "Event Security", "Personal Security"]},
    {"group": "Industrial Security", "icon": "factory", "services": [
        "Factory Security", "Warehouse Security", "Logistics Security",
        "Construction Site Security", "Industrial Security"]},
    {"group": "Commercial Security", "icon": "building-2", "services": [
        "Office Security", "Retail Security", "Hotel Security", "Hospital Security",
        "School Security", "Society Security"]},
    {"group": "Technology Security", "icon": "cctv", "services": [
        "CCTV Installation", "CCTV Monitoring", "Video Surveillance", "Access Control",
        "Boom Barrier", "Biometric Attendance", "Alarm Systems", "GPS Patrol Monitoring"]},
    {"group": "Special Services", "icon": "siren", "services": [
        "Event Security", "VIP Protection", "Night Patrol",
        "Emergency Security Replacement", "Security Audit"]},
]

CITIES = [
    {"city": "Ahmedabad", "state": "Gujarat", "pincode": "380001"},
    {"city": "Mumbai", "state": "Maharashtra", "pincode": "400001"},
    {"city": "Delhi", "state": "Delhi", "pincode": "110001"},
    {"city": "Bangalore", "state": "Karnataka", "pincode": "560001"},
    {"city": "Pune", "state": "Maharashtra", "pincode": "411001"},
    {"city": "Surat", "state": "Gujarat", "pincode": "395003"},
    {"city": "Hyderabad", "state": "Telangana", "pincode": "500001"},
    {"city": "Chennai", "state": "Tamil Nadu", "pincode": "600001"},
]

PLANS = [
    {"name": "FREE", "price": 0, "features": ["5 leads/month", "2 quotations/month",
        "Basic company profile", "Standard support"]},
    {"name": "PRO", "price": 2999, "features": ["50 leads/month", "Unlimited quotations",
        "Featured in search", "Analytics dashboard", "Guard & attendance management", "Priority support"]},
    {"name": "PREMIUM", "price": 7999, "features": ["Unlimited leads", "Unlimited quotations",
        "Top featured placement", "Advanced analytics & CRM", "API access",
        "Dedicated account manager", "Technology services enablement"]},
]

_AGENCY_LOGOS = "https://images.pexels.com/photos/27299956/pexels-photo-27299956.jpeg"

_AGENCY_SEED = [
    {"name": "Sentinel Shield Security", "city": "Ahmedabad", "state": "Gujarat", "pincode": "380001",
     "areas": ["Ahmedabad", "Gandhinagar", "Surat"], "pins": ["380001", "380015", "382010"],
     "exp": 14, "guards": 320, "rating": 4.7, "price": 16500, "verified": True, "featured": True,
     "psara": "VALID", "contracts": 128, "rt": 25, "services": ["Unarmed Security Guard", "Armed Security Guard",
        "Factory Security", "Society Security", "CCTV Monitoring", "Event Security"],
     "industries": ["Manufacturing", "Residential Societies", "Retail"]},
    {"name": "Vanguard Protective Services", "city": "Ahmedabad", "state": "Gujarat", "pincode": "380015",
     "areas": ["Ahmedabad", "Vadodara"], "pins": ["380015", "390001"],
     "exp": 9, "guards": 180, "rating": 4.4, "price": 15000, "verified": True, "featured": False,
     "psara": "VALID", "contracts": 74, "rt": 40, "services": ["Unarmed Security Guard", "Female Security Guard",
        "Hospital Security", "Office Security", "Access Control"],
     "industries": ["Healthcare", "Corporate", "Education"]},
    {"name": "Metro Guard Force", "city": "Mumbai", "state": "Maharashtra", "pincode": "400001",
     "areas": ["Mumbai", "Navi Mumbai", "Thane"], "pins": ["400001", "400703", "400601"],
     "exp": 18, "guards": 540, "rating": 4.8, "price": 18500, "verified": True, "featured": True,
     "psara": "VALID", "contracts": 210, "rt": 20, "services": ["Armed Security Guard", "Bouncer",
        "Hotel Security", "VIP Protection", "Event Security", "CCTV Installation"],
     "industries": ["Hospitality", "Events", "Corporate"]},
    {"name": "Apex Sentry Solutions", "city": "Delhi", "state": "Delhi", "pincode": "110001",
     "areas": ["Delhi", "Gurgaon", "Noida"], "pins": ["110001", "122001", "201301"],
     "exp": 12, "guards": 400, "rating": 4.5, "price": 17000, "verified": True, "featured": False,
     "psara": "VALID", "contracts": 156, "rt": 30, "services": ["Unarmed Security Guard", "Security Supervisor",
        "Warehouse Security", "Retail Security", "GPS Patrol Monitoring"],
     "industries": ["Logistics", "Retail", "Warehousing"]},
    {"name": "Guardian Elite Force", "city": "Bangalore", "state": "Karnataka", "pincode": "560001",
     "areas": ["Bangalore", "Whitefield", "Electronic City"], "pins": ["560001", "560066", "560100"],
     "exp": 8, "guards": 260, "rating": 4.3, "price": 16000, "verified": True, "featured": False,
     "psara": "VALID", "contracts": 88, "rt": 35, "services": ["Unarmed Security Guard", "Female Security Guard",
        "Office Security", "School Security", "Biometric Attendance"],
     "industries": ["IT/ITeS", "Education", "Corporate"]},
    {"name": "Fortress Manpower Security", "city": "Pune", "state": "Maharashtra", "pincode": "411001",
     "areas": ["Pune", "Pimpri-Chinchwad"], "pins": ["411001", "411018"],
     "exp": 6, "guards": 140, "rating": 4.1, "price": 14500, "verified": False, "featured": False,
     "psara": "PENDING", "contracts": 32, "rt": 55, "services": ["Unarmed Security Guard", "Construction Site Security",
        "Industrial Security", "Night Patrol"],
     "industries": ["Construction", "Manufacturing"]},
    {"name": "Rakshak Secure India", "city": "Surat", "state": "Gujarat", "pincode": "395003",
     "areas": ["Surat", "Ahmedabad"], "pins": ["395003", "380001"],
     "exp": 11, "guards": 210, "rating": 4.6, "price": 15500, "verified": True, "featured": False,
     "psara": "VALID", "contracts": 96, "rt": 28, "services": ["Unarmed Security Guard", "Armed Security Guard",
        "Factory Security", "Warehouse Security", "CCTV Monitoring"],
     "industries": ["Textiles", "Manufacturing", "Logistics"]},
    {"name": "Prime Watch Security", "city": "Hyderabad", "state": "Telangana", "pincode": "500001",
     "areas": ["Hyderabad", "Secunderabad"], "pins": ["500001", "500003"],
     "exp": 7, "guards": 150, "rating": 4.0, "price": 14000, "verified": False, "featured": False,
     "psara": "UNDER_REVIEW", "contracts": 20, "rt": 60, "services": ["Unarmed Security Guard",
        "Society Security", "Personal Security"],
     "industries": ["Residential Societies", "Corporate"]},
]

_FIRST = ["Ramesh", "Suresh", "Amit", "Vijay", "Rahul", "Kiran", "Deepak", "Manoj", "Priya", "Sunita"]
_LAST = ["Sharma", "Patel", "Singh", "Verma", "Reddy", "Yadav", "Kumar", "Nair", "Das", "Gupta"]


async def ensure_seed(db):
    if await db.config.find_one({"id": "platform"}):
        return  # already seeded

    await db.config.insert_one({
        "id": "platform", "commission_pct": 5,
        "match_weights": {"location": 25, "category": 15, "manpower": 15, "experience": 10,
                          "rating": 15, "compliance": 10, "response": 5, "price": 5},
        "plans": PLANS,
    })

    # demo customer
    cust_id = _id("user")
    await db.users.insert_one({
        "user_id": cust_id, "email": "demo.customer@guardx.in", "name": "Rohan Mehta (Demo Customer)",
        "picture": "", "roles": ["customer"], "active_role": "customer",
        "phone": "9876500001", "created_at": now_iso(),
    })

    agency_ids = []
    for a in _AGENCY_SEED:
        owner_id = _id("user")
        await db.users.insert_one({
            "user_id": owner_id, "email": f"owner.{a['name'].split()[0].lower()}@guardx.in",
            "name": f"{a['name']} Owner", "picture": "", "roles": ["agency", "customer"],
            "active_role": "agency", "phone": "98765" + str(len(agency_ids)).zfill(5),
            "created_at": now_iso(),
        })
        ag_id = _id("ag")
        agency_ids.append(ag_id)
        await db.agencies.insert_one({
            "id": ag_id, "owner_user_id": owner_id, "name": a["name"], "logo": _AGENCY_LOGOS,
            "description": f"{a['name']} is a PSARA-compliant security agency delivering trained, "
                           f"verified security personnel and technology solutions across {', '.join(a['areas'])}. "
                           f"With {a['exp']} years of operations, we serve {', '.join(a['industries'])}.",
            "established_year": 2026 - a["exp"], "head_office": {"city": a["city"], "state": a["state"], "pincode": a["pincode"]},
            "service_locations": a["areas"], "service_pincodes": a["pins"],
            "psara_number": f"PSARA/{a['state'][:2].upper()}/{1000+len(agency_ids)}",
            "psara_status": a["psara"], "gst_number": f"24ABCDE{1000+len(agency_ids)}F1Z5",
            "gst_verified": a["verified"], "pan": "ABCDE1234F",
            "industries": a["industries"], "services": a["services"],
            "certifications": ["ISO 9001:2015", "PSARA Licensed", "EPFO Registered"],
            "training_standards": "In-house 15-day induction + monthly refresher as per PSARA norms.",
            "insurance": "Workmen Compensation + Public Liability cover up to Rs 50 Lakh.",
            "years_experience": a["exp"], "total_guards": a["guards"], "rating": a["rating"],
            "contracts_completed": a["contracts"], "response_rate": 92, "response_time_mins": a["rt"],
            "price_per_guard_month": a["price"], "replacement_sla_hours": 24 if a["verified"] else 48,
            "verification_status": "VERIFIED" if a["verified"] else a["psara"],
            "verified": a["verified"], "subscription_plan": "PREMIUM" if a["featured"] else ("PRO" if a["verified"] else "FREE"),
            "featured": a["featured"],
            "management_team": [{"name": f"{a['name'].split()[0]} Director", "role": "Managing Director"}],
            "client_categories": a["industries"], "created_at": now_iso(),
        })
        # guards
        for g in range(min(12, a["guards"])):
            fn = _FIRST[g % len(_FIRST)]
            ln = _LAST[g % len(_LAST)]
            statuses = ["ACTIVE", "ACTIVE", "ACTIVE", "ON_LEAVE", "ACTIVE", "ABSENT"]
            await db.guards.insert_one({
                "id": _id("grd"), "agency_id": ag_id, "name": f"{fn} {ln}", "photo": "",
                "id_verified": True, "training_status": "Completed", "joining_date": "2024-03-15",
                "experience_years": (g % 8) + 1, "gender": "Female" if g % 5 == 0 else "Male",
                "armed": g % 4 == 0, "assigned_location": a["areas"][0], "shift": "Day (8AM-8PM)" if g % 2 else "Night (8PM-8AM)",
                "status": statuses[g % len(statuses)], "created_at": now_iso(),
            })
        # documents pending for unverified
        if not a["verified"]:
            for dt in ["PSARA Licence", "GST Certificate", "Company Registration", "Owner KYC"]:
                await db.agency_documents.insert_one({
                    "id": _id("doc"), "agency_id": ag_id, "doc_type": dt,
                    "file_url": "https://example.com/demo-doc.pdf",
                    "expiry_date": "2027-03-31", "status": "PENDING", "uploaded_at": now_iso(),
                })
        # reviews
        if a["verified"]:
            for rv in range(4):
                s = min(5, max(3, int(a["rating"]) + (rv % 2)))
                await db.reviews.insert_one({
                    "id": _id("rev"), "contract_id": "seed", "agency_id": ag_id,
                    "customer_user_id": "seed", "customer_name": f"{_FIRST[rv]} {_LAST[rv]}",
                    "service_quality": s, "guard_behaviour": s, "agency_response": s,
                    "attendance": min(5, s + 1) if s < 5 else 5, "replacement_speed": s,
                    "professionalism": s, "overall": a["rating"], "verified": True,
                    "comment": ["Guards are punctual and well-trained.", "Great response time during replacements.",
                                "Professional supervision and reporting.", "Reliable partner for our facility."][rv],
                    "created_at": now_iso(),
                })

    # demo requirements + quotes + one active contract
    reqs = [
        {"security_requirement": "Society Security", "location": "Ahmedabad", "pincode": "380001",
         "num_guards": 10, "property_type": "Housing Society", "budget": "Rs 1.5L - 2L / month",
         "company": "Green Meadows Residency"},
        {"security_requirement": "Factory Security", "location": "Surat", "pincode": "395003",
         "num_guards": 20, "property_type": "Factory", "budget": "Rs 3L - 4L / month",
         "company": "Shakti Textiles Pvt Ltd"},
        {"security_requirement": "Hotel Security", "location": "Mumbai", "pincode": "400001",
         "num_guards": 8, "property_type": "Hotel", "budget": "Rs 1.2L - 1.6L / month",
         "company": "The Grand Marine Hotel"},
    ]
    contract_made = False
    for i, rq in enumerate(reqs):
        req_id = _id("req")
        req_doc = {
            "id": req_id, "customer_user_id": cust_id, "customer_name": "Rohan Mehta",
            "company_name": rq["company"], "mobile": "9876500001", "email": "demo.customer@guardx.in",
            "location": rq["location"], "pincode": rq["pincode"], "property_type": rq["property_type"],
            "security_requirement": rq["security_requirement"], "num_guards": rq["num_guards"],
            "gender_pref": "Any", "armed": "Unarmed", "shift_duration": 12, "num_shifts": 2,
            "supervisor_required": True, "cctv_required": i == 1, "patrolling_required": True,
            "contract_duration_months": 12, "start_date": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()[:10],
            "budget_range": rq["budget"], "special_instructions": "Trained, verified guards only. Supervisor mandatory.",
            "status": "OPEN", "created_at": now_iso(),
        }
        await db.requirements.insert_one(req_doc)
        # quotes from 3 agencies
        for j, ag_id in enumerate(agency_ids[i:i + 3] or agency_ids[:3]):
            ag = await db.agencies.find_one({"id": ag_id}, {"_id": 0})
            price = ag["price_per_guard_month"] + (j - 1) * 500
            await db.quotes.insert_one({
                "id": _id("qt"), "requirement_id": req_id, "agency_id": ag_id, "agency_name": ag["name"],
                "agency_rating": ag["rating"], "agency_verified": ag["verified"],
                "agency_experience": ag["years_experience"], "available_manpower": ag["total_guards"],
                "price_per_guard_month": price, "total_monthly": price * rq["num_guards"],
                "supervisor_included": True, "technology_included": "CCTV Monitoring" if j == 0 else "",
                "replacement_sla_hours": 24, "contract_terms": "12-month contract, monthly billing.",
                "message": "We can deploy within 5 working days.", "status": "SUBMITTED", "created_at": now_iso(),
            })
        await db.requirements.update_one({"id": req_id}, {"$set": {"status": "QUOTED"}})

        # first requirement becomes an active contract
        if not contract_made:
            q = await db.quotes.find_one({"requirement_id": req_id}, {"_id": 0})
            ag = await db.agencies.find_one({"id": q["agency_id"]}, {"_id": 0})
            ctr_id = _id("ctr")
            await db.contracts.insert_one({
                "id": ctr_id, "requirement_id": req_id, "quote_id": q["id"],
                "customer_user_id": cust_id, "customer_name": "Rohan Mehta",
                "agency_id": ag["id"], "agency_name": ag["name"], "service_location": rq["location"],
                "num_guards": rq["num_guards"], "shift_timing": "12 hours x 2 shift(s)",
                "monthly_charges": q["total_monthly"], "price_per_guard_month": q["price_per_guard_month"],
                "contract_duration_months": 12, "replacement_terms": "Replacement within 24 hours",
                "attendance_terms": "Daily digital attendance via QR/GPS check-in.",
                "sla": "99% guard availability; escalation within 2 hours.",
                "payment_terms": "Monthly invoice, payable within 15 days.",
                "termination_terms": "30 days written notice by either party.",
                "status": "ACTIVE", "customer_accepted": True, "agency_accepted": True,
                "start_date": now_iso()[:10], "created_at": now_iso(),
            })
            await db.quotes.update_one({"id": q["id"]}, {"$set": {"status": "ACCEPTED"}})
            await db.requirements.update_one({"id": req_id}, {"$set": {"status": "CONTRACTED"}})
            # paid invoice + payment
            amt = q["total_monthly"]
            tax = round(amt * 0.18, 2)
            inv_id = _id("inv")
            await db.invoices.insert_one({
                "id": inv_id, "invoice_no": f"GX-{uuid.uuid4().hex[:6].upper()}", "contract_id": ctr_id,
                "customer_user_id": cust_id, "agency_id": ag["id"], "agency_name": ag["name"],
                "customer_name": "Rohan Mehta", "amount": amt, "tax": tax, "total": round(amt + tax, 2),
                "status": "PAID", "issued_date": now_iso()[:10],
                "due_date": (datetime.now(timezone.utc) + timedelta(days=15)).isoformat()[:10],
                "paid_date": now_iso()[:10], "created_at": now_iso(),
            })
            await db.payments.insert_one({
                "id": _id("pay"), "invoice_id": inv_id, "amount": round(amt + tax, 2),
                "commission": round(amt * 0.05, 2), "payout": round(amt * 0.95, 2),
                "method": "UPI", "gateway": "razorpay(simulated)", "status": "SUCCESS",
                "receipt_no": f"RCPT-{uuid.uuid4().hex[:8].upper()}",
                "customer_user_id": cust_id, "agency_id": ag["id"], "created_at": now_iso(),
            })
            # a pending invoice too
            inv2 = _id("inv")
            await db.invoices.insert_one({
                "id": inv2, "invoice_no": f"GX-{uuid.uuid4().hex[:6].upper()}", "contract_id": ctr_id,
                "customer_user_id": cust_id, "agency_id": ag["id"], "agency_name": ag["name"],
                "customer_name": "Rohan Mehta", "amount": amt, "tax": tax, "total": round(amt + tax, 2),
                "status": "PENDING", "issued_date": now_iso()[:10],
                "due_date": (datetime.now(timezone.utc) + timedelta(days=15)).isoformat()[:10],
                "paid_date": None, "created_at": now_iso(),
            })
            # attendance for a few guards
            guards = await db.guards.find({"agency_id": ag["id"]}, {"_id": 0}).to_list(6)
            for d in range(5):
                day = (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()[:10]
                for gd in guards[:4]:
                    st = ["PRESENT", "PRESENT", "PRESENT", "LATE", "ABSENT"][(d + guards.index(gd)) % 5]
                    await db.attendance.insert_one({
                        "id": _id("att"), "contract_id": ctr_id, "guard_id": gd["id"],
                        "guard_name": gd["name"], "date": day, "status": st, "method": "GPS Check-in",
                        "check_in": "08:02", "check_out": "20:05", "created_at": now_iso(),
                    })
            contract_made = True



# --------------------------- Editable content ---------------------------
ABOUT_CONTENT = {
    "heading": "GuardDekho.com",
    "tagline": "A technology-driven security services marketplace connecting customers with security agencies near their location.",
    "intro": [
        "GuardDekho.com is a technology-driven security services marketplace designed to make it easier for customers to discover and connect with security agencies near their location.",
        "Finding the right security agency can often be difficult because customers may not know which agencies operate nearby, what services they provide, or how to contact suitable providers.",
        "GuardDekho.com aims to solve this problem by bringing customers and security agencies together on one easy-to-use digital platform.",
        "Customers can search for security agencies based on their location and requirements, explore agency profiles and connect with suitable service providers.",
        "For security agencies, GuardDekho provides a digital marketplace to showcase their services, increase online visibility and connect with potential customers.",
    ],
    "vision": "To build a trusted technology-enabled marketplace for discovering and connecting with security service providers across India.",
    "mission": [
        "Make security agency discovery simple",
        "Help customers find agencies near their location",
        "Help security agencies increase digital visibility",
        "Make customer-agency communication easier",
        "Use technology to modernize security service discovery",
        "Create better opportunities for security agencies to grow their business",
    ],
    "founder_name": "Kuldeep Chaudhary",
    "founder_title": "Founder, GuardDekho.com",
    "founder_bio": [
        "Kuldeep Chaudhary is the Founder of GuardDekho.com.",
        "He is also an Information Technology IETE student and a young startup founder focused on bringing technology and marketplace innovation to the security services industry.",
        "His vision is to create a platform that provides a better experience for both customers and security agency owners by making it easier to find, connect and grow through technology.",
    ],
    "founder_experience": "Approximately 12 years of experience in the marketplace industry, with a business background spanning approximately 30 years in the security guard provider industry.",
    "founder_vision_statement": "Our vision is to make security service discovery simple, transparent and technology-driven, while helping security agencies connect with more customers and grow their businesses.",
    "customer_benefits": [
        "Find security agencies near your location",
        "Explore agency information",
        "Submit security requirements",
        "Connect with suitable agencies",
        "Save time searching through offline sources",
    ],
    "agency_benefits": [
        "Create a digital business presence",
        "Showcase security services",
        "Reach potential customers",
        "Increase local visibility",
        "Generate business enquiries",
        "Grow through technology",
    ],
    "verification_note": "Verified agencies/profiles are identified according to GuardDekho's applicable verification process.",
    "cta_heading": "Ready to get started with GuardDekho?",
    "cta_text": "Discover security agencies near you, or list your agency to reach more customers.",
}

CONTACT_CONTENT = {
    "company_name": "GuardDekho.com",
    "operated_by": "Operated by Vent Cure Hospitality LLP",
    "intro": "Have a security requirement? Looking for a security agency near you? GuardDekho.com helps customers discover and connect with security service providers.",
    "email": "ventcure2025@gmail.com",
    "phone": "+91 98983 52170",
    "whatsapp": "+91 98983 52170",
    "address": "215/Loha Bhavan, Near Old High Court, Income Tax, Navrangpura, Ashram Road, Ahmedabad - 380013",
    "form_enabled": True,
    "social": {"facebook": "", "instagram": "", "linkedin": "", "twitter": ""},
}

FAQ_SEED = [
    ("customer", "What is GuardDekho.com?", "GuardDekho.com is a technology-enabled marketplace that helps customers discover and connect with security agencies and security service providers based on location and requirements."),
    ("customer", "Can I find security agencies near my location?", "Yes. GuardDekho is designed to help users discover agencies operating in their required location."),
    ("customer", "What type of security services can I find?", "Depending on availability, users may find agencies providing security guards and related security services for homes, societies, offices, factories, warehouses, hotels, commercial properties, events and other requirements."),
    ("customer", "How can I contact a security agency?", "Open an agency profile and use the available contact or enquiry option to connect with the agency."),
    ("customer", "Are all agencies verified?", "Only agencies that have completed the applicable GuardDekho verification process are displayed with a \"Verified\" status."),
    ("customer", "Does GuardDekho directly provide security guards?", "GuardDekho is primarily a marketplace connecting customers with independent security agencies. The actual deployment of guards is handled by the respective service provider unless a specific GuardDekho service states otherwise."),
    ("customer", "Can I request security guards for my society?", "Yes, customers can submit their security requirements for residential societies and other properties, subject to service availability in their location."),
    ("customer", "Can businesses use GuardDekho?", "Yes. Businesses, offices, factories, warehouses, hotels, commercial properties and other organizations can use the platform to discover security service providers."),
    ("customer", "How is the security service price decided?", "Pricing is generally determined by the individual security agency based on factors such as number of guards, working hours, location, shifts, requirements and applicable commercial/statutory costs."),
    ("customer", "Does GuardDekho guarantee a particular agency or security guard?", "GuardDekho facilitates discovery and connection. Customers should review the agency's information, verification status and service terms before finalizing an agreement."),
    ("customer", "How can I report incorrect information?", "You can report incorrect, misleading or outdated information on an agency profile using the report option, and our team will review it."),
    ("agency", "Why should my agency join GuardDekho?", "GuardDekho provides security agencies with a digital marketplace to showcase their services and connect with potential customers."),
    ("agency", "Can I register my security agency?", "Yes. Security agencies can register on the platform subject to GuardDekho's registration and verification requirements."),
    ("agency", "Can I display my service locations?", "Yes. Agency profiles allow agencies to specify their operating locations."),
    ("agency", "Can I receive customer enquiries?", "Yes, registered agencies can receive customer enquiries through the marketplace functionality available to them."),
    ("agency", "Does GuardDekho guarantee leads?", "No. Registration or marketplace visibility does not guarantee enquiries or business. Lead opportunities may depend on customer demand, location, service offering and profile information."),
    ("agency", "How can my agency become verified?", "The agency must complete GuardDekho's applicable verification process and provide the required information/documents. The GuardDekho team can then review the submission."),
]


async def ensure_content(db):
    """Idempotent: seed editable About/Contact content and FAQs if missing."""
    if not await db.content.find_one({"id": "about"}):
        await db.content.insert_one({
            "id": "about", "draft": ABOUT_CONTENT, "published": ABOUT_CONTENT,
            "has_draft": False, "updated_at": now_iso(),
        })
    if not await db.content.find_one({"id": "contact"}):
        await db.content.insert_one({"id": "contact", **CONTACT_CONTENT, "updated_at": now_iso()})
    if await db.faqs.count_documents({}) == 0:
        for order, (cat, q, a) in enumerate(FAQ_SEED):
            await db.faqs.insert_one({
                "id": _id("faq"), "category": cat, "question": q, "answer": a,
                "order": order, "enabled": True, "created_at": now_iso(),
            })
