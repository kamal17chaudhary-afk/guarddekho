# GuardX — Product Requirements Document (PRD)

## Original Problem Statement
Build a complete security services marketplace ("GuardX", formerly SecureLink India) — India's verified security services marketplace connecting Customers, Verified Security Agencies, Guards and Technology Providers. Similar to Urban Company/IndiaMART but for private security. Three interfaces (Customer, Agency, Admin), full quotation→contract→payment workflow, verification, guard/attendance management, incidents, emergency replacement, AI matching, reviews, subscriptions, notifications, analytics. Navy + orange branding.

## User Choices (locked)
- Auth: Emergent-managed Google OAuth
- AI matching: rule-based scoring + LLM (Claude) recommendations
- Payments: Razorpay-ready + gateway-agnostic (Stripe India sandbox unavailable) → simulated settlement for MVP
- Maps: city/pincode filter for MVP (interactive map deferred; needs key)
- Rich demo data seeded
- Company: GuardX; colors navy blue + orange

## Architecture
React SPA + FastAPI + MongoDB. Backend: server.py (routes), ai.py (matching), seed.py (demo), db.py. Session-cookie auth (also Bearer). Admin gated by ADMIN_EMAIL (kamal.17chaudhary@gmail.com).

## Personas
- Customer (societies, hotels, hospitals, factories, offices, events, individuals)
- Security Agency (owner/operator)
- Platform Admin

## Core Requirements (static)
Registration, agency verification (admin-controlled), requirement posting, agency search + filters, quotation submission & comparison, AI matching, contract management, invoice/payment, guard & attendance management, incidents, emergency replacement, reviews, subscriptions, notifications, admin dashboard & analytics, legal pages.

## Implemented (2026-06)
- ✅ Public site: Home (hero+search+live stats), Services, Agencies search + compare, Agency profile, Pricing, How It Works, For Agencies/Businesses, About, Contact, FAQ, 7 legal pages
- ✅ Google OAuth login + role-based routing (customer/agency/admin)
- ✅ Customer portal: dashboard, multi-step requirement form, requirements list, quotation comparison + AI match, contracts + digital acceptance + attendance + reviews, invoices + simulated payment, incidents, emergency replacements
- ✅ Agency portal: onboarding/registration, dashboard, leads (with match score), quote submission, guards CRUD + status, contracts (accept + raise invoice), invoices/payouts, profile edit + document upload + subscription plans
- ✅ Admin panel: KPI dashboard, verification queue (agency + documents), agencies management, users, analytics (charts), settings (commission + matching weights + plan pricing)
- ✅ AI matching engine (rule-based + LLM), notifications, audit logs, rich seed data
- ✅ Backend fully tested (44/44 pytest)

## Changelog
- 2026-06: Shipped 3 features (100% tested, no regressions): **Lead Contact Reveal** — customer phone/email masked in agency Leads/requirement views until that agency submits a quote (owner & admin always see full); **Report Profile** — public (no-login) report button on agency profiles → new Admin "Reports" review queue (Reviewed/Dismissed); **Enquiry Alerts** — each contact enquiry fires a fire-and-forget email to ventcure2025@gmail.com via Emergent-managed Resend (`email_service.py`), never blocking the API.
- 2026-06: Added editable public content system — **About Us**, **Contact Us**, **FAQ** pages now dynamic from DB with a full **Admin editing suite**: About (Save Draft → Preview → Publish), Contact info, FAQ CRUD + reorder + publish/unpublish + search, and an **Enquiries inbox**. Seeded via idempotent `ensure_content()`.
- 2026-06: Fixed quote-acceptance flow tests to self-seed a QUOTED requirement (44/44 pass). Optimized `/admin/requirements` and `/admin/documents/pending` N+1 queries. Deployment readiness check: PASS, no blockers.

## Backlog (P1/P2)
- P1: Razorpay live integration (keys), customer↔agency chat UI (backend messages exist), attendance QR/GPS capture UI, SEO location landing pages
- P1: OTP login option, rate limiting, document file upload to object storage (currently URL placeholder)
- P2: Interactive India map, WhatsApp/SMS notifications, CCTV/biometric integrations, predictive analytics, featured-agency purchase flow, mobile apps (React Native/Flutter)

## Known MVP Notes
- Payment settlement is SIMULATED (no real gateway).
- Document uploads store a placeholder URL (object storage integration is P1).
- Interactive map deferred; city/pincode filtering implemented.

## Next Tasks
1. Wire Razorpay (collect keys) for real payments
2. Add object storage for KYC/document uploads
3. Build customer↔agency chat UI on top of existing messages API
4. Generate dynamic SEO location landing pages
