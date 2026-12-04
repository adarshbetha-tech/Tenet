"""T6 schema: AI conversations, messages, tool runs, and minor financial learning progress.

Revision ID: 0010_t6_ai_assistant_and_learning
Revises: 0009_t5_business_erp
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0010_t6_ai_assistant_and_learning"
down_revision: Union[str, Sequence[str], None] = "0009_t5_business_erp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False, server_default="FinSight Assistant"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_conversations_user_id", "ai_conversations", ["user_id"], unique=False)
    op.create_index("ix_ai_conversations_workspace_id", "ai_conversations", ["workspace_id"], unique=False)
    op.create_index("ix_ai_conv_ws_user_updated", "ai_conversations", ["workspace_id", "user_id", "updated_at"], unique=False)

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("conversation_id", sa.String(length=36), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_response", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant', 'system')", name="ck_ai_message_role"),
    )
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"], unique=False)
    op.create_index("ix_ai_messages_workspace_id", "ai_messages", ["workspace_id"], unique=False)
    op.create_index("ix_ai_msg_conv_created", "ai_messages", ["conversation_id", "created_at"], unique=False)

    op.create_table(
        "ai_tool_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("conversation_id", sa.String(length=36), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.String(length=36), sa.ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=64), nullable=False),
        sa.Column("tool_name", sa.String(length=80), nullable=False),
        sa.Column("sanitized_arguments", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="success"),
        sa.Column("execution_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_tool_runs_conversation_id", "ai_tool_runs", ["conversation_id"], unique=False)
    op.create_index("ix_ai_tool_runs_message_id", "ai_tool_runs", ["message_id"], unique=False)
    op.create_index("ix_ai_tool_runs_workspace_id", "ai_tool_runs", ["workspace_id"], unique=False)
    op.create_index("ix_ai_tool_ws_created", "ai_tool_runs", ["workspace_id", "created_at"], unique=False)

    op.create_table(
        "minor_learning_progress",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("module_slug", sa.String(length=64), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("score_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct_answers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_answers", sa.JSON(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", "module_slug", name="uq_minor_learn_ws_user_mod"),
        sa.CheckConstraint("score_pct >= 0 AND score_pct <= 100", name="ck_minor_learn_score_range"),
    )
    op.create_index("ix_minor_learning_progress_workspace_id", "minor_learning_progress", ["workspace_id"], unique=False)
    op.create_index("ix_minor_learning_progress_user_id", "minor_learning_progress", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_minor_learning_progress_user_id", table_name="minor_learning_progress")
    op.drop_index("ix_minor_learning_progress_workspace_id", table_name="minor_learning_progress")
    op.drop_table("minor_learning_progress")

    op.drop_index("ix_ai_tool_ws_created", table_name="ai_tool_runs")
    op.drop_index("ix_ai_tool_runs_workspace_id", table_name="ai_tool_runs")
    op.drop_index("ix_ai_tool_runs_message_id", table_name="ai_tool_runs")
    op.drop_index("ix_ai_tool_runs_conversation_id", table_name="ai_tool_runs")
    op.drop_table("ai_tool_runs")

    op.drop_index("ix_ai_msg_conv_created", table_name="ai_messages")
    op.drop_index("ix_ai_messages_workspace_id", table_name="ai_messages")
    op.drop_index("ix_ai_messages_conversation_id", table_name="ai_messages")
    op.drop_table("ai_messages")

    op.drop_index("ix_ai_conv_ws_user_updated", table_name="ai_conversations")
    op.drop_index("ix_ai_conversations_workspace_id", table_name="ai_conversations")
    op.drop_index("ix_ai_conversations_user_id", table_name="ai_conversations")
    op.drop_table("ai_conversations")
