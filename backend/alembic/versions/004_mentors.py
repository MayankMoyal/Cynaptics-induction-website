"""Mentor assignments, keyed by a student's verified email or roll number.

Assignments can exist before a student signs in, so they are not columns on users.
"""
from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""CREATE TABLE mentor_assignments(
        id INTEGER PRIMARY KEY,
        student_email TEXT UNIQUE COLLATE NOCASE,
        roll_number TEXT UNIQUE COLLATE NOCASE,
        mentor_name TEXT NOT NULL,
        mentor_email TEXT,
        mentor_phone TEXT,
        updated_by TEXT,
        updated_at INTEGER DEFAULT(unixepoch()),
        CHECK(student_email IS NOT NULL OR roll_number IS NOT NULL))""")


def downgrade():
    op.execute("DROP TABLE mentor_assignments")
