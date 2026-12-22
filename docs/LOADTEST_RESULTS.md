# Verification record

What has been measured, and what still needs the real server.

## Automated checks

| Check | Result (December 2026) |
| --- | --- |
| Backend tests (`backend`, pytest) | 47 passed, 1 skipped on Linux (a Windows-only resource-limit case) |
| API integration (`dev/check_portal.py`) | 49 of 49 operations, protected routes reject missing auth |
| CLI wheel (`dev/sdk_offline.py`) | Install, offline validation, retries, saved login, starter kit and commands |
| React and API flows (`dev/test_ui.py`) | Student, admin and Owner, including the mentor card |
| Firebase Auth emulator (`dev/check_connected.py`) | Google sign-in accepted for the institute domain, lookalike rejected |
| CLI on Ubuntu, Windows and macOS | `.github/workflows/sdk.yml` builds and tests the wheel on each |

## Local load test

`dev/load_portal.py` runs the real API under Gunicorn with two workers pinned to two cores and simulates students polling exactly like the React app.

| Scenario | Result |
| --- | --- |
| 500 students polling, rate limits in SQLite (before the change) | p95 6.8 s |
| 500 students polling, per-worker memory rate limits | p95 22 ms |
| 300 students, 200 submitting 5 MB ZIPs at the same instant | 200 of 200 queued, polling p95 31 ms, submit to queued p95 about 11 s |

These figures exclude the campus network, Cloudflare and GPU execution.

## Still to measure on the A6000

- The same load test on the server with `--cpus` set to WEB_CPUSET.
- Real Google sign-in, Cloudflare tunnel and client-address handling.
- GPU job time per submission, which sets daily queue capacity (see [SCALING.md](SCALING.md)).
- A backup restore and a full scored submission with known predictions.

The optional k6 script in [loadtest/competition.js](../loadtest/competition.js) models 1000 polling clients, two admin sessions and uploads against a disposable staging instance. Supply a private TOKENS JSON with `students` and `admin` fields, API_BASE and optionally FIXTURES listing test ZIPs.
