# Local testing

Start with the [project setup](../README.md). Run the commands below from this dev directory. Use Python 3.11 and the dev/.venv interpreter throughout. Rebuild the frontend with `npm --prefix ../frontend run build` after UI changes.

## Local portal

Run `.\.venv\Scripts\python.exe local.py --portal` on Windows or `.venv/bin/python local.py --portal` on Linux. Open http://127.0.0.1:8000. The demo uses email shortcuts and simulated predictions. It never runs student Python code. Keep it on loopback and use fictional student profiles. Persistent local data lives in the ignored runtime directory.

## Integration checks

| Script | Checks |
| --- | --- |
| `sdk_offline.py` | Installed wheel, static validation, archive safety and retries |
| `check_portal.py` | FastAPI routes, SDK recovery, quota, scores and permissions |
| `check_auth_config.py` | Firebase configuration boundaries with fictional settings |
| `test_ui.py` | Student, admin and Owner React flows with FastAPI. Install dependencies with `npm --prefix ui-tests ci`. Set CHECK_CHROME=1 for Chrome. |
| `check_connected.py` | Full browser and Python SDK workflow with the Firebase Auth emulator |
| `load_portal.py` | Simulated students polling the portal like the React app, with uploads. `--students 300 --burst 200` makes 200 students submit at the same instant; add `--zip-mb 5` for realistic archives, `--speed 3` to poll faster and `--cpus 0,1` on Linux to pin the API like WEB_CPUSET. Prints p50/p95/p99 and RESULT. |
| `repeat_checks.py` | Runs check_portal, the backend tests, check_auth_config and test_ui in sequence with coverage. Create runtime/STOP to stop between stages. |
| `sdk_contract.py` | SDK login, scope and upload checks that check_portal.py imports. Not run on its own. |
| `portal_server.py` | Loopback test server used by local.py and the checks. Not run on its own. |
| `build_portal.py` | Manual release build of the portal and starter kit into dist/portal with real Firebase settings. The Pages workflow normally does this and also builds the CLI wheel. |
| `start-local.ps1`, `stop-local.ps1` | Windows shortcuts that start local.py (`-Portal`, `-Check`, `-Port`) and stop only this project's portal on that port. |
| `sdk_burst.py` | Local admission exercise using 300 generated ZIPs. Allow at least 3 GB of free space for the default test. GPU and campus network performance are separate measurements. |

## Firebase emulator and SDK

Use Chrome and the local Firebase CLI. Leave ports 8001 and 9099 available. The test creates a temporary database, runs a Google sign-in simulation, approves the SDK, publishes a test release against simulated storage and compares scores from browser and SDK submissions. It revokes the SDK session and shuts down the test services.

```powershell
npm --prefix firebase-test ci
Push-Location firebase-test
try {
  & '.\node_modules\.bin\firebase.cmd' emulators:exec --only auth --project demo-cynaptics '..\.venv\Scripts\python.exe -u ..\check_connected.py'
} finally {
  Pop-Location
}
```

## Optional live integration

Copy .env.example to .env in this directory. Fill the Firebase web settings, use a test project and authorize localhost. Leave SUPER_ADMIN_EMAIL empty for student-only testing. See the [SDK operator guide](../sdk/README.md#operator-setup) for protected server-side credentials.

Run `.\.venv\Scripts\python.exe firebase_portal.py --live` and visit http://localhost:8002. The harness uses a fresh local database with no evaluator. Google sign-in can create a persistent Firebase account. Keep the production datastore separate.

## Other test assets

- `example-submission.zip` is a small valid submission for the demo and checks.
- `ui-tests/check.mjs` drives the student, admin and Owner flows for test_ui.py. `../frontend/browser-check.mjs`, `connected-check.mjs` and `firebase-auth.test.mjs` are the Chrome and emulator scripts that test_ui.py and check_connected.py start.
- `../loadtest/competition.js` is an optional [k6](https://k6.io) script for a disposable staging server with real test tokens. `load_portal.py` needs no extra tools and is the usual load test.
- `../docker-compose.yml` runs the API with the Firebase Auth emulator in Docker on loopback for development only.
