"""Track when a valid-from value was assumed from transaction time."""
from alembic import op
import sqlalchemy as sa

revision = "0003_inferred_valid_start"
down_revision = "0002_memory_embeddings"
branch_labels = None
depends_on = None

def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("memories")}
    if "valid_from_inferred" not in columns:
        op.add_column("memories", sa.Column("valid_from_inferred", sa.Boolean(), nullable=False, server_default=sa.false()))

def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("memories")}
    if "valid_from_inferred" in columns:
        op.drop_column("memories", "valid_from_inferred")
