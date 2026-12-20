# Contributing

This repository is maintained by the Cynaptics Club, IIT Indore. Set up the local demo first with the steps in the [README](README.md#run-it-locally).

## Workflow

1. Create a branch from `main`, for example `fix/leaderboard-sort`.
2. Keep changes focused. Update the docs in the same change when behaviour, settings or commands change.
3. Run the checks below, then open a pull request. CI must pass before merging.

## Checks

| Changed | Run |
| --- | --- |
| Backend | `python -m pytest -q` in `backend`, then `dev/check_portal.py` |
| Request path, rate limits or polling | `dev/load_portal.py --students 300 --burst 200` |
| CLI or `shared/` | Rebuild and reinstall the wheel, then `dev/sdk_offline.py` |
| Frontend | `npm --prefix frontend run build`, then `dev/test_ui.py` |
| Settings | Add the setting to `.env.example`, `backend/app/config.py` and, for production, `deploy/docker-compose.prod.yml` and `deploy/preflight.py` |
| Database | Add a new Alembic migration in `backend/alembic/versions`. Never edit a released one. |

## Rules

- Never commit `.env` files, Firebase service credentials, tokens, student records, submissions or hidden evaluation data. `.gitignore` blocks the usual names, but check `git status` before committing.
- Use only fictional accounts and profiles in tests and screenshots.
- Do not change `CYNAPTICS_NAMESPACE` or the class order during a competition.
- Report security problems privately to the organisers instead of opening a public issue.
