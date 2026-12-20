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
| `load_portal.py` | Simulated students polling the portal like the React app, with uploads. `--students 500 --speed 3` stresses it; prints p50/p95/p99 and RESULT. |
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
