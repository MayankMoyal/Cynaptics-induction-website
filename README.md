# Cynaptics Induction

[![Backend](https://github.com/MayankMoyal/Cynaptics-induction-website/actions/workflows/backend.yml/badge.svg)](https://github.com/MayankMoyal/Cynaptics-induction-website/actions/workflows/backend.yml)
[![CLI](https://github.com/MayankMoyal/Cynaptics-induction-website/actions/workflows/sdk.yml/badge.svg)](https://github.com/MayankMoyal/Cynaptics-induction-website/actions/workflows/sdk.yml)

The induction competition platform of the Cynaptics Club, IIT Indore. First-year students train an image classifier, submit it as a ZIP and watch it run on the club's A6000 GPU, with a live leaderboard. Students can use the website or the `cynaptics` command-line tool; both share one account, one submission quota and one leaderboard.

## Features

**For students**
- Google sign-in with an @iiti.ac.in account, profile and assigned mentor (name, call or WhatsApp, email) on My info.
- Starter kit, training data releases and a local checker that validates a submission before it uses quota.
- Resumable uploads, a live pipeline (queued, checking, installing, running on GPU, scoring), reports and logs.
- Leaderboard, announcements, notifications and final results.
- The `cynaptics` CLI: one-line install, browser login that is remembered for 90 days, and a command for everything the website does.

**For organisers**
- Admin console: overview, students, mentors (CSV import or one at a time), submissions and queue, similarity cases, announcements, shortlists, settings and an audit log that cannot be edited.
- Owner controls for administrators, training data releases, competition settings and the leaderboard, which owners can hide and schedule to open after a number of days.
- More than one owner: the primary owner set on the server can make other organisers Owner.

**Platform**
- FastAPI and SQLite (WAL) behind a Cloudflare tunnel, with per-worker rate limits sized for campus Wi-Fi.
- Student code runs only in disposable Docker containers without network, one GPU consumer per device.
- Duplicate and similarity detection on code, weights and predictions.
- Tested locally with 300 students and 200 simultaneous submissions (see [verification record](docs/LOADTEST_RESULTS.md)).

## How it fits together

```mermaid
flowchart LR
  B[Student browser] --> P[GitHub Pages<br/>portal, starter kit, CLI wheel]
  T[Student terminal<br/>cynaptics CLI] --> CF
  B -->|HTTPS /api/v1| CF[Cloudflare tunnel]
  CF --> API[FastAPI API<br/>Gunicorn workers]
  API --> DB[(SQLite)]
  API -. verifies tokens .-> FB[Firebase Auth]
  API -. signed links .-> R2[Cloudflare R2<br/>training data]
  D[Dispatcher] --> DB
  D -->|Docker| J[Student job containers<br/>A6000 GPU]
  E[Evaluator] --> DB
```

The portal is static and served by GitHub Pages. The API, dispatcher and evaluator run with Docker Compose on the A6000 server. More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Repository layout

| Path | Contents |
| --- | --- |
| [backend/](backend/README.md) | FastAPI routes, migrations, queue, GPU dispatcher, scoring and tests |
| [frontend/](frontend/README.md) | React student portal and TypeScript admin console |
| [sdk/](sdk/README.md) | `cynaptics` CLI and Python library |
| [shared/](shared/) | Submission validator, manifest schema and fingerprinting used by the API and the CLI |
| [starter_kit/](starter_kit/INSTRUCTIONS.md) | Example submission, sample images and the local checker students download |
| [dev/](dev/README.md) | Local demo server, integration checks, load test and Firebase emulator harness |
| [deploy/](deploy/) | Production Compose file, preflight checks, deploy and backup scripts |
| [eval-images/](eval-images/) | Evaluation container image |
| [docs/](docs/) | Architecture, API, deployment, security and operations guides |
| [loadtest/](loadtest/) | Optional k6 script for a staging server |

## Run it locally

You need Python 3.11 or 3.12 and Node.js 22.12 or newer. The demo runs on loopback with test accounts and simulated scoring, so it needs no cloud credentials, Docker or GPU. Run everything from the repository root.

**Windows (PowerShell)**

```powershell
py -3.11 -m venv dev/.venv
$py = "dev/.venv/Scripts/python.exe"
& $py -m pip install -r dev/requirements.lock
& $py sdk/build.py --url http://127.0.0.1:8000
& $py -m pip install --no-deps --force-reinstall sdk/dist/cynaptics-0.1.0-py3-none-any.whl
npm --prefix frontend ci
npm --prefix frontend run build
& $py dev/local.py --portal
```

**Linux or macOS**

```bash
python3.11 -m venv dev/.venv
source dev/.venv/bin/activate
python -m pip install -r dev/requirements.lock
python sdk/build.py --url http://127.0.0.1:8000
python -m pip install --force-reinstall --no-deps sdk/dist/cynaptics-0.1.0-py3-none-any.whl
npm --prefix frontend ci
npm --prefix frontend run build
python dev/local.py --portal
```

Open [http://127.0.0.1:8000/#signin](http://127.0.0.1:8000/#signin) and sign in as `student@iiti.ac.in`, `admin@iiti.ac.in` or `owner@iiti.ac.in`. The local sign-in does not check identity, so use it only on your own machine and with fictional profiles. Submit [dev/example-submission.zip](dev/example-submission.zip) to see the full pipeline. Stop the server with Ctrl+C.

## The `cynaptics` CLI

Students install it with the one line shown on the portal's Guide page:

```bash
pip install https://mayankmoyal.github.io/Cynaptics-induction-website/cynaptics-0.1.0-py3-none-any.whl
cynaptics login      # opens the portal, sign in, the terminal continues
cynaptics            # home screen with rank, quota, mentor and the next commands
cynaptics init       # starter kit
cynaptics submit ./cynaptics-starter/submission
```

With the local demo running, open a second terminal and use `dev/.venv/Scripts/cynaptics.exe` on Windows, or `cynaptics` with the environment activated on Linux and macOS. The local wheel already points at the demo server. All commands, Colab use and operator setup are in [sdk/README.md](sdk/README.md).

## Tests

Run these from the repository root after the setup above. They use disposable databases. On Linux and macOS use `dev/.venv/bin/python`.

```powershell
$py = (Resolve-Path "dev/.venv/Scripts/python.exe").Path
Push-Location backend; try { & $py -m pytest -q } finally { Pop-Location }
& $py dev/sdk_offline.py                                  # CLI wheel
& $py dev/check_portal.py                                 # every API route
npm --prefix dev/ui-tests ci
& $py dev/test_ui.py                                      # student, admin and Owner flows
& $py dev/load_portal.py --students 300 --burst 200       # load test
```

GitHub Actions runs the backend tests and `pip-audit` on every push, and builds and tests the CLI on Ubuntu, Windows and macOS. The Firebase emulator check and the other harnesses are described in [dev/README.md](dev/README.md).

## Configuration

| Template | Used for |
| --- | --- |
| [.env.example](.env.example) | Server settings for production: competition, limits, ingress, CLI access and R2 |
| [frontend/.env.example](frontend/.env.example) | Browser settings for a standalone frontend build |
| [dev/.env.example](dev/.env.example) | Optional live Firebase test against a separate local database |

Copy a template to `.env` in the same folder. Keep service credentials outside the repository. Only public values belong in `VITE_` settings.

## Deploying to the A6000

1. On the server, create `.env` from [.env.example](.env.example) with `chmod 600`. Set `PUBLIC_ACCESS_MODE=tunnel`, `TUNNEL_TOKEN`, `FRONTEND_ORIGIN`, `PORTAL_URL` (the Pages address with its base path), `SDK_ENABLED=1` and `SDK_FIREBASE_FILE`.
2. Run `.\deploy\remote.ps1 -SshDestination user@host -CheckOnly` to upload and check everything without changing the server, then run it again without `-CheckOnly` to build and start Docker Compose. [deploy/preflight.py](deploy/preflight.py) refuses inconsistent settings.
3. In GitHub, set the repository variables `VITE_API_BASE_URL` and the four `VITE_FIREBASE_` values, then run the **Publish competition frontend** workflow. It publishes the portal, the starter kit and the CLI wheel with the API address built in.
4. Import mentors from **Mentors** in the admin console.

Do a private rehearsal before opening uploads. The full checklist is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Documentation

| Guide | What it covers |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Components, CLI login, ingress and rate limits |
| [API](docs/API.md) | Routes for the portal, admin console and CLI |
| [Deployment](docs/DEPLOYMENT.md) | Server setup, Pages publishing and the pre-launch rehearsal |
| [Operations runbook](docs/RUNBOOK.md) | Health checks, backups, restores, label corrections and student help |
| [Organiser guide](docs/ADMIN_GUIDE.md) | Using the admin console, including mentors |
| [Security](docs/SECURITY.md) | Trust boundaries and what to verify on the server |
| [Scaling](docs/SCALING.md) | Capacity, queue sizing and limits |
| [Integrity](docs/INTEGRITY.md) | How duplicates and similar submissions are detected |
| [Decisions](docs/DECISIONS.md) | Why things are built the way they are |
| [Verification record](docs/LOADTEST_RESULTS.md) | Test and load-test results, and what is left to measure |
| [Design notes](frontend/DESIGN.md) | Colours, type and layout of the portal |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Never commit `.env` files, credentials, student data or evaluation data.
