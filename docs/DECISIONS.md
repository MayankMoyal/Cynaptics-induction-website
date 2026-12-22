# Implementation decisions

The original build brief is archived with the external testing environment. The repository root contains the application.

## Identity

Production and CI target Python 3.12. The Windows development environment uses an existing 3.11 installation and inherits its site packages. New test dependencies are isolated in .dev. Do not use that environment for unrelated tools. Pip reported conflicts involving CrewAI, Databricks and OpenTelemetry. The earlier workspace Python 3.12 installation remains untouched.

The Firebase Admin SDK verifies tokens. Emulator mode is restricted to development. The local Compose stack binds the emulator and API to loopback. Never expose this stack to students. Admin seed entries are inserted in the same transaction as the first-start marker. Role checks use SQLite on every request. Administrator changes and audit records commit together. Triggers prevent accidental updates and deletes, but cannot protect against a database owner.

## Verification

Run `python -B -m pytest -p no:cacheprovider` from backend with the test dependencies installed in an isolated environment. Use uv for new Python installations. Local Compose startup and the emulator sign-in smoke test passed for institute and lookalike domains.

## Fairness

Never change CYNAPTICS_NAMESPACE during a competition. The demo default is 22c44d5b-8cca-4622-9d62-10c965b8b518. Use the same namespace in the checker and server. Freeze the starter submission before opening uploads. With one in-flight job allowed, a burst from one person can accept only one job. Tests finish the job between bursts and check the rolling ceiling separately.

The provisional public/private split is half by seeded image-ID order. Wrong-answer agreement uses all images where either model erred as the denominator. Two perfect models have no shared mistakes and get zero for this measure.

## Interface

Figma node 2:552 was visible via the shared browser link. Inspection was unavailable. The organiser approved creative interpretation. The cyan and navy theme, pixel grid and angular typography use locally authored values. The network uses Canvas with a reduced-motion mode, the case comparison uses native side-by-side source views, and the demo login uses Firebase Emulator REST. The release source selects the Firebase JS SDK when installed.

## Dependencies

The API serializes responses with the standard library `json` module. orjson 3.10.6 to 3.13.0 has unpatched buffer-overflow and key-collision advisories (GHSA-gxwc-9pfr-x84p, GHSA-xx49-6mph-j9xm, GHSA-8w9h-qcf8-jg86, GHSA-x24x-6cph-g679), and the API writes student-controlled strings such as display names. Reintroduce a native encoder only once a fixed release passes `pip-audit`. Keep Vite, Tailwind and Playwright in devDependencies because they never ship to the browser.

## Load

Per-minute request limits are per-worker memory buckets; the hourly upload limit stays in SQLite. With a SQLite write on every request, 500 simulated students on two pinned cores reached a 6.8 s p95; with memory buckets the p95 is 22 ms. A client spread across workers can reach the limit times WEB_CONCURRENCY, which is acceptable for a 300 per minute ceiling.

## Mentors

Mentor assignments live in their own table because organisers assign them before students sign in. A verified email match wins over a self-entered roll number.

## Owners and leaderboard

Additional owners are rows in the admins table with role owner, so a grant made before first sign-in applies on arrival and removal is immediate. users.role mirrors it for listings and is recalculated at startup. The leaderboard switch is two settings, leaderboard and leaderboard_opens. The opening time is stored as a Unix time so the countdown is the same for everyone. Students get an empty list rather than an error, so older CLI versions keep working.
