# GuardDekho.com — Phase 1 Production Repair Plan

A targeted repair of four production defects on the existing GuardDekho.com codebase (React + FastAPI + MongoDB). No rebuild, no duplicate pages/DB/auth, no new modules — only the real root causes are fixed in the existing files.

## Who this is for
The GuardDekho operations/admin team (Vent Cure Hospitality LLP) and registering security agencies who are currently blocked by: missing registration emails, unopenable documents, admin session errors, and inconsistent "Register Your Agency" navigation.

## Scope guardrails
- Edit existing routes/components only. No new auth system, no new databases, no parallel registration page.
- Database changes are additive and backfilled idempotently at startup. No destructive migration.
- A successful Agency registration (DB write) is never reversed by an email or upload failure.

---

## ISSUE 1 — Agency registration email notification

**Root cause**
`POST /api/agencies/signup` (server.py ~L917) and `POST /api/agencies` (~L964) create the agency and an in-app admin notification via `notify_admins()`/`notify()`, but **never send any email**. `email_service.py` only defines `send_enquiry_alert` and `send_lead_forward_email` — there is no agency-registration email at all.

**Existing modules involved**
- `backend/server.py` → `agency_signup`, `register_agency`
- `backend/email_service.py` → shared `_send_email` + `_assert_safe_email`
- Env: `EMERGENT_EMAIL_KEY`, `ENQUIRY_ALERT_EMAIL` (admin inbox), `EMAIL_FROM_NAME`

**Exact changes**
1. `email_service.py`: add two functions reusing the existing safe `_send_email`:
   - `send_agency_registration_admin_alert(agency, owner_email)` → to the configured admin inbox.
   - `send_agency_registration_confirmation(owner_email, agency, reference_id)` → to the agency owner.
   - Admin recipient = `os.environ.get("AGENCY_ALERT_EMAIL") or ENQUIRY_ALERT_EMAIL` (configurable, not hard-coded). Confirmed inbox: `ventcure2025@gmail.com`.
   - Both wrapped in try/except with `logger.error(...)` on failure; they never raise.
2. `server.py`: after the agency document is successfully inserted (in both `agency_signup` and `register_agency`), trigger both emails (non-blocking, failures logged, DB write already committed).
3. Registration failures (validation, duplicate email, DB error) continue to return a meaningful HTTP error to the client; success is returned only after the DB insert succeeds.

**Env / config**: Optional `AGENCY_ALERT_EMAIL` (falls back to `ENQUIRY_ALERT_EMAIL`). Requires `EMERGENT_EMAIL_KEY` present in production.

**Migration**: None.

---

## ISSUE 2 — Agency document upload / storage + admin access

**Root cause (two real defects)**
1. **Admin cannot open documents.** `AdminVerification.jsx` renders the document *type as plain text* with Approve/Reject buttons but **no preview/download link** (the `Eye` icon is imported and unused). `AdminAgencies.jsx` has no agency-detail view and no document list at all. So even though uploads via `/api/uploads` are stored in persistent Emergent object storage correctly, the admin UI never exposes a working link to open them.
2. **Documents are publicly exposed.** `GET /api/files/{path}` (server.py ~L1065) serves any stored object with **no authentication** — PSARA/GST/PAN/KYC files are reachable by anyone with the URL.

**Existing modules involved**
- Upload (persistent, already correct): `server.py` `POST /api/uploads` → `storage.put_object` → `db.files` record → returns `{id, path, url}`.
- Doc record: `server.py` `POST /api/agencies/documents` (DocIn) → `db.agency_documents`.
- Serve: `server.py` `GET /api/files/{path}`.
- Admin UI: `AdminVerification.jsx`, `AdminAgencies.jsx`; owner UI: `AgencyProfileEdit.jsx`; register: `AgencyRegister.jsx`.

**Exact changes**
_Backend_
1. Tag stored objects: `/api/uploads` accepts an optional `kind` form field (`"logo"`/`"document"`, default `"image"`) and saves `kind` + (for documents) `agency_owner_user_id` on the `db.files` record.
2. Lock down public serving: `GET /api/files/{path}` serves **only** non-document files (logos/images). If the matched record is a document → 404 (no public exposure).
3. New authenticated document endpoint: `GET /api/files/doc/{file_id}` — requires a valid session; authorizes if the requester is **admin** OR the **owning agency** (file owner / owner of the doc's agency). Streams the object with its content-type. (Cookie is sent automatically on same-origin navigation.)
4. New admin endpoint: `GET /api/admin/agencies/{agency_id}/documents` (admin-only) → returns all of an agency's documents (not just pending), each with a secure `view_url = /api/files/doc/{file_id}`.
5. Link doc records to files: `POST /api/agencies/documents` also stores `file_id` (frontend will send `up.data.id`).

_Frontend_
6. `AgencyRegister.jsx`: pass `kind: "document"` when uploading docs and `kind: "logo"` for the logo; send `file_id` to `/api/agencies/documents`.
7. `AdminVerification.jsx`: add a **View** link (opens the secure doc URL in a new tab) on each pending-document row.
8. `AdminAgencies.jsx`: add a **View details** action per agency opening a modal that lists the agency's documents (via the new admin endpoint) with View/Download links and status.
9. `AgencyProfileEdit.jsx`: point existing document preview links at the secure `/api/files/doc/{file_id}` endpoint.

**Env / config**: None (uses existing `EMERGENT_LLM_KEY` for object storage).

**Migration (idempotent, startup)**: `ensure_document_links()` —
- Mark every `db.files` record whose `storage_path` is referenced by any `agency_documents.file_path` as `kind="document"` (+ set `agency_owner_user_id`); all other existing files default to `kind` image/logo (public).
- Backfill `file_id` on existing `agency_documents` by matching `file_path` → `db.files.storage_path`.
This protects already-uploaded documents and makes legacy records openable by admin.

---

## ISSUE 3 — Admin session / 401 / 403 (preview + custom domain)

**Root cause analysis (confirmed + to verify against production)**
- **Confirmed (code):** The frontend has **no 401/403 handling**. `api.js` is a bare axios instance; pages catch errors and show a generic `toast.error("Failed")` (e.g. `AdminAgencies.setStatus`). So an expired session surfaces as "Failed" with no re-login path.
- **Confirmed (code):** CORS is configured as `allow_origins=["*"]` **with** `allow_credentials=True` (server.py ~L1805). This combination is invalid for cookie-credentialed cross-origin requests — browsers reject `Access-Control-Allow-Origin: *` when credentials are included. It happens to work when frontend and API share an origin, but breaks on a custom domain if the API host differs or on www/apex mismatch.
- **Confirmed (code):** Session cookie is set host-only (`secure=True, samesite="none", path="/"`, no `Domain`). If the site is reached on both `guarddekho.com` and `www.guarddekho.com`, a cookie set on one host is not sent to the other → 401.
- **To verify against production (no values exposed):** whether `ADMIN_EMAIL` / `ADMIN_PASSWORD` secrets are set correctly in the deployed environment. A 403 "insufficient role" means the logged-in admin account lacks the `admin` role — which occurs if `ADMIN_EMAIL` is missing/different in production (seeding + login auto-grant never fire).

**Existing modules involved**
- `backend/server.py` → `get_current_user`, `create_session`, CORS middleware, `ensure_admin`.
- `frontend/src/lib/api.js`, `frontend/src/context/AuthContext.jsx`.

**Exact changes**
1. **CORS fix:** prefer **explicit configured origins** from `CORS_ORIGINS` (e.g. `https://guarddekho.com`, `https://www.guarddekho.com` if used, and the required Emergent preview origin) with `allow_credentials=True`. Only if the platform requires dynamic preview origins, fall back to the safest supported credential-compatible configuration (origin-reflect regex) rather than an unrestricted `*`+credentials combination. Credentialed requests must work on both preview and the custom domain.
2. **Friendly auth errors (frontend):** add a single centralized axios response interceptor in `api.js` (no per-page auth logic):
   - `401` → toast **"Your session has expired. Please log in again."**, clear user, redirect to `/login` (guarded against loops; the silent `/auth/me` probe does not redirect).
   - `403` → toast **"You don't have permission to perform this action."**, **keep the user logged in** (no redirect). The backend's real 403 reason is preserved in logs. 401 and 403 are treated distinctly.
3. **Diagnose the underlying cause, not just mask it:** `get_current_user` already returns precise 401 reasons (no token / invalid / expired); keep these so logs show the real cause. Add a **sliding session refresh** — extend `expires_at` on each authenticated request — so active admins aren't logged out mid-session.
4. **Cookie/host consistency:** keep `SameSite=None; Secure; Path=/`. Document that the app must be served on one canonical host; recommend a www→apex (or apex→www) redirect at the platform/DNS layer so the session cookie is always sent. (No code can set this; flagged as a config action.)
5. **Production secret verification (no values shown):** before live testing, verify via the deployment/environment step that each of `EMERGENT_EMAIL_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ENQUIRY_ALERT_EMAIL`, `EMERGENT_LLM_KEY` is **Configured / Missing / Invalid**, and report exactly which (if any) needs updating and the setting to change.

**Env / config**: Set `CORS_ORIGINS` to the live origin(s) in production (or keep `*` now handled safely via regex). Verify the five secrets above.

**Migration**: None.

---

## ISSUE 4 — "Register Your Agency" navigation / auto-scroll + global in-page scroll UX

**Root cause**
- Every "Register" CTA routes to the dedicated `/register-agency` (alias `/agency/register`) page, which is correct, but the global scroll reset in `App.js` (~L65) uses `behavior: "instant" in window ? "instant" : "auto"` — `"instant" in window` is always false, so the intended instant jump never applies. On navigation the new page can retain scroll offset, so the form does not reliably appear at the top.
- The register page does not focus the first field on open, and there is no shared, header-offset-aware helper for CTAs that jump to a section within the current page (sticky header is `h-28` ≈ 112px, so native anchor jumps hide content behind it).

**Existing modules involved**
- `frontend/src/App.js` (`AppRouter` scroll effect), `frontend/src/pages/agency/AgencyRegister.jsx`, CTA sources in `PublicNav.jsx`, `Marketing.jsx` (For Agencies / About / Contact), `Login.jsx`.

**Exact changes**
1. Fix the `App.js` scroll-to-top to a correct instant scroll on every route change (works for direct URL, refresh, back/forward).
2. `AgencyRegister.jsx`: on mount, scroll to top and focus the first input so the form is immediately usable (desktop, Android, tablet).
3. Audit all "Register Your Agency" CTAs so each navigates to `/register-agency`; keep a single registration page (no duplicates).
4. Add a small reusable `scrollToSection(id)` helper that accounts for the sticky-header offset, and use it for any CTA that targets a section on the current page — satisfying the general UX rule that selected content is brought into view without manual scrolling.

**Env / config**: None. **Migration**: None.

---

## Testing plan (each issue independently; live GuardDekho workflow)
- **A — Email:** Submit a new agency registration → assert DB record created → in-app admin notification present → admin alert email send attempted/logged → owner confirmation email send attempted/logged. Verify backend trigger (logs/mocked send), not just the frontend toast. Confirm a forced email failure does not delete the saved agency.
- **B — Documents:** Upload a real PDF + image during registration → confirm stored in persistent object storage with a valid `file_id` → admin opens it via the secure View link (preview + download) → confirm the public `/api/files/{path}` path is **blocked** for documents (403/404) and still serves logos → confirm a non-owner/non-admin cannot fetch a document.
- **C — Admin session (explicit acceptance criteria):** Exercise, in order: (1) admin login, (2) refresh, (3) admin navigation, (4) admin agency edit, (5) admin settings save, (6) admin verification action, (7) session persistence across the above, (8) 401 handling, (9) 403 handling, (10) re-login after an expired session.
  - **401** → UI shows exactly "Your session has expired. Please log in again." and redirects to `/login`.
  - **403** → UI shows exactly "You don't have permission to perform this action." and the user stays logged in (no redirect).
  - A 403 must **never** be classified or messaged as an expired session.
  - For every 401/403 encountered during testing, record the **actual backend reason** (e.g. no token / invalid session / session expired / insufficient role) from logs/response detail, so the real cause is proven rather than masked.
- **D — Register navigation:** Click every Register CTA on desktop + mobile/tablet → form opens at top with first field focused, no manual scroll; verify direct URL, refresh, browser back/forward.
- Automated verification runs through the testing agent after implementation; production secrets verified via the deployment step before live testing.

## Rollback / recovery
- All DB changes are additive with idempotent startup backfill — safe to re-run; no data deleted.
- Document lock-down adds a new authenticated endpoint; the public endpoint continues serving logos, so logos never break.
- Email and upload failures are logged and non-blocking; they never roll back a saved registration.
- If any change misbehaves in production, revert to the previous deployment via the platform **rollback** (free, no code reset).

## Implementation phases
- **Phase 1 (now):** The four fixes above + production secret verification + full testing. This is the only phase being built now.
- **Phase 2 (later, not now):** Real payment gateway (replace simulated payouts); Customer ↔ Agency chat before contract acceptance.
- **Phase 3 (later, not now):** SMS/WhatsApp lead alerts; guard attendance (QR/GPS); advanced AI features.

## Assumptions
- Admin registration-alert email goes to `ventcure2025@gmail.com` (existing enquiry inbox), configurable via env; owner confirmation goes to the email used at registration.
- Agency verification documents (PSARA, GST, PAN, KYC, address proof, other) become private — admin + owning agency only; logos/profile images stay public.
- The 401 message is exactly "Your session has expired. Please log in again." (redirects to login); the 403 message is exactly "You don't have permission to perform this action." and keeps the user logged in. 401 and 403 are handled distinctly.
- CORS uses explicit production origins (guarddekho.com, www if used, Emergent preview) with credentials; a credential-safe reflect fallback is used only if the platform needs dynamic preview origins.
- The live app is served over HTTPS; `SameSite=None; Secure` cookies are retained. A single canonical host (www or apex) is assumed; a host redirect is recommended at the DNS/platform layer and is not a code change.
- Session length stays 7 days with sliding refresh on activity.
- No change to the opaque session-cookie auth model (not switching to JWT) and no change to existing working flows (customer, agency portal, lead management).
