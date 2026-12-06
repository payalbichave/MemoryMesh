"""Add auth_provider and google_sub columns to users for Google OAuth."""

from alembic import op
import sqlalchemy as sa


revision = "0006_google_auth"
down_revision = "0005_entity_aliases"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {col["name"] for col in inspector.get_columns("users")}
    if "auth_provider" not in cols:
        op.add_column(
            "users",
            sa.Column("auth_provider", sa.String(length=32), nullable=False, server_default="local"),
        )
    if "google_sub" not in cols:
        op.add_column("users", sa.Column("google_sub", sa.String(length=255), nullable=True))
    indexes = {idx["name"] for idx in inspector.get_indexes("users")}
    if "ix_users_google_sub" not in indexes:
        op.create_index("ix_users_google_sub", "users", ["google_sub"], unique=True)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {idx["name"] for idx in inspector.get_indexes("users")}
    if "ix_users_google_sub" in indexes:
        op.drop_index("ix_users_google_sub", table_name="users")
    cols = {col["name"] for col in inspector.get_columns("users")}
    if "google_sub" in cols:
        op.drop_column("users", "google_sub")
    if "auth_provider" in cols:
        op.drop_column("users", "auth_provider")
