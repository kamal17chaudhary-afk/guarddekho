# GuardDekho.com — Production Deployment & Go-Live Configuration

Take the fully-tested Preview build (Phase 1 repair + SEO + Phase 1.1 agency/package/listing control) live on the custom domain.
This is a configuration and go-live step, not new product work — the application itself is already built and verified.

## Who it's for
Vent Cure Hospitality LLP's operations/admin team, the registering security agencies, and customers searching for verified agencies — all of whom will now use the live guarddekho.com instead of the preview URL.

## Core features and experience
Everything already verified in Preview goes live as-is:
- Public marketplace, agency search, agency registration with document upload, customer dashboard, agency portal, admin panel (lead management, agency management, Package Master, verification, listing control).
- The go-live adds only the production settings that make these work correctly on the real domain:
  - The site is reachable on **both** `https://guarddekho.com` and `https://www.guarddekho.com`, with one chosen as the canonical address and the other redirecting to it, so links, logins and SEO all resolve to a single clean URL.
  - Cross-origin security (CORS) is **locked to those two domains** rather than left open, so browser sessions/cookies work on the live site and nowhere unauthorized.
  - The admin account `kamal.17chaudhary@gmail.com` is confirmed working on production (login succeeds, admin role present).
  - Registration/enquiry alert emails continue going to `ventcure2025@gmail.com`.
  - Documents stay private, sessions persist, and 401/403 handling behaves as tested.

## User flow
1. A visitor goes to guarddekho.com (or www), always lands on the one canonical address.
2. Customers browse/search agencies and post requirements; agencies register and upload documents; both receive the expected emails.
3. The admin signs in on the live domain and manages agencies, packages, verification and marketplace listing exactly as in Preview.
4. Search engines read the live canonical URLs, robots.txt and sitemaps (including the dynamic agency sitemap).

## UI/UX feel
No visual changes. The live site looks and behaves identically to the approved Preview build; only the address and backend configuration change.

## Implementation phases
- **Phase 1 (now):** Deploy the current Preview build to production; set `CORS_ORIGINS` to `https://guarddekho.com,https://www.guarddekho.com`; set the canonical/`PUBLIC_SITE_URL` to the chosen primary domain; confirm production secrets are present and correct (`ADMIN_EMAIL`/`ADMIN_PASSWORD` for kamal, `EMERGENT_EMAIL_KEY`, `ENQUIRY_ALERT_EMAIL`=ventcure2025@gmail.com, `EMERGENT_LLM_KEY`); verify the live site: admin login, agency registration + email, document privacy, marketplace listing, canonical/robots/sitemaps.
- **Phase 2 (later):** Point the real DNS at the deployment and finalize the www↔apex redirect + SSL at the domain/platform layer (requires the user's DNS access); re-verify canonical and cookie behaviour on the live domain.
- **Phase 3 (later):** Submit sitemaps in Google Search Console and monitor indexing; no code changes.

## Assumptions
- Production serves on **both** `guarddekho.com` and `www.guarddekho.com`; **apex `https://guarddekho.com` is treated as the canonical** target and `www` redirects to it (canonical, sitemaps and OG tags already use the apex form).
- `CORS_ORIGINS` is set to exactly those two origins (plus the Emergent live/preview origin as needed for the platform), replacing the open auto-reflect fallback.
- The production admin is the existing `kamal.17chaudhary@gmail.com`; its password already set in production is reused (not reset here).
- Alert emails keep going to `ventcure2025@gmail.com` (default), as no alternate inbox was given.
- The actual DNS record changes and SSL/redirect at the registrar/platform layer are a user/platform action outside the code; if DNS is not yet pointed, the app still goes live on the Emergent-provided URL and the custom domain attaches once DNS resolves.
- No feature, data-model or visual changes are part of this step; it is deploy + production config + live verification only.
