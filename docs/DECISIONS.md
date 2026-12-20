# Implementation decisions

The original build brief is archived with the external testing environment. The repository root contains the application.

## Identity

Production and CI target Python 3.12. The Windows development environment uses an existing 3.11 installation and inherits its site packages. New test dependencies are isolated in .dev. Do not use that environment for unrelated tools. Pip reported conflicts involving CrewAI, Databricks and OpenTelemetry. The earlier workspace Python 3.12 installation remains untouched.

The Firebase Admin SDK verifies tokens. Emulator mode is restricted to development. The local Compose stack binds the emulator and API to loopback. Never expose this stack to students. Admin seed entries are inserted in the same transaction as the first-start marker. Role checks use SQLite on every request. Administrator changes and audit records commit together. Triggers prevent accidental updates and deletes, but cannot protect against a database owner.

## Verification

Run `python -B -m pytest -p no:cacheprovider` from backend with the test dependencies installed in an isolated environment. Use uv for new Python installations. Local Compose startup and the emulator sign-in smoke test passed for institute and lookalike domains.

## Fairness

Never change CYNAPTICS_NAMESPACE during a competition. The demo default is 22c44d5b-8cca-4622-9d62-10c965b8b518. Use the same namespace in the checker and server. Freeze the starter submission before opening uploads. With one in-flight job allowed, a burst from one person can accept only one job. Tests finish the job between bursts and check the rolling ceiling separately.

The provisional public/private split is half by seeded image-ID order. Wrong-answer agreement uses all images where either model erred as the denominator. Two perfect models have no shared mistakes and get zero for this measure.

## Interface

Figma node 2:552 was visible via the shared browser link. Inspection was unavailable. The organiser approved creative interpretation. The cyan and navy theme, pixel grid and angular typography use locally authored values. The network uses Canvas with a reduced-motion mode, the case comparison uses native side-by-side source views, and the demo login uses Firebase Emulator REST. The release source selects the Firebase JS SDK when installed.
