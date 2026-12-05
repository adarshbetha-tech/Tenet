"""Onboarding progress persistence, extended bank account metadata, unified OTP purpose, and AA BankConsent table.

Revision ID: 0011_onboarding_and_aa_consent
Revises: 0010_t6_ai_assistant_and_learning
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011_onboarding_and_aa_consent"
down_revision: Union[str, Sequence[str], None] = "0010_t6_ai_assistant_and_learning"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    op.create_table(
        "bank_consents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_name", sa.String(length=120), nullable=False, server_default="TENET AA Sandbox"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("bank_name", sa.String(length=100), nullable=False),
        sa.Column("account_type", sa.String(length=50), nullable=False, server_default="savings"),
        sa.Column("account_holder_name", sa.String(length=150), nullable=True),
        sa.Column("ifsc_code", sa.String(length=20), nullable=True),
        sa.Column("nickname", sa.String(length=100), nullable=True),
        sa.Column("consent_handle", sa.String(length=120), nullable=False),
        sa.Column("redirect_url", sa.String(length=500), nullable=True),
        sa.Column("discovered_accounts", sa.JSON(), nullable=True),
        sa.Column("selected_account_ref", sa.String(length=120), nullable=True),
        sa.Column("selected_account_mask", sa.String(length=50), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("error_reason", sa.String(length=255), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'revoked', 'failed')",
            name="ck_bank_consent_status_valid",
        ),
        sa.UniqueConstraint("consent_handle", name="uq_bank_consents_handle"),
    )
    op.create_index("ix_bank_consents_workspace_id", "bank_consents", ["workspace_id"], unique=False)
    op.create_index("ix_bank_consents_user_id", "bank_consents", ["user_id"], unique=False)
    op.create_index("ix_bank_consents_account_id", "bank_consents", ["account_id"], unique=False)
    op.create_index("ix_bank_consents_status", "bank_consents", ["status"], unique=False)
    op.create_index("ix_bank_consents_ws_status", "bank_consents", ["workspace_id", "status"], unique=False)

    op.add_column("users", sa.Column("onboarding_status", sa.String(length=30), nullable=False, server_default="completed"))
    op.add_column("users", sa.Column("onboarding_step", sa.Integer(), nullable=False, server_default="7"))
    op.add_column("users", sa.Column("onboarding_metadata", sa.JSON(), nullable=True))

    op.add_column("workspaces", sa.Column("profile_metadata", sa.JSON(), nullable=True))
    op.add_column("workspaces", sa.Column("onboarding_completed", sa.Boolean(), nullable=False, server_default=sa.true()))

    op.add_column("accounts", sa.Column("nickname", sa.String(length=100), nullable=True))
    op.add_column("accounts", sa.Column("account_holder_name", sa.String(length=150), nullable=True))
    op.add_column("accounts", sa.Column("ifsc_code", sa.String(length=20), nullable=True))
    op.add_column("accounts", sa.Column("connection_source", sa.String(length=30), nullable=False, server_default="manual"))
    op.add_column("accounts", sa.Column("connection_status", sa.String(length=30), nullable=False, server_default="connected"))
    op.add_column("accounts", sa.Column("provider_account_ref", sa.String(length=120), nullable=True))
    op.add_column("accounts", sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("raw_ingests", sa.Column("bank_consent_id", sa.String(length=36), nullable=True))
    op.add_column("raw_ingests", sa.Column("sync_source", sa.String(length=30), nullable=False, server_default="upload"))
    op.create_index("ix_raw_ingests_bank_consent_id", "raw_ingests", ["bank_consent_id"], unique=False)
    if bind.dialect.name != "sqlite":
        op.create_foreign_key(
            "fk_raw_ingest_bank_consent",
            "raw_ingests",
            "bank_consents",
            ["bank_consent_id"],
            ["id"],
            ondelete="SET NULL",
        )

    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("otp_challenges", recreate="always") as batch:
            batch.drop_constraint("ck_otp_purpose_valid", type_="check")
            batch.create_check_constraint(
                "ck_otp_purpose_valid",
                "purpose IN ('register', 'login', 'phone_verify', 'unified')",
            )
    else:
        op.drop_constraint("ck_otp_purpose_valid", "otp_challenges", type_="check")
        op.create_check_constraint(
            "ck_otp_purpose_valid",
            "otp_challenges",
            "purpose IN ('register', 'login', 'phone_verify', 'unified')",
        )


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("otp_challenges", recreate="always") as batch:
            batch.drop_constraint("ck_otp_purpose_valid", type_="check")
            batch.create_check_constraint(
                "ck_otp_purpose_valid",
                "purpose IN ('register', 'login', 'phone_verify')",
            )
    else:
        op.drop_constraint("ck_otp_purpose_valid", "otp_challenges", type_="check")
        op.create_check_constraint(
            "ck_otp_purpose_valid",
            "otp_challenges",
            "purpose IN ('register', 'login', 'phone_verify')",
        )

    if bind.dialect.name != "sqlite":
        op.drop_constraint("fk_raw_ingest_bank_consent", "raw_ingests", type_="foreignkey")
    op.drop_index("ix_raw_ingests_bank_consent_id", table_name="raw_ingests")
    with op.batch_alter_table("raw_ingests", recreate="auto") as batch:
        batch.drop_column("sync_source")
        batch.drop_column("bank_consent_id")

    with op.batch_alter_table("accounts", recreate=recreate_mode) as batch:
        batch.drop_column("last_synced_at")
        batch.drop_column("provider_account_ref")
        batch.drop_column("connection_status")
        batch.drop_column("connection_source")
        batch.drop_column("ifsc_code")
        batch.drop_column("account_holder_name")
        batch.drop_column("nickname")

    with op.batch_alter_table("workspaces", recreate=recreate_mode) as batch:
        batch.drop_column("onboarding_completed")
        batch.drop_column("profile_metadata")

    with op.batch_alter_table("users", recreate=recreate_mode) as batch:
        batch.drop_column("onboarding_metadata")
        batch.drop_column("onboarding_step")
        batch.drop_column("onboarding_status")

    op.drop_index("ix_bank_consents_ws_status", table_name="bank_consents")
    op.drop_index("ix_bank_consents_status", table_name="bank_consents")
    op.drop_index("ix_bank_consents_account_id", table_name="bank_consents")
    op.drop_index("ix_bank_consents_user_id", table_name="bank_consents")
    op.drop_index("ix_bank_consents_workspace_id", table_name="bank_consents")
    op.drop_table("bank_consents")
