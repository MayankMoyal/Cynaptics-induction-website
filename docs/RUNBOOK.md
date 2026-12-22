# Operations

Check /api/v1/healthz for process liveness and /api/v1/readyz for the migrated database. Check Compose logs for startup failures. Verify dispatcher timestamps in System. A queue growing with no claims may mean pause_queue is set, a lease is outstanding, or free GPU memory is below the configured floor. Never reduce memory limits during an evaluation.

The production API elects one maintenance worker using a file lock. Online SQLite snapshots run daily and every six hours in the final week. Local snapshots older than 14 days expire. Set backup to 1 from Settings for a manual snapshot. Check last_backup in System. Schedule deploy/backup.sh after snapshots with a private BACKUP_TARGET and a restricted rsync key. Also replicate predictions, reports, quarantine and the server configuration securely. The database alone cannot restore deleted artifacts.

## Restore

Pause submissions and stop all writers. Preserve the original database, WAL and SHM together in a separate directory. Restore a snapshot to a new staging directory. Run PRAGMA integrity_check and PRAGMA foreign_key_check. Confirm expected users, submissions, cases, results and audit counts. Restore matching vectors and evidence, permissions and namespace. Swap the entire staged data directory into place while writers are stopped. Start the API, check readiness and rank visibility, then start the other services. Test a controlled submission before unpausing. A local test restored a snapshot to a second SQLite connection. A complete remote disaster recovery drill is still required.

## Correct labels

Pause uploads and the queue, wait for jobs to finish, back up the old truth and vectors, and replace the configured CSV on the server. Recreate the evaluator bind mount after an atomic file replacement. Set rescore to the corrected file’s lowercase SHA-256. The worker verifies the ID list and class order before calculating new metrics. Verify dataset_sha256 and any rescore_error before resuming. Changing the image IDs or class ordering requires a separate migration.

## Student help

A student whose CLI says "Cannot reach the Cynaptics server" should open the portal first. If the portal works, check SDK_ENABLED and the tunnel. A lost or shared laptop: revoke the session under CLI sessions on the student's My info, or ask them to run `cynaptics sessions` and `cynaptics logout`. Mentor changes take effect on the student's next refresh. Import a corrected CSV or edit one student under Mentors.
