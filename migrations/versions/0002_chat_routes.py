"""Private chat route generations."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("chat_routes",
        sa.Column("project_id", sa.String(120), sa.ForeignKey("projects.id"), primary_key=True),
        sa.Column("generation", sa.Integer(), primary_key=True),
        sa.Column("chat_url", sa.String(512), nullable=False, unique=True),
        sa.Column("checkpoint_hash", sa.String(64), nullable=True),
        sa.Column("handoff_confirmed", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))

def downgrade():
    op.drop_table("chat_routes")
