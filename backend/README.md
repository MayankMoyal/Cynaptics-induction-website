# Backend

FastAPI service, SQLite database, submission queue, GPU dispatcher and scoring. Every route lives under `/api/v1`. See [docs/API.md](../docs/API.md) for the routes and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for how the pieces fit.

## Modules

| File | Responsibility |
| --- | --- |
| `app/main.py` | App setup, Firebase token checks, identity, client address and rate limits |
| `app/config.py` | Every setting, read from the environment (see the root `.env.example`) |
| `app/student.py` | Student pages: competition, leaderboard, status, history, messages and results |
| `app/submissions.py` | Profile, resumable uploads, ZIP validation and queue admission |
| `app/sdk.py` | CLI login pairing, SDK sessions and the routes SDK tokens may reach |
| `app/mentors.py` | Mentor import, per-student assignment and lookup |
| `app/admin.py` | Admin console data, actions, announcements, shortlists and audit |
| `app/datasets.py` | Training data releases on Cloudflare R2 |
| `app/dispatcher.py`, `app/executor.py` | One consumer per GPU launching disposable Docker jobs |
| `app/evaluator/` | Metrics, scoring worker and rescoring |
| `app/integrity.py`, `app/grams.py` | Duplicate and similarity checks between submissions |
| `app/ranking.py` | Leaderboard rows |
| `app/maintenance.py` | Evidence retention and online SQLite backups |
| `app/inspect_zip.py` | Archive inspection run in a separate process |
| `alembic/versions/` | Database migrations, applied at startup |

`Dockerfile` builds the API, `Dockerfile.worker` the dispatcher and evaluator, and `Dockerfile.auth` the Firebase Auth emulator for development.

## Tests

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q
```

Run them from this directory with Python 3.12. CI runs the same tests and `pip-audit` on every push.
