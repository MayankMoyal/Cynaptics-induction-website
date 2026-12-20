# Cynaptics Induction

A competition portal for first-year students at IIT Indore. Students can download a training dataset, check a solution, submit a ZIP and follow their results from the website or Python SDK. Both clients use the same FastAPI service, submission quota and leaderboard.

## Where to work

| Directory | What lives here |
| --- | --- |
| [frontend](frontend/) | React and Vite portal, student pages, admin console and Owner controls |
| [backend](backend/) | FastAPI routes, database migrations, queue, GPU dispatcher, scoring and tests |
| [sdk](sdk/README.md) | Python library, terminal commands, package build and Colab guide |
| [shared](shared/) | Static submission validator, schema and fingerprinting |
| [starter_kit](starter_kit/) | Example solution and sample images used for development |
| [dev](dev/) | Local server, simulated evaluator, Firebase emulator setup and integration tests |
| [deploy](deploy/) and [eval-images](eval-images/) | Ubuntu deployment files and evaluation containers |
| [docs](docs/) and [loadtest](loadtest/) | Design notes, API, operational guides and load tests |

## Run the local demo

Use Python 3.11 and Node.js 22.12+ with npm. Start in the repository root. The demo runs on loopback with test accounts and simulated predictions. It needs no cloud credentials, Docker or GPU.

### 1. Install and build

Windows PowerShell

```powershell
py -3.11 -m venv dev/.venv
$py = "dev/.venv/Scripts/python.exe"
& $py -m pip install -r dev/requirements.lock
& $py sdk/build.py
& $py -m pip install --no-deps --force-reinstall sdk/dist/cynaptics_sdk-0.1.0a1-py3-none-any.whl
npm --prefix frontend ci
npm --prefix frontend run build
& $py dev/local.py --portal
```

Linux or macOS

```bash
python3.11 -m venv dev/.venv
source dev/.venv/bin/activate
python -m pip install -r dev/requirements.lock
python sdk/build.py
python -m pip install --force-reinstall --no-deps sdk/dist/cynaptics_sdk-0.1.0a1-py3-none-any.whl
npm --prefix frontend ci
npm --prefix frontend run build
python dev/local.py --portal
```

### 2. Open the portal

Open [the local sign-in page](http://127.0.0.1:8000/#signin). Use `student@iiti.ac.in`, `admin@iiti.ac.in` or `owner@iiti.ac.in`. Use fictional details for the student profile. Only use these accounts in the isolated demo. The local sign-in form does not verify identity.

Submit [the example ZIP](dev/example-submission.zip) through the website or the SDK. A student's second submission of an identical solution will be rejected. End the local server with Ctrl+C.

### 3. Connect the SDK

In another PowerShell terminal at the repository root, run the following commands. On Linux or macOS activate the same environment, export CYNAPTICS_URL and use `cynaptics` directly.

```powershell
$env:CYNAPTICS_URL = "http://127.0.0.1:8000"
$cli = "dev/.venv/Scripts/cynaptics.exe"
& $cli login
& $cli validate dev/example-submission.zip
& $cli submit dev/example-submission.zip --watch
& $cli history
& $cli leaderboard
```

Approve the matching request in the student portal. The SDK uses the OS credential store when available. See the [SDK guide](sdk/README.md) for Python, Colab, dataset releases and session revocation.

## Team checks

Run these PowerShell commands after setup. The test servers use disposable databases.

```powershell
$py = (Resolve-Path "dev/.venv/Scripts/python.exe").Path
Push-Location backend
try { & $py -m pytest -q } finally { Pop-Location }
& $py dev/sdk_offline.py
& $py dev/check_portal.py
npm --prefix dev/ui-tests ci
& $py dev/test_ui.py
```

For the browser and Firebase emulator check, install dependencies with `npm --prefix dev/firebase-test ci` and follow the [integration guide](dev/README.md). Rebuild the frontend after UI edits. When changing shared validation, rebuild and reinstall the SDK, regenerate the starter archive with `python build_kit.py` in your virtual environment, then rebuild the frontend.

## Configuration and release

| Template | Purpose |
| --- | --- |
| [dev/.env.example](dev/.env.example) | Optional live Firebase and training download tests using a separate local database |
| [frontend/.env.example](frontend/.env.example) | Public browser configuration for an independent frontend build |
| [.env.example](.env.example) | Server and deployment settings, including SDK switches and R2 |

Copy the appropriate template to `.env` in the same directory when needed. Keep service credentials outside the repository. Only public configuration belongs in Vite variables. Never commit student records, submissions, private evaluation data or tokens.

The SDK is a local alpha build. [API reference](docs/API.md) · [Deployment checklist](docs/DEPLOYMENT.md) · [Security notes](docs/SECURITY.md). Live Google sign-in, Cloudflare R2 and GPU execution need a staging rehearsal before the competition.
