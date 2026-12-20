# Cynaptics SDK v1 pilot

Use the local wheel on Python 3.10 or newer. The build is an unpublished alpha. It has no Docker, PyTorch or CUDA dependency. The web portal still accepts ZIP uploads.

## Try the Windows demo

Run from the project root. Follow the [root setup guide](../README.md) first. Build with the script so the wheel includes the same validator and manifest schema FastAPI uses.

```powershell
$py = "dev/.venv/Scripts/python.exe"
& $py "sdk/build.py"
& $py -m pip install --force-reinstall --no-deps "sdk/dist/cynaptics_sdk-0.1.0a1-py3-none-any.whl"
& $py "dev/local.py" --portal
```

In a second terminal at the same root, set the server origin and run the CLI. Use student@iiti.ac.in for the local demo. Complete the profile once, compare the displayed code with the terminal and approve the session. The local demo simulates evaluation. Its training downloads stay disabled until storage is configured.

```powershell
$env:CYNAPTICS_URL = "http://127.0.0.1:8000"
$cli = "dev/.venv/Scripts/cynaptics.exe"
& $cli login
& $cli me
& $cli validate "dev/example-submission.zip"
& $cli submit "dev/example-submission.zip" --watch
& $cli status
& $cli history
& $cli leaderboard --top 10
& $cli logout
```

With the environment activated the command is `cynaptics`. Point CYNAPTICS_URL at the API origin without /api/v1. The server tells the SDK where the portal lives (PORTAL_URL on the API), so students only need CYNAPTICS_URL. CYNAPTICS_PORTAL still overrides it. Use HTTPS outside loopback. Do not use the demo login on a public host.

## Student workflow

1. Run `cynaptics download` to fetch the active training release into ./dataset/training-VERSION. Repeating it resumes a partial download or reuses a verified release. Use `cynaptics download ./dataset --update` to switch versions while preserving older directories. Files changed after extraction are not rechecked.
2. Prepare a dedicated solution folder with manifest.yaml, predictor.py, requirements.txt and the declared weights under weights/. Review the folder for private files. The ZIP builder filters common credentials and environment folders but cannot detect secrets embedded in code. Prebuilt ZIPs must be cleaned before submission.
3. Run `cynaptics validate ./solution` or add `--offline`. The validator checks file layout, manifest, weights presence and Python syntax. It never imports the model or installs dependencies. Server limits take precedence.
4. Run `cynaptics submit ./solution`. A receipt means the server admitted the job. Starting an upload does not reserve a deadline slot. Repeat the same command with unchanged files within two hours to resume. Keep CYNAPTICS_STATE (default ~/.cynaptics) outside the solution. State holds upload IDs, never approval credentials.
5. Use `cynaptics status 42 --watch` to follow a receipt. Ctrl+C stops local polling. Quota and scores are shared with the website. Scores are returned in the same units as the API.

## Colab and Python

Upload the wheel to a trusted runtime, run `%pip install /content/cynaptics_sdk-0.1.0a1-py3-none-any.whl` and replace the example origin with the reachable competition URL. A hosted notebook cannot reach your laptop's loopback server.

```python
import cynaptics as cyn
cyn.configure("https://competition.example.org")
cyn.login()
training = cyn.download("/content/data")
print(cyn.validate("/content/solution"))
receipt = cyn.submit("/content/solution")
print(cyn.status(receipt["id"], watch=True))
print(cyn.history(), cyn.me(), cyn.leaderboard(top=10))
```

For automatic login after a runtime reset, open My Info → SDK sessions → Create and copy Colab secret. Paste the value into Colab Secrets as CYNAPTICS_SESSION. Grant access only to trusted notebooks. Never paste it into cells or outputs. Revoke the session from My Info or use `cyn.logout()`. Delete obsolete secrets from Colab. To resume files after reset, keep the unchanged ZIP, dataset directory and `state=` directory passed to configure on persistent storage. A saved login alone cannot recover lost files.

## Operator setup

- Use dev/.env for the isolated live Firebase harness. Keep the Firebase web fields separate from server credentials. Set GOOGLE_APPLICATION_CREDENTIALS to an external server-only credential path with Firebase user lookup permission. The portal verifies Google sign-in. The SDK checks account revocation on renewal. Access lasts one hour and SDK sessions last up to 90 days. Portal revocation cuts off SDK sessions on subsequent API calls. Without a supported OS keyring, local sessions persist only in the Python process.
- Set R2_ACCOUNT_ID, R2_BUCKET, R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY for a private training bucket with read-only API credentials. Do not use VITE_ prefixes. Keep hidden evaluation data on the GPU host. Never place credentials or evaluation files in the wheel.
- Upload training/v1.zip directly in R2. Compute the original ZIP's SHA-256 with `Get-FileHash -Algorithm SHA256 training.zip`. In Owner Settings enter v1 and the digest. FastAPI checks object existence, size and ETag. The SDK checks the supplied digest before extraction. Test a download before announcing a release. Use a fresh key for every version. Activate a previous version to roll back. Disabling downloads blocks new links and renewals. Existing [R2 signed links](https://developers.cloudflare.com/r2/api/s3/presigned-urls/) work for up to 30 minutes.
- The live harness runs with `firebase_portal.py --live` on port 8002 using a fresh disposable database. It checks authentication and downloads only. Deploy the built portal separately from the API for real use. For production deploy.sh reads SDK_ENABLED=1 and adds the SDK Compose override. Set SDK_FIREBASE_FILE to an absolute path readable by API UID 10002 outside the project. Configure the R2 variables on the API alone. Do not publish the .env file. Use staging first.
- For recovery, set SDK_UPLOADS=0 to pause SDK writes or SDK_ENABLED=0 to stop SDK access and recreate the API. The website and existing accepted jobs use the original routes. Always verify backup restoration in staging before production. Restoring an old backup can restore old sessions. Invalidate SDK sessions and pending approvals before reopening access.

## Checks

Run check_portal.py, check_auth_config.py and test_ui.py with the project interpreter. Set CHECK_CHROME=1 to include Chrome. Run sdk_burst.py separately. It provisions 500 disposable accounts, calls status with 200 then 500 concurrent requests, and admits 300 distinct synthetic ZIPs through an in-process API with 12 transfer slots and two validator slots. It never contacts the real service. Default ZIP size is about 1 MiB. Set SDK_FIXTURE_MB only after allowing disk space for at least three copies per student. This test measures admission and excludes GPU execution, real network limits and user sign-in.

The release checklist still requires live Firebase and R2, real Colab, Ubuntu, representative model sizes, network and GPU measurements, a student pilot and approval to publish.
