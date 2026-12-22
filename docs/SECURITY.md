# Trust boundaries

Only the API verifies Firebase tokens and authorizes student and admin requests. The verified provider and institute domain are checked independently. Removing an administrator takes effect on the next request. The primary owner comes exclusively from settings. Only that account can grant or remove Owner; other owners manage admins. Owner and admin grants live in the admins table and are checked on every request. The SQLite triggers block normal audit updates and deletes. Protect the database itself from unauthorized writes.

Only the dispatcher has the Docker socket. Treat the dispatcher as host-privileged. The evaluator alone receives the truth CSV. Student jobs receive images, a read-only submission, an official harness, an environment and a per-stage output mount. The code runs as 10001 without networking, extra capabilities or writable root. The installation step accepts plain wheel requirements from an organizer-controlled directory. Never load student models in the API or evaluator. Scratch paths are generated IDs, and the evaluator rejects symbolic links and nonregular prediction files.

## Required rehearsal

Confirm Docker user namespace mapping, read-only mounts, container cleanup after timeouts, GPU isolation, student output quotas and filesystem permissions with the actual daemon. Do not open the service to untrusted uploads before this rehearsal. The output bind still needs a server-side filesystem quota. CPU-only gVisor compatibility and NVIDIA passthrough have not been established. GPU memory monitoring reports device-wide use and can include other users. Validate Cloudflare edge rate limits and trusted client-IP forwarding. Keep the API port private. Never deploy the development emulator.

Protect .env, backup destinations and private audit exports. Do not publish server logs or raw student output. Do not pass tokens or credentials to the model containers.

## Client addresses and the CLI

The API reads the client address only from the header of the configured ingress (PUBLIC_ACCESS_MODE). Cloudflare sets CF-Connecting-IP itself and Caddy replaces X-Forwarded-For, so a student cannot choose their own rate-limit bucket. Keep port 8000 unreachable except through that ingress.

CLI login pairs expire after five minutes and can be approved once. Automatic approval sends a one-time grant only to 127.0.0.1 on the computer that runs the browser, and the exchange requires it, so a forwarded login link cannot sign someone else in. The manual `--no-browser` flow shows the student a code and asks them to press Authorize. Sessions last 90 days and are listed and revocable under CLI sessions on My info or with `cynaptics sessions`. The CLI stores the session in the OS keychain, or in ~/.cynaptics/credentials.json with mode 0600 when no keychain exists. SDK tokens cannot reach admin routes.
