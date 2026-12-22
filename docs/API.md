# API

Use /api/v1 as the prefix. Attach a Firebase bearer ID token. Health and readiness are unauthenticated. In development use /docs for the generated contracts.

| Purpose | Routes |
|---|---|
| Identity | GET or PATCH /me, GET /quota, /me/status, /competition, /competition/stats |
| Upload | POST /uploads/init with size_bytes, PUT /uploads/{id}/chunks/{n} with zero-based binary chunks, POST /uploads/{id}/complete |
| History | GET /submissions, /submissions/{id}, /submissions/{id}/report, /submissions/{id}/logs |
| Rankings | GET /leaderboard, /leaderboard/me, /results |
| Messages | GET /announcements, /notifications and POST /announcements/{id}/read or /notifications/{id}/read |
| Administration | GET /admin/overview, /admin/data/{section}, /admin/cases/{id}/evidence |
| Changes | POST /admin/action/{section}/{target}/{action}, /admin/announcements or /admin/shortlists |
| Roles | GET, PUT or DELETE /admin/admins with `email`, `reason`, `confirmation` and `role` (`admin` or `owner`) |
| Mentors | POST /admin/mentors/import (CSV text, optional replace), GET /admin/mentors/summary, GET, PUT or DELETE /admin/mentors/user/{uid} |

POST /uploads/init refuses before any bytes are sent: 409 when the student already has a submission in progress and 429 when the quota is used up. Completion returns 202 on acceptance. Repeating completion on the same ID recovers the original ID. Missing chunks return 409. Poll clients use If-None-Match. GET /me and PATCH /me include `mentor` (name, email, phone or null). GET /admin/admins returns `locked` (the primary owner), `owners`, `admins` and `manage_owners`; only the primary owner may grant or remove Owner. GET /competition and /competition/stats include `leaderboard` with `open` and `opens_at` (Unix seconds, 0 when not scheduled). While it is closed, /leaderboard returns an empty list and /leaderboard/me null for students; admins get the full rows. The owner-only settings `leaderboard` (0 or 1) and `leaderboard_opens` (days from now) control it. Role checks return 404 for students entering admin routes. The admin record endpoint accepts q, offset and export. GET /competition/stats includes `portal`, the page the CLI opens for login, or null when PORTAL_URL is unset in development.

## Python SDK

The CLI and Python client use the portal's student routes with an SDK access token. That token reaches only the student routes in SDK_ROUTES: profile, competition, quota, rankings, status, submissions with reports and logs, messages, results, dataset links and SDK sessions. Admin routes refuse it. SDK access is restricted to students, and the CLI can complete a missing profile after its first login. All paths below use the same /api/v1 prefix.

| Action | Route |
| --- | --- |
| Start a browser login, returning device, code and portal | POST /sdk/start |
| Approve or deny in the portal; `loopback: true` returns a one-time grant | POST /sdk/approve |
| Exchange an approval with its grant, or renew access | POST /sdk/exchange and POST /sdk/refresh |
| List or revoke from the portal or CLI | GET /sdk/sessions and DELETE /sdk/sessions/{sid} |
| Create a Colab credential | POST /sdk/colab |
| End the current SDK session | POST /sdk/logout |
| Request a temporary training link | GET /sdk/dataset |
| Manage training releases as Owner | GET and POST /admin/datasets |
| Resume an upload | GET /uploads/{key} |
