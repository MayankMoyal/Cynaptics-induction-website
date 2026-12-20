# Capacity and resilience

FastAPI uses asynchronous SQLite connections and Gunicorn workers. Short synchronous work runs in threads. Archive validation and tokenization are bounded subprocesses on Linux. Scoring uses a process pool. BEGIN IMMEDIATE serializes competing quota checks and queue claims. WAL permits concurrent reads. Per-minute API limits are token buckets in each worker's memory; only the hourly upload limit is written to SQLite, because one shared write per request serialized the workers and pushed p95 latency to seconds at 500 students. Run dev/load_portal.py after changing anything on the request path.

Reserve WEB_CPUSET and WEB_MEM_LIMIT independently from STUDENT_CORES and STUDENT_MEMORY. Set the actual IO_DEVICE. Each GPU has one consumer with a free-memory check. A shared server may see delayed claims. Venv caching is keyed by image tag and normalized requirements. Use immutable tags and clear stale caches between competitions. The wheelhouse must be curated before submissions open.

Queue capacity per day is roughly 86400 times the device count divided by mean seconds per job. Compare that with expected active users times the accepted submission limit. Queue capacity limits trigger a 503 with Retry-After. Leases, retries, cancellation checks and a periodic container reaper protect against interrupted runs. Use scheduled maintenance during database repairs.

Browser polling is five seconds while active, 30 seconds when idle and disabled when hidden. Responses use ETags, gzip and cached standings. Vite generates content-hashed static assets. A static JSON fallback can be served from a dedicated public repository.

This release targets one host. Additional GPUs can be listed in GPU_DEVICES. A future remote executor would need artifact transfer and a separate lease protocol. Multi-host database operation requires redesigning the direct disk handoff and replacing SQLite writer serialization with a server database transaction model.
