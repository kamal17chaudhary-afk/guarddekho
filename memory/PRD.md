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
- 2026-06: **Phase 1.1 — Agency Management + Package Master + Marketplace Control** (100% tested — backend 13/13 pytest `tests/test_phase_1_1.py`, frontend TESTS 1–11 + regression all PASS, zero issues).
  - **Package Master** (new `packages` collection, DB-backed, admin-managed): `GET /api/packages` (public active), `GET/POST/PUT /api/admin/packages`, `POST /api/admin/packages/{id}/status` (activate/deactivate/archive; archive of an in-use package auto-downgrades to INACTIVE so references never break). Code/slug immutable after create; display name/price/features all DB-driven — no hardcoded FREE/PRO/PREMIUM logic. `/pricing` + agency Subscription tab now render dynamically; `highlight` flag drives "Most Popular". New admin UI `AdminPackages.jsx` at `/admin/packages`.
  - **Agency Management** (`AdminAgencyDetail.jsx` at `/admin/agencies/:id`): company info, city/service areas, verification + **admin_verification_score (0–5)** + notes (separate from customer `rating`/`reviews_count`), documents (secure view), package assign/change, listing controls, subscription history, activity log. Endpoints: `GET /api/admin/agencies/{id}/detail`, `POST .../score`, `POST .../assign-package`, `POST .../listing`. Enriched `GET /api/admin/agencies` (is_listed, listing_state, reviews_count, score). Rewritten `AdminAgencies.jsx` table with filters (city, verification, package, listing, featured).
  - **Subscription ledger** (new `agency_subscriptions` collection) with **historical price snapshots** — changing the Package Master never rewrites past subscriptions; `_assign_package()` snapshots price/billing/commission, supersedes prior active. `set_subscription` decoupled from `featured`.
  - **Marketplace listing control**: composite `listing_eligibility()` = listing_enabled AND not suspended AND VERIFIED AND subscription ACTIVE. Public `GET /api/agencies` returns only eligible; admin sees reasons. `featured` is a separate admin toggle (no auto-feature by plan).
  - **SEO / profiles**: agency `slug` (unique, backfilled); `agency_detail` resolves id-or-slug; public profile canonical uses slug; `noindex,nofollow` on ineligible profiles, `index,follow` on eligible; LocalBusiness JSON-LD; dynamic `GET /api/sitemap-agencies.xml` + robots.txt reference.
  - **Migration** `ensure_phase11()` (idempotent, additive): seeds packages from legacy plans, backfills agency fields (listing_enabled, suspended, admin_verification_score, subscription_status, package_code/id, slug). No data deleted.
- 2026-06: **Phase 1 Production Repair** (4 defects, 100% tested — backend 12/12 pytest `tests/test_phase1_repair.py`, frontend Playwright all pass).
  1. **Agency registration emails**: `email_service.py` gains `send_agency_registration_admin_alert` (to `AGENCY_ALERT_EMAIL` → falls back to `ENQUIRY_ALERT_EMAIL`) + `send_agency_registration_confirmation` (to owner). Both fired non-blocking via `asyncio.create_task` in `agency_signup` and `register_agency`; a failed send never rolls back the saved agency.
  2. **Document privacy + admin access**: `/api/uploads` tags files with `kind` (logo/image public, document private) + `agency_owner_user_id`; new authenticated `GET /api/files/doc/{file_id}` (admin OR owner → 200, non-owner → 403, unauth → 401); public `GET /api/files/{path}` now 404s document-kind files; new admin `GET /api/admin/agencies/{id}/documents`; `pending_documents` returns `view_url`; docs store `file_id`. Idempotent `ensure_document_links()` startup migration links legacy docs + marks their files private. Frontend: AdminVerification per-row View link, AdminAgencies per-agency View-details modal, AgencyRegister/ProfileEdit send kind+file_id and open docs via secure URL.
  3. **Admin session 401/403**: fixed invalid `allow_origins=["*"] + credentials` CORS (now explicit `CORS_ORIGINS` or credential-safe origin-reflect regex); sliding 7-day session refresh in `get_current_user`; centralized axios interceptor in `src/lib/api.js` — 401 → exact toast "Your session has expired. Please log in again." + redirect to /login (skips silent /auth/me probe); 403 → exact toast "You don't have permission to perform this action." with NO redirect; distinct handling.
  4. **Register navigation + scroll**: fixed `App.js` scroll-to-top (`window.scrollTo(0,0)` on route change); AgencyRegister scrolls to top + focuses first field on mount; all Register CTAs resolve to the single register page.
- 2026-06: **SEO & Google Indexing fix** — per-route Seo component, robots.txt, sitemap.xml, Organization/WebSite JSON-LD, canonical + OG/Twitter, crawlable noscript fallback.
- 2026-06: **Agency Registration + real file uploads** (100% tested). New `/agency/register` multi-section form (basic, business/PSARA/licence, address, service areas, services multi-select, manpower breakdown, logo) wired to POST /api/agencies with expanded fields; entry CTAs on For-Agencies/About/Contact/Login. Real **Emergent object storage** (`storage.py`) for logo + verification documents via POST /api/uploads + GET /api/files/{path}; Agency Profile Edit now supports logo upload/replace and document upload/preview/delete (soft-delete). Verified badge stays gated behind admin approval (verification_status PENDING on register).
- 2026-06: Homepage search fix (substring matching), enlarged logo, Lead Channels (email).
- 2026-06: **Admin Lead Forwarding & Distribution System (Phase 1)** shipped (100% tested).
- 2026-06: **Quote Lead Counter** (agency Leads show "X agencies have already quoted"/"Be the first to quote") and **Report Auto-Flag** ("Under Review" badge on agency profiles at >=3 open reports, stays visible/searchable). Both tested.
- 2026-06: Lead Contact Reveal, Report Profile, Enquiry Alerts (Resend) shipped (100% tested).
- 2026-06: Editable About/Contact/FAQ + Admin editing suite + Enquiries inbox.
- 2026-06: Fixed quote-acceptance tests (44/44), N+1 query optimizations, deployment readiness PASS.

## Roadmap
- Phase 2 (Lead Mgmt): Lead Analytics dashboard (by city/service/status, agency response rates), granular Lead Manager permission scoping, optional email/SMS/WhatsApp lead channels, paid-leads/credits monetization.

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
