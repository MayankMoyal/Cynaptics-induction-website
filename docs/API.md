# API

Use /api/v1 as the prefix. Attach a Firebase bearer ID token. Health and readiness are unauthenticated. In development use /docs for the generated contracts.

| Purpose | Routes |
|---|---|
| Identity | GET or PATCH /me, GET /quota, /me/status, /competition |
| Upload | POST /uploads/init with size_bytes, PUT /uploads/{id}/chunks/{n} with zero-based binary chunks, POST /uploads/{id}/complete |
| History | GET /submissions, /submissions/{id}, /submissions/{id}/report, /submissions/{id}/logs |
| Rankings | GET /leaderboard, /leaderboard/me, /results |
| Messages | GET /announcements, /notifications and POST /announcements/{id}/read or /notifications/{id}/read |
| Administration | GET /admin/overview, /admin/data/{section}, /admin/cases/{id}/evidence |
| Changes | POST /admin/action/{section}/{target}/{action}, /admin/announcements or /admin/shortlists |
| Roles | GET, PUT or DELETE /admin/admins |
| Mentors | POST /admin/mentors/import (CSV text, optional replace), GET /admin/mentors/summary, GET, PUT or DELETE /admin/mentors/user/{uid} |

Completion returns 202 on acceptance. Repeating completion on the same ID recovers the original ID. Missing chunks return 409. Poll clients use If-None-Match. GET /me and PATCH /me include `mentor` (name, email, phone or null). Role checks return 404 for students entering admin routes. The admin record endpoint accepts q, offset and export.

## Python SDK

The CLI and Python client use the portal's submission and ranking routes. SDK access is restricted to registered students. All paths below use the same /api/v1 prefix.

| Action | Route |
| --- | --- |
| Start a browser login | POST /sdk/start |
| Approve or deny in the portal | POST /sdk/approve |
| Exchange an approval or renew access | POST /sdk/exchange and POST /sdk/refresh |
| List or revoke from the portal | GET /sdk/sessions and DELETE /sdk/sessions/{sid} |
| Create a Colab credential | POST /sdk/colab |
| End the current SDK session | POST /sdk/logout |
| Request a temporary training link | GET /sdk/dataset |
| Manage training releases as Owner | GET and POST /admin/datasets |
| Resume an upload | GET /uploads/{key} |
