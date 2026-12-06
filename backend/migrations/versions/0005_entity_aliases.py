"""Add account-scoped explicit entity aliases."""

from alembic import op
import sqlalchemy as sa


revision = "0005_entity_aliases"
down_revision = "0004_dependency_review"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "entity_aliases" not in inspector.get_table_names():
        op.create_table(
            "entity_aliases",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("canonical_entity", sa.String(length=255), nullable=False),
            sa.Column("canonical_key", sa.String(length=255), nullable=False),
            sa.Column("alias", sa.String(length=255), nullable=False),
            sa.Column("normalized_alias", sa.String(length=255), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "normalized_alias", name="uq_entity_alias_user_name"),
        )
    indexes = {index["name"] for index in inspector.get_indexes("entity_aliases")}
    if "ix_entity_aliases_user_id" not in indexes:
        op.create_index("ix_entity_aliases_user_id", "entity_aliases", ["user_id"])
    if "ix_entity_aliases_canonical_key" not in indexes:
        op.create_index("ix_entity_aliases_canonical_key", "entity_aliases", ["canonical_key"])
    if "ix_entity_alias_user_canonical" not in indexes:
        op.create_index("ix_entity_alias_user_canonical", "entity_aliases", ["user_id", "canonical_key"])


def downgrade():
    if "entity_aliases" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("entity_aliases")
