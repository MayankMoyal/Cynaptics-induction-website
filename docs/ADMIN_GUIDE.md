# Organiser guide

For the local demo, enter owner@iiti.ac.in through the emulator. Open Admin in the navigation. Owners add and remove admins under Admin access. The account in SUPER_ADMIN_EMAIL is the primary owner: it is locked, and only it can make someone an Owner or take Owner away. Use the exact lowercase email for confirmation.

Select a section, search its records and use View to select a target. Choose the action and provide a value where needed. Enter a reason of at least ten characters, then type the target exactly. Check the audit section after changes. A user identifier is a Firebase UID. A submission or case uses its numeric ID.

- Announcements supports Markdown preview, levels, audience, pinning, schedules and expiry. Use comma-separated UIDs for selected recipients.
- Cases lists the earliest submission first within each pair. Compare retained files and membership details. Assign using an admin email. Warn through Users. Invalidate specific submissions or disqualify users before confirming a case if those penalties are intended. Dismissal releases holds unless another high-severity case is open.
- Shortlists generates a draft from scores. Use add or remove with a UID. Move accepts UID,rank. Inspect Entries before publishing. Unpublish retains the historical list. Generate a fresh draft to create another version.
- Owners control the leaderboard in Settings. Show leaderboard to students turns it on or off; Open leaderboard after (days) hides it now and opens it by itself after that many days (0 cancels). While it is closed, students see a message with the opening date on the portal and in the CLI, and admins still see the full rankings.
- Settings accepts pause, pause_queue, maintenance and reveal as 0 or 1. The freeze value is a Unix timestamp or 0. Set quota to the allowed count, scan to all or a submission ID, and backup to 1. Reveal requires the configured deadline to have passed.
- Use the queue priority action from Submissions. A retry needs retained source. Use the rescore process in RUNBOOK for corrected labels. Search by submission UUID for duplicate cases.
- Audit is read-only. Treat all CSV exports as private.

## Mentors

Open Mentors in the console. Download the template, fill one row per student and import it. Match each student by `student_email` (their verified @iiti.ac.in address, preferred) or `roll_number` (what they type in their profile). Give `mentor_name` and at least one of `mentor_phone` or `mentor_email`. An import with any invalid row changes nothing and lists each line to fix. Tick Replace to clear earlier assignments first. Students who have not signed in yet see their mentor as soon as they register; the Waiting count shows them. To change one student, open them on the Students page and use the Mentor form. Every import and change is in the audit log. Students see the name, a call and WhatsApp link, and the email on My info, and the same details in `cynaptics whoami` and on the CLI home screen.

## Owners

Owners have every power in the console: settings, training releases, submission limits, the leaderboard switch and admin access. The primary owner is the address in SUPER_ADMIN_EMAIL on the server. Open Admin access, type an @iiti.ac.in address, choose Owner and confirm with a reason. Use Make admin or Remove to take it back. Other owners can add and remove admins but cannot change owners, and nobody can change their own access. Changes apply on the person's next request and appear in the audit log. Admins never see who the owners are.
