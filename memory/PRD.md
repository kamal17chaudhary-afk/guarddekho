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
- 2026-06: **SEO & Google Indexing fix** — Added dependency-free `Seo` component (`src/components/Seo.jsx`) managing per-route title, meta description, canonical, robots(index,follow), Open Graph + Twitter cards and per-page JSON-LD. Applied to Home, Agencies (city-aware), Services, Pricing, AgencyProfile (LocalBusiness LD), AgencyRegister, How It Works, For Agencies, For Businesses, About, Contact, FAQ (FAQPage LD). Enriched `public/index.html` with Organization + WebSite(SearchAction) structured data, canonical, OG/Twitter, and a crawlable `<noscript>` fallback with internal links. Added `public/robots.txt` (allows public, disallows auth/admin, sitemap ref) and `public/sitemap.xml` (core pages + legal + 10 city landing URLs). Homepage hero now states the marketplace definition verbatim. Canonical base = https://guarddekho.com.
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
