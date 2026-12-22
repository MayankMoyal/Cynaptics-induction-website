"""Store participant roles and preserve grants made before first sign-in."""
from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'student'
        CHECK (role IN ('student', 'admin', 'owner'))""")
    op.execute("""ALTER TABLE admins ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'
        CHECK (role IN ('admin', 'owner'))""")
    op.execute("UPDATE users SET role='admin' WHERE email IN (SELECT email FROM admins)")


def downgrade():
    raise RuntimeError("Restore a snapshot to preserve role assignments")
