"""Add user-approved long-term memories."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversations", sa.Column("summary", sa.Text(), nullable=False, server_default="")
    )
    op.add_column(
        "users", sa.Column("memory_enabled", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.create_table(
        "memories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("content", sa.String(1000), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_memories_user_id_created_at", "memories", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_memories_user_id_created_at", table_name="memories")
    op.drop_table("memories")
    op.drop_column("users", "memory_enabled")
    op.drop_column("conversations", "summary")
