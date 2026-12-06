"""Persist dependency revalidation decisions."""
from alembic import op
import sqlalchemy as sa

revision = "0004_dependency_review"
down_revision = "0003_inferred_valid_start"
branch_labels = None
depends_on = None

def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("dependencies")}
    if "reviewed_at" not in columns:
        op.add_column("dependencies", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    if "review_note" not in columns:
        op.add_column("dependencies", sa.Column("review_note", sa.Text(), nullable=True))

def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("dependencies")}
    if "review_note" in columns:
        op.drop_column("dependencies", "review_note")
    if "reviewed_at" in columns:
        op.drop_column("dependencies", "reviewed_at")
