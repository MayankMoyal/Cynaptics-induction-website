# Architecture

React talks to the FastAPI routes under /api/v1. Requests carry Firebase ID tokens. The API owns profile changes, resumable upload directories, ZIP validation subprocesses, atomic queue admission and access to quarantined archives.

The dispatcher owns a singleton file lock and one consumer per GPU. It heartbeats a SQLite lease while launching disposable fingerprint, installation, smoke and evaluation containers. An evaluator process reads predictions only after the inference container has stopped. It validates image IDs and classes, computes split metrics and updates materialized leaderboard rows. File names for vectors use the numeric submission ID. Vectors always follow sorted image IDs.

SQLite is the source of truth. Gunicorn workers share the database and keep independent rendered ranking caches. No component requires another component’s HTTP listener except health checks. The public browser uses polling.

The default data tree is /srv/cynaptics with data, scratch, venvs, wheels, predictions, reports, quarantine and backups. Hidden images and labels live separately under /srv/data. A server deployment must use the same absolute paths on the host and in the dispatcher because Docker resolves binds on the host.

## Clients

Students reach the same API from the React portal or the `cynaptics` command-line tool in sdk/. The publish workflow builds the CLI wheel with the public API address built in and serves it next to the portal, so students install it with one pip command from the Guide page. `cynaptics login` asks the API for a pairing, opens the portal in the student's browser and listens on 127.0.0.1. The portal approves the pairing with the student's Firebase session and hands a one-time grant to that local listener, so the terminal continues without a code. The CLI then holds a 90-day SDK session with one-hour access tokens, kept in the OS keychain or a file only the user can read. SDK tokens reach only the student routes listed in SDK_ROUTES in backend/app/sdk.py.

Organisers import mentor assignments before students sign in. Rows match a student by verified email first, then by roll number, and GET /me returns the mentor to both clients.

## Ingress and limits

Behind the Cloudflare tunnel every request arrives from the tunnel container. The API takes the client address from the header that PUBLIC_ACCESS_MODE names, CF-Connecting-IP for tunnel or X-Forwarded-For for Caddy, and ignores it otherwise. Per-minute limits are token buckets in each worker's memory. The hourly upload limit and the SDK login limits are stored in SQLite so that every worker sees them. See SCALING.md.
