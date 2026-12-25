"""Add opt-in watch queues and document-grounded knowledge graph storage."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watch_folders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "path", name="uq_watch_folders_user_id_path"),
    )
    op.create_index("ix_watch_folders_user_id", "watch_folders", ["user_id"])
    op.create_table(
        "watched_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "watch_folder_id",
            sa.Integer(),
            sa.ForeignKey("watch_folders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("watch_folder_id", "path", name="uq_watched_files_folder_id_path"),
    )
    op.create_index("ix_watched_files_watch_folder_id", "watched_files", ["watch_folder_id"])
    op.create_table(
        "graph_entities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("normalized_name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "normalized_name", name="uq_graph_entities_user_id_normalized_name"
        ),
    )
    op.create_index("ix_graph_entities_user_id", "graph_entities", ["user_id"])
    op.create_table(
        "graph_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "entity_id",
            sa.Integer(),
            sa.ForeignKey("graph_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_chunk", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.UniqueConstraint(
            "entity_id", "document_id", name="uq_graph_evidence_entity_id_document_id"
        ),
    )
    op.create_index("ix_graph_evidence_user_id", "graph_evidence", ["user_id"])
    op.create_index("ix_graph_evidence_entity_id", "graph_evidence", ["entity_id"])
    op.create_index("ix_graph_evidence_document_id", "graph_evidence", ["document_id"])
    op.create_table(
        "graph_relations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "source_id",
            sa.Integer(),
            sa.ForeignKey("graph_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_id",
            sa.Integer(),
            sa.ForeignKey("graph_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relation", sa.String(100), nullable=False),
        sa.Column("source_chunk", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.UniqueConstraint(
            "document_id",
            "source_id",
            "target_id",
            "relation",
            name="uq_graph_relations_document_id_source_id_target_id_relation",
        ),
    )
    for column in ("user_id", "source_id", "target_id", "document_id"):
        op.create_index(f"ix_graph_relations_{column}", "graph_relations", [column])


def downgrade() -> None:
    for column in ("user_id", "source_id", "target_id", "document_id"):
        op.drop_index(f"ix_graph_relations_{column}", table_name="graph_relations")
    op.drop_table("graph_relations")
    for column in ("user_id", "entity_id", "document_id"):
        op.drop_index(f"ix_graph_evidence_{column}", table_name="graph_evidence")
    op.drop_table("graph_evidence")
    op.drop_index("ix_graph_entities_user_id", table_name="graph_entities")
    op.drop_table("graph_entities")
    op.drop_index("ix_watched_files_watch_folder_id", table_name="watched_files")
    op.drop_table("watched_files")
    op.drop_index("ix_watch_folders_user_id", table_name="watch_folders")
    op.drop_table("watch_folders")
