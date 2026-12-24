"""Store user-scoped chat personas and their local model and voice choices."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "personas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("voice_id", sa.String(128), nullable=True),
        sa.Column("voice_speed", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "name", name="uq_personas_user_id_name"),
        sa.CheckConstraint(
            "voice_speed >= 0.5 AND voice_speed <= 2.0", name="ck_personas_voice_speed_valid"
        ),
    )
    op.create_index("ix_personas_user_id", "personas", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_personas_user_id", table_name="personas")
    op.drop_table("personas")
