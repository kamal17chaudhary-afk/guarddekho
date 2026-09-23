# GuardX Auth Testing Playbook (Emergent Google OAuth)

Auth is cookie/session based. `get_current_user` accepts `session_token` cookie OR `Authorization: Bearer <token>`.
DB name: read from backend/.env (`test_database`). Collections: `users`, `user_sessions`.

## Create a test session (choose role)
```
mongosh "$MONGO_URL" --eval '
use("test_database");
var uid = "user_test" + Date.now();
var tok = "test_session_" + Date.now();
db.users.insertOne({user_id: uid, email: "qa+"+Date.now()+"@guardx.in", name: "QA User",
  roles: ["admin","customer"], active_role: "customer", created_at: new Date().toISOString()});
db.user_sessions.insertOne({user_id: uid, session_token: tok,
  expires_at: new Date(Date.now()+7*864e5).toISOString(), created_at: new Date().toISOString()});
print("TOKEN="+tok); print("UID="+uid);
'
```
- For admin tests use roles ["admin","customer"].
- For agency tests: after creating the user, also insert an agency doc owned by uid (or call POST /api/agencies with the session), then roles get "agency".

## Backend API test
```
curl -s $BASE/api/auth/me -H "Authorization: Bearer $TOKEN"
curl -s $BASE/api/dashboard/customer -H "Authorization: Bearer $TOKEN"
```

## Browser test (inject cookie)
```
await page.context.add_cookies([{ "name":"session_token","value": TOKEN,
  "domain": "<preview-host>", "path":"/", "httpOnly": True, "secure": True, "sameSite":"None" }])
await page.goto(BASE + "/dashboard")
```

## Existing seeded data
- Demo customer email: demo.customer@guardx.in (has requirements, 1 active contract, invoices, attendance). To view as this customer, create a session with that user's existing user_id (look it up: db.users.findOne({email:"demo.customer@guardx.in"}).user_id).
- 8 seeded agencies (6 verified). Admin email in .env: kamal.17chaudhary@gmail.com.
