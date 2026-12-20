# Organiser guide

For the local demo, enter owner@iiti.ac.in through the emulator. Open Admin in the navigation. Only the owner can add or remove administrators. The owner account is locked. Use the exact lowercase email for confirmation.

Select a section, search its records and use View to select a target. Choose the action and provide a value where needed. Enter a reason of at least ten characters, then type the target exactly. Check the audit section after changes. A user identifier is a Firebase UID. A submission or case uses its numeric ID.

- Announcements supports Markdown preview, levels, audience, pinning, schedules and expiry. Use comma-separated UIDs for selected recipients.
- Cases lists the earliest submission first within each pair. Compare retained files and membership details. Assign using an admin email. Warn through Users. Invalidate specific submissions or disqualify users before confirming a case if those penalties are intended. Dismissal releases holds unless another high-severity case is open.
- Shortlists generates a draft from scores. Use add or remove with a UID. Move accepts UID,rank. Inspect Entries before publishing. Unpublish retains the historical list. Generate a fresh draft to create another version.
- Settings accepts pause, pause_queue, maintenance and reveal as 0 or 1. The freeze value is a Unix timestamp or 0. Set quota to the allowed count, scan to all or a submission ID, and backup to 1. Reveal requires the configured deadline to have passed.
- Use the queue priority action from Submissions. A retry needs retained source. Use the rescore process in RUNBOOK for corrected labels. Search by submission UUID for duplicate cases.
- Audit is read-only. Treat all CSV exports as private.
