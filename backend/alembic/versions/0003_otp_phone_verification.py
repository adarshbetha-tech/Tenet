"""Add verified phone ownership and persistent otp_challenges table.

Revision ID: 0003_otp_phone_verif
Revises: 0002_four_ws_money
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa

from app.services.otp.phone import normalize_indian_phone

revision: str = "0003_otp_phone_verif"
down_revision: Union[str, Sequence[str], None] = "0002_four_ws_money"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("users", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True))

    # Safely normalize existing valid Indian mobile numbers to E.164 and preserve data.
    # Leave phone_verified_at NULL for legacy unverified rows; clear duplicate unverified placeholders cleanly.
    if context.is_offline_mode():
        rows = []
    else:
        rows = bind.execute(sa.text("SELECT id, email, phone_number FROM users WHERE phone_number IS NOT NULL")).fetchall()
    seen_phones: set[str] = set()
    for uid, _email, raw_phone in rows:
        try:
            normalized = normalize_indian_phone(str(raw_phone))
        except ValueError:
            normalized = None
        if normalized and normalized in seen_phones:
            # Avoid duplicate placeholder phone strings across legacy accounts
            normalized = None
        elif normalized:
            seen_phones.add(normalized)
        bind.execute(
            sa.text("UPDATE users SET phone_number = :phone WHERE id = :uid"),
            {"phone": normalized, "uid": uid},
        )

    op.create_index("ix_users_phone_number", "users", ["phone_number"], unique=False)
    op.create_index(
        "uq_users_verified_phone",
        "users",
        ["phone_number"],
        unique=True,
        sqlite_where=sa.text("phone_verified_at IS NOT NULL"),
        postgresql_where=sa.text("phone_verified_at IS NOT NULL"),
    )

    op.create_table(
        "otp_challenges",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("phone_number", sa.String(length=20), nullable=False),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("registration_email", sa.String(length=255), nullable=True),
        sa.Column("request_ip", sa.String(length=64), nullable=True),
        sa.Column("provider", sa.String(length=20), nullable=False, server_default="twilio"),
        sa.Column("provider_verification_sid", sa.String(length=128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("resend_available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resend_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_token_jti", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE", name="fk_otp_user"),
        sa.CheckConstraint("purpose IN ('register', 'login', 'phone_verify')", name="ck_otp_purpose_valid"),
        sa.CheckConstraint("attempt_count >= 0", name="ck_otp_attempt_non_negative"),
        sa.CheckConstraint("max_attempts > 0", name="ck_otp_max_attempts_pos"),
        sa.CheckConstraint(
            "status IN ('pending', 'verified', 'consumed', 'expired', 'locked', 'superseded', 'failed')",
            name="ck_otp_status_valid",
        ),
        sa.UniqueConstraint("verification_token_jti", name="uq_otp_verification_token_jti"),
    )
    op.create_index("ix_otp_challenges_phone_number", "otp_challenges", ["phone_number"])
    op.create_index("ix_otp_challenges_user_id", "otp_challenges", ["user_id"])
    op.create_index("ix_otp_phone_purpose_created", "otp_challenges", ["phone_number", "purpose", "created_at"])
    op.create_index("ix_otp_ip_created", "otp_challenges", ["request_ip", "created_at"])
    op.create_index("ix_otp_expires_at", "otp_challenges", ["expires_at"])


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"
    op.drop_index("ix_otp_expires_at", table_name="otp_challenges")
    op.drop_index("ix_otp_ip_created", table_name="otp_challenges")
    op.drop_index("ix_otp_phone_purpose_created", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_user_id", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_phone_number", table_name="otp_challenges")
    op.drop_table("otp_challenges")

    op.drop_index("uq_users_verified_phone", table_name="users")
    op.drop_index("ix_users_phone_number", table_name="users")

    with op.batch_alter_table("users", recreate=recreate_mode) as batch:
        batch.drop_column("phone_verified_at")
