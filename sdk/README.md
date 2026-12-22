# cynaptics

The Cynaptics induction portal from your terminal. Everything you can do on the website works here: sign in, check your profile and mentor, download the starter kit and data, validate and submit, follow your job, read reports, the leaderboard, announcements and results. Same account, same quota and same scores as the website.

## Install (one line)

Python 3.10 or newer. Copy the line from the portal's Guide (Use the terminal), for example:

```bash
pip install https://mayankmoyal.github.io/Cynaptics-induction-website/cynaptics-0.1.0-py3-none-any.whl
```

The wheel is published with the portal on your own site, and the server address is built in, so there is nothing to configure. If `cynaptics` is not found after installing, use `python -m cynaptics` or install with `pipx`.

## Use it

```bash
cynaptics login                     # sign in in the browser, like the website
cynaptics                           # your dashboard and the command for every action
cynaptics init                      # starter kit in ./cynaptics-starter
cynaptics validate ./cynaptics-starter/submission
cynaptics submit ./cynaptics-starter/submission     # uploads and follows it until scored
cynaptics whoami                    # rank, best score, quota, mentor
cynaptics leaderboard
```

| On the website | In the terminal |
| --- | --- |
| Sign in / sign out | `cynaptics login` / `cynaptics logout` |
| Complete or edit your profile | `cynaptics profile` (asks), or `--full-name`, `--display-name`, `--roll-number` |
| My info: rank, best score, quota, mentor | `cynaptics whoami` |
| Guide: dates, rules, limits | `cynaptics info` |
| Download starter kit | `cynaptics init [folder]` |
| Training data | `cynaptics download [folder]` (`--update` for a new release) |
| Submit a ZIP | `cynaptics submit [folder or zip]` (`--no-watch` to return at once) |
| Submission progress | `cynaptics status [id] [--watch]` |
| Submission history | `cynaptics history` |
| View report | `cynaptics report <id>` |
| Why a submission failed | `cynaptics logs <id>` |
| Leaderboard | `cynaptics leaderboard [--top N]` (while organisers keep it disabled, shows when it opens) |
| Announcements and notifications | `cynaptics announcements`, `cynaptics notifications` (`--read` marks them read) |
| Results and shortlists | `cynaptics results` |
| CLI sessions (revoke a device) | `cynaptics sessions [--revoke ID]` |

Run `cynaptics` on its own for the home screen: the Cynaptics banner, your rank, quota, mentor and deadline, and what you can do next with the exact command beside each action. Commands draw panels, coloured tables, an upload bar and a live pipeline (Queued, Checking, Installing, Running on GPU, Scoring). Colour switches off for pipes, files and `NO_COLOR`. Add `--json` to any command for scripts, for example `cynaptics --json history`. `cynaptics --help` and `cynaptics <command> --help` describe every option.

**Signing in.** `cynaptics login` opens the portal in your browser. Sign in with your @iiti.ac.in Google account exactly as on the website, and the terminal continues by itself; if you are already signed in there, it happens at once. A new profile is completed in the terminal. Behind the scenes the browser hands a one-time grant to the CLI on 127.0.0.1, so a login link someone else sends you cannot sign their terminal in to your account. On a machine without a browser (SSH, a server, Colab) run `cynaptics login --no-browser`, open the printed link on any device and press Authorize if the code matches. Your login is kept for 90 days in the OS keychain, or in `~/.cynaptics/credentials.json` (readable only by you) where there is none.

**Uploads.** `submit` zips the folder (skipping .env, keys, virtual environments and caches), checks it, uploads it in resumable chunks and follows it. If the connection drops, run the same command again within two hours to resume. Keep CYNAPTICS_STATE (default ~/.cynaptics) outside your solution.

## Python and Colab

```python
import cynaptics as cyn
cyn.login()
cyn.init("/content/starter")
receipt = cyn.submit("/content/starter/submission")
print(cyn.status(receipt["id"], watch=True))
print(cyn.me(), cyn.leaderboard(top=10), cyn.report(receipt["id"]))
```

In Colab, `!pip install <the link>` then `cyn.login()` prints a link and code to approve on any device. For automatic login after a runtime reset, open My info, CLI sessions, Create and copy Colab secret, and add it to Colab Secrets as CYNAPTICS_SESSION for trusted notebooks only. Revoke it from My info or `cynaptics sessions --revoke`.

## Local demo for organisers

```powershell
$py = "dev/.venv/Scripts/python.exe"
& $py sdk/build.py --url http://127.0.0.1:8000
& $py -m pip install --force-reinstall --no-deps sdk/dist/cynaptics-0.1.0-py3-none-any.whl
& $py dev/local.py --portal
```

In a second terminal run `dev/.venv/Scripts/cynaptics.exe login` and sign in as student@iiti.ac.in in the browser that opens; the terminal continues by itself. `CYNAPTICS_URL` and `--url` override the built-in server; `CYNAPTICS_PORTAL` overrides the portal the server advertises (PORTAL_URL). Use HTTPS outside loopback. Never use the demo login on a public host.

## Operator setup

- Use dev/.env for the isolated live Firebase harness. Keep the Firebase web fields separate from server credentials. Set GOOGLE_APPLICATION_CREDENTIALS to an external server-only credential path with Firebase user lookup permission. The portal verifies Google sign-in. The SDK checks account revocation on renewal. Access lasts one hour and SDK sessions last up to 90 days. Portal revocation cuts off SDK sessions on subsequent API calls. Logins are kept in the OS keychain (Windows Credential Manager, macOS Keychain, Secret Service). Without one, the CLI stores them in ~/.cynaptics/credentials.json, readable only by that user, as gh does.
- Set R2_ACCOUNT_ID, R2_BUCKET, R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY for a private training bucket with read-only API credentials. Do not use VITE_ prefixes. Keep hidden evaluation data on the GPU host. Never place credentials or evaluation files in the wheel.
- Upload training/v1.zip directly in R2. Compute the original ZIP's SHA-256 with `Get-FileHash -Algorithm SHA256 training.zip`. In Owner Settings enter v1 and the digest. FastAPI checks object existence, size and ETag. The SDK checks the supplied digest before extraction. Test a download before announcing a release. Use a fresh key for every version. Activate a previous version to roll back. Disabling downloads blocks new links and renewals. Existing [R2 signed links](https://developers.cloudflare.com/r2/api/s3/presigned-urls/) work for up to 30 minutes.
- The live harness runs with `firebase_portal.py --live` on port 8002 using a fresh disposable database. It checks authentication and downloads only. Deploy the built portal separately from the API for real use. For production deploy.sh reads SDK_ENABLED=1 and adds the SDK Compose override. Set SDK_FIREBASE_FILE to an absolute path readable by API UID 10002 outside the project. Configure the R2 variables on the API alone. Do not publish the .env file. Use staging first.
- For recovery, set SDK_UPLOADS=0 to pause SDK writes or SDK_ENABLED=0 to stop SDK access and recreate the API. The website and existing accepted jobs use the original routes. Always verify backup restoration in staging before production. Restoring an old backup can restore old sessions. Invalidate SDK sessions and pending approvals before reopening access.

## Checks

Run check_portal.py, check_auth_config.py and test_ui.py with the project interpreter. Set CHECK_CHROME=1 to include Chrome. Run sdk_burst.py separately. It provisions 500 disposable accounts, calls status with 200 then 500 concurrent requests, and admits 300 distinct synthetic ZIPs through an in-process API with 12 transfer slots and two validator slots. It never contacts the real service. Default ZIP size is about 1 MiB. Set SDK_FIXTURE_MB only after allowing disk space for at least three copies per student. This test measures admission and excludes GPU execution, real network limits and user sign-in.

The release checklist still requires live Firebase and R2, real Colab, Ubuntu, representative model sizes, network and GPU measurements, a student pilot and approval to publish.
