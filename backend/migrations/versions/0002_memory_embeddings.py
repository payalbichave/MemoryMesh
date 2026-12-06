"""Add optional persisted OpenAI embedding vectors."""
from alembic import op
import sqlalchemy as sa

revision = "0002_memory_embeddings"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("memories")}
    if "embedding" not in columns:
        op.add_column("memories", sa.Column("embedding", sa.JSON(), nullable=True))

def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("memories")}
    if "embedding" in columns:
        op.drop_column("memories", "embedding")
