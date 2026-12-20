# Architecture

React talks to the FastAPI routes under /api/v1. Requests carry Firebase ID tokens. The API owns profile changes, resumable upload directories, ZIP validation subprocesses, atomic queue admission and access to quarantined archives.

The dispatcher owns a singleton file lock and one consumer per GPU. It heartbeats a SQLite lease while launching disposable fingerprint, installation, smoke and evaluation containers. An evaluator process reads predictions only after the inference container has stopped. It validates image IDs and classes, computes split metrics and updates materialized leaderboard rows. File names for vectors use the numeric submission ID. Vectors always follow sorted image IDs.

SQLite is the source of truth. Gunicorn workers share the database and keep independent rendered ranking caches. No component requires another component’s HTTP listener except health checks. The public browser uses polling.

The default data tree is /srv/cynaptics with data, scratch, venvs, wheels, predictions, reports, quarantine and backups. Hidden images and labels live separately under /srv/data. A server deployment must use the same absolute paths on the host and in the dispatcher because Docker resolves binds on the host.
