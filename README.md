# GuardX — India's Verified Security Services Marketplace

A production-style B2B marketplace connecting **Customers ↔ Verified Security Agencies ↔ Guards ↔ Technology Providers**.
Stack: **React + FastAPI + MongoDB**. Auth: **Emergent-managed Google OAuth** (session cookie + Bearer). Colors: navy + orange.

## 1. Architecture
- `frontend/` React SPA (Tailwind + shadcn/ui). Three portals: Customer, Agency, Admin, plus public marketing/SEO pages.
- `backend/` FastAPI (`server.py` routes, `ai.py` matching engine, `seed.py` demo data, `db.py` Mongo client). All routes under `/api`.
- MongoDB collections: users, user_sessions, agencies, agency_documents, guards, requirements, quotes, contracts, attendance, incidents, replacements, invoices, payments, reviews, notifications, messages, config, audit_logs.

## 2. Core Workflow
Post requirement → agencies notified → submit quotations → customer compares (+ AI match) → accept → digital contract (dual acceptance) → auto invoice → payment (simulated) → reviews.

## 3. Roles & Admin Setup
- Roles auto-assigned by email on first Google login. `ADMIN_EMAIL` in `backend/.env` gets `admin` + `customer`.
- Current admin: `kamal.17chaudhary@gmail.com`. To change, edit `ADMIN_EMAIL` and restart backend.
- Agencies: any logged-in user registers via `/agency` → gains `agency` role. Verification is **admin-controlled** (never automatic).

## 4. Environment Variables
Backend (`backend/.env`): `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS`, `EMERGENT_LLM_KEY` (AI matching), `ADMIN_EMAIL`.
Frontend (`frontend/.env`): `REACT_APP_BACKEND_URL`.

## 5. API (selected — all prefixed `/api`)
- Auth: `POST /auth/session`, `GET /auth/me`, `POST /auth/logout`, `POST /auth/active-role`
- Public: `GET /stats`, `/services`, `/cities`, `/agencies`, `/agencies/{id}`, `/pricing`
- Customer: `POST /requirements`, `GET /requirements/mine`, `GET /requirements/{id}/quotes`, `POST /requirements/{id}/match`, `POST /quotes/{id}/accept`, `GET /contracts/mine`, `POST /contracts/{id}/accept`, `GET /invoices/mine`, `POST /invoices/{id}/pay`, `POST /incidents`, `POST /replacements`, `POST /reviews`, `GET /dashboard/customer`
- Agency: `POST /agencies`, `GET/PUT /agencies/mine/profile`, `POST /agencies/documents`, `GET /leads`, `POST /quotes`, `GET /quotes/mine`, `GET/POST/PUT /guards`, `GET /contracts/agency`, `POST /invoices`, `POST /subscription/set`, `GET /dashboard/agency`
- Admin: `GET /admin/dashboard`, `/admin/agencies`, `POST /admin/agencies/{id}/verify`, `GET /admin/documents/pending`, `POST /admin/documents/{id}/review`, `GET /admin/users`, `GET /admin/analytics`, `GET/PUT /admin/config`

## 6. AI Matching (transparent + configurable)
`ai.py` scores agencies on location, category, manpower, experience, rating, compliance, response, price. Weights are admin-editable in Settings. `POST /requirements/{id}/match` also returns an LLM (claude-sonnet-4-6) recommendation summary.

## 7. Payments
Gateway-agnostic, **Razorpay-ready**. Settlement is currently **SIMULATED** (`POST /invoices/{id}/pay` marks PAID + records commission/payout/receipt). Stripe claimable sandbox is unavailable for India; add Razorpay keys to go live.

## 8. Testing
Backend suite: `cd /app/backend/tests && pytest -v` (44 tests, auth/RBAC/full workflow/admin). Session injection helper documented in `/app/auth_testing.md`.

## 9. Deployment
Managed via supervisor (backend:8001, frontend:3000). Use the Emergent Deploy flow. For self-host: containerize backend (uvicorn) + frontend (static build) behind a reverse proxy that routes `/api` → backend.

## 10. Security Checklist
- Role-based access control on every protected route ✓
- Session tokens (7-day expiry, httpOnly + Secure + SameSite=None) ✓
- KYC documents not publicly accessible; verification admin-gated ✓
- Audit logs on sensitive actions ✓
- No secrets hardcoded; all via env ✓
- (Roadmap) OTP login, rate limiting, encryption-at-rest, fraud detection

## 11. Mobile
Architecture is API-first; the same `/api` backend serves a future React Native / Flutter customer & agency app.
