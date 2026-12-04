"""Upgrade to 4-workspace architecture & exact integer minor-unit (paise) money.

Revision ID: 0002_four_workspaces_exact_money
Revises: 0001_round0_baseline
Create Date: 2026-12-04
"""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence, Union
import uuid

from alembic import context, op
import sqlalchemy as sa

from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, rupees_to_paise

revision: str = "0002_four_ws_money"
down_revision: Union[str, Sequence[str], None] = "0001_round0_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_paise(val) -> int:
    if val is None:
        return 0
    return rupees_to_paise(val)


def _paise_to_float(paise: int | None) -> float:
    if paise is None:
        return 0.0
    return float((Decimal(int(paise)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _fetchall(bind, query) -> list:
    if context.is_offline_mode():
        return []
    return bind.execute(query).fetchall()


def _ensure_user_workspace(bind, user_ws_map: dict[str, str], user_id: str, ws_type: str, full_name: str = "User") -> str:
    key = f"{user_id}:{ws_type}"
    if key in user_ws_map:
        return user_ws_map[key]

    existing = bind.execute(
        sa.text(
            "SELECT id FROM workspaces WHERE owner_user_id = :uid AND workspace_type = :wtype LIMIT 1"
        ),
        {"uid": user_id, "wtype": ws_type},
    ).fetchone()
    if existing:
        user_ws_map[key] = existing[0]
        return existing[0]

    ws_id = str(uuid.uuid4())
    now = _utc_now()
    label = {
        "personal": f"{full_name}'s Personal Finance",
        "minor": f"{full_name}'s Minor Finance",
        "parent": f"{full_name}'s Parent Finance",
        "business": f"{full_name}'s Business Finance",
    }.get(ws_type, f"{full_name}'s Workspace")

    bind.execute(
        sa.text(
            """
            INSERT INTO workspaces (id, name, workspace_type, owner_user_id, currency, is_active, created_at, updated_at)
            VALUES (:id, :name, :wtype, :uid, 'INR', :active, :now, :now)
            """
        ),
        {"id": ws_id, "name": label, "wtype": ws_type, "uid": user_id, "active": True, "now": now},
    )
    mem_role = {
        "personal": "owner",
        "minor": "minor_member",
        "parent": "parent_guardian",
        "business": "owner",
    }.get(ws_type, "owner")
    bind.execute(
        sa.text(
            """
            INSERT INTO workspace_memberships (id, workspace_id, user_id, role, status, created_at, updated_at)
            VALUES (:id, :ws_id, :uid, :role, 'active', :now, :now)
            """
        ),
        {"id": str(uuid.uuid4()), "ws_id": ws_id, "uid": user_id, "role": mem_role, "now": now},
    )
    user_ws_map[key] = ws_id
    return ws_id


def upgrade() -> None:
    bind = op.get_bind()
    inspector = None if context.is_offline_mode() else sa.inspect(bind)

    # 1. Create new core tables
    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("workspace_type", sa.String(length=30), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "workspace_type IN ('personal', 'minor', 'parent', 'business')",
            name="ck_workspace_type_valid",
        ),
    )
    op.create_index("ix_workspaces_workspace_type", "workspaces", ["workspace_type"])
    op.create_index("ix_workspaces_owner_user_id", "workspaces", ["owner_user_id"])
    op.create_index("ix_workspaces_owner_type", "workspaces", ["owner_user_id", "workspace_type"])

    op.create_table(
        "workspace_memberships",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False, server_default="owner"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_membership_ws_user"),
        sa.CheckConstraint(
            "role IN ('owner', 'parent_guardian', 'minor_member', 'business_manager', 'viewer')",
            name="ck_membership_role_valid",
        ),
        sa.CheckConstraint("status IN ('active', 'invited', 'suspended')", name="ck_membership_status_valid"),
    )
    op.create_index("ix_workspace_memberships_workspace_id", "workspace_memberships", ["workspace_id"])
    op.create_index("ix_workspace_memberships_user_id", "workspace_memberships", ["user_id"])

    op.create_table(
        "parent_minor_links",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("parent_workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("minor_workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("link_status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("allowance_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("allowance_frequency", sa.String(length=20), nullable=False, server_default="monthly"),
        sa.Column("daily_limit_minor", sa.BigInteger(), nullable=True),
        sa.Column("monthly_limit_minor", sa.BigInteger(), nullable=False, server_default="500000"),
        sa.Column(
            "approval_threshold_minor",
            sa.BigInteger(),
            nullable=False,
            server_default=str(DEFAULT_APPROVAL_THRESHOLD_MINOR),
        ),
        sa.Column("merchant_blocklist", sa.JSON(), nullable=False),
        sa.Column("education_mode", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("parent_workspace_id", "minor_workspace_id", name="uq_parent_minor_link"),
        sa.CheckConstraint("parent_workspace_id != minor_workspace_id", name="ck_parent_minor_distinct"),
        sa.CheckConstraint("link_status IN ('pending', 'active', 'paused', 'revoked')", name="ck_parent_minor_link_status"),
        sa.CheckConstraint("allowance_amount_minor >= 0", name="ck_allowance_non_negative"),
        sa.CheckConstraint("monthly_limit_minor >= 0", name="ck_monthly_limit_non_negative"),
        sa.CheckConstraint("approval_threshold_minor >= 0", name="ck_threshold_non_negative"),
    )
    op.create_index("ix_parent_minor_links_parent_workspace_id", "parent_minor_links", ["parent_workspace_id"])
    op.create_index("ix_parent_minor_links_minor_workspace_id", "parent_minor_links", ["minor_workspace_id"])
    op.create_index("ix_parent_minor_links_link_status", "parent_minor_links", ["link_status"])

    # Backfill default workspaces for all pre-existing users
    users_rows = _fetchall(bind, sa.text("SELECT id, full_name, role FROM users"))
    user_name_map: dict[str, str] = {}
    user_ws_map: dict[str, str] = {}
    for uid, full_name, legacy_role in users_rows:
        user_name_map[uid] = full_name or "User"
        ws_type = "business" if legacy_role == "business" else ("minor" if legacy_role == "teen" else ("parent" if legacy_role == "parent" else "personal"))
        # Always ensure a personal workspace exists, plus their legacy role workspace if distinct
        _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map[uid])
        if ws_type != "personal":
            _ensure_user_workspace(bind, user_ws_map, uid, ws_type, user_name_map[uid])

    # 2. Migrate accounts (workspace_id + available/posted minor units)
    with op.batch_alter_table("accounts", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("account_name", sa.String(length=150), nullable=False, server_default="Primary Account"))
        batch.add_column(sa.Column("available_balance_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("posted_balance_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()))

    for acc_id, uid, bank_name, bal in _fetchall(
        bind, sa.text("SELECT id, user_id, bank_name, balance FROM accounts")
    ):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        paise = _safe_paise(bal)
        bind.execute(
            sa.text(
                """
                UPDATE accounts
                SET workspace_id = :ws_id,
                    account_name = :aname,
                    available_balance_minor = :paise,
                    posted_balance_minor = :paise
                WHERE id = :id
                """
            ),
            {"ws_id": ws_id, "aname": f"{bank_name or 'Primary'} Account", "paise": paise, "id": acc_id},
        )

    with op.batch_alter_table("accounts", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key("fk_accounts_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_accounts_workspace_id", ["workspace_id"])
        batch.drop_column("balance")

    # 3. Migrate categories (workspace_id nullable + monthly_budget_minor)
    if inspector is not None:
        cat_uqs = [uq["name"] for uq in inspector.get_unique_constraints("categories") if uq.get("name")]
        cat_idxs = [idx["name"] for idx in inspector.get_indexes("categories") if idx.get("name")]
    else:
        cat_uqs = ["categories_name_key"] if bind.dialect.name == "postgresql" else []
        cat_idxs = ["ix_categories_slug"]
    with op.batch_alter_table("categories", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        for idx_name in cat_idxs:
            if idx_name == "ix_categories_slug":
                batch.drop_index(idx_name)
        for uq_name in cat_uqs:
            if not uq_name.startswith("sqlite_autoindex"):
                batch.drop_constraint(uq_name, type_="unique")
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("monthly_budget_minor", sa.BigInteger(), nullable=False, server_default="0"))

    for cid, mb in _fetchall(bind, sa.text("SELECT id, monthly_budget FROM categories")):
        bind.execute(
            sa.text("UPDATE categories SET monthly_budget_minor = :paise WHERE id = :id"),
            {"paise": _safe_paise(mb), "id": cid},
        )

    # Rebuild clean categories table without anonymous unique(name) from sqlite_autoindex
    with op.batch_alter_table("categories", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_column("monthly_budget")
        batch.create_foreign_key("fk_categories_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_categories_workspace_id", ["workspace_id"])
        batch.create_index("ix_categories_slug", ["slug"])
        batch.create_unique_constraint("uq_category_ws_slug", ["workspace_id", "slug"])

    # 4. Migrate raw_ingests
    with op.batch_alter_table("raw_ingests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))

    for rid, uid in _fetchall(bind, sa.text("SELECT id, user_id FROM raw_ingests")):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        bind.execute(sa.text("UPDATE raw_ingests SET workspace_id = :ws WHERE id = :id"), {"ws": ws_id, "id": rid})

    with op.batch_alter_table("raw_ingests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key("fk_raw_ingests_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_raw_ingests_workspace_id", ["workspace_id"])

    # 5. Migrate transactions
    if inspector is not None:
        tx_idxs = [idx["name"] for idx in inspector.get_indexes("transactions") if idx.get("name")]
    else:
        tx_idxs = ["ix_transactions_dedupe_hash"]
    with op.batch_alter_table("transactions", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        if "ix_transactions_dedupe_hash" in tx_idxs:
            batch.drop_index("ix_transactions_dedupe_hash")
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("parent_transaction_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("direction", sa.String(length=10), nullable=False, server_default="debit"))
        batch.add_column(sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"))
        batch.add_column(sa.Column("balance_after_minor", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("explanation_text", sa.Text(), nullable=True))
        batch.add_column(sa.Column("flag_type", sa.String(length=50), nullable=True))
        batch.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))

    for tid, uid, amt, bal_after in _fetchall(
        bind, sa.text("SELECT id, user_id, amount, balance_after FROM transactions")
    ):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        signed_paise = _safe_paise(amt)
        direction = "credit" if signed_paise >= 0 else "debit"
        bind.execute(
            sa.text(
                """
                UPDATE transactions
                SET workspace_id = :ws_id,
                    amount_minor = :amt_minor,
                    direction = :dir,
                    txn_type = :dir,
                    balance_after_minor = :bal_after
                WHERE id = :id
                """
            ),
            {
                "ws_id": ws_id,
                "amt_minor": abs(signed_paise),
                "dir": direction,
                "bal_after": _safe_paise(bal_after) if bal_after is not None else None,
                "id": tid,
            },
        )

    with op.batch_alter_table("transactions", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("amount")
        batch.drop_column("balance_after")
        batch.create_foreign_key("fk_tx_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_tx_parent", "transactions", ["parent_transaction_id"], ["id"], ondelete="SET NULL")
        batch.create_unique_constraint("uq_tx_workspace_dedupe", ["workspace_id", "dedupe_hash"])
        batch.create_check_constraint("ck_tx_amount_minor_non_negative", "amount_minor >= 0")
        batch.create_check_constraint("ck_tx_direction_valid", "direction IN ('debit', 'credit')")
        batch.create_index("ix_transactions_workspace_id", ["workspace_id"])
        batch.create_index("ix_transactions_dedupe_hash", ["dedupe_hash"])
        batch.create_index("ix_transactions_needs_review", ["needs_review"])
        batch.create_index("ix_transactions_idempotency_key", ["idempotency_key"])
        batch.create_index("ix_tx_ws_date", ["workspace_id", "date"])

    # 6. Migrate merchant_rules
    with op.batch_alter_table("merchant_rules", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))

    for mid, uid in _fetchall(bind, sa.text("SELECT id, user_id FROM merchant_rules")):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        bind.execute(sa.text("UPDATE merchant_rules SET workspace_id = :ws WHERE id = :id"), {"ws": ws_id, "id": mid})

    with op.batch_alter_table("merchant_rules", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key("fk_rules_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_merchant_rules_workspace_id", ["workspace_id"])

    # 7. Migrate budgets
    with op.batch_alter_table("budgets", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("monthly_limit_minor", sa.BigInteger(), nullable=False, server_default="0"))

    for bid, uid, lim in _fetchall(bind, sa.text("SELECT id, user_id, monthly_limit FROM budgets")):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        bind.execute(
            sa.text("UPDATE budgets SET workspace_id = :ws, monthly_limit_minor = :lim WHERE id = :id"),
            {"ws": ws_id, "lim": _safe_paise(lim), "id": bid},
        )

    with op.batch_alter_table("budgets", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("monthly_limit")
        batch.create_foreign_key("fk_budgets_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_unique_constraint("uq_budget_ws_cat", ["workspace_id", "category_id"])
        batch.create_check_constraint("ck_budget_limit_non_negative", "monthly_limit_minor >= 0")
        batch.create_index("ix_budgets_workspace_id", ["workspace_id"])

    # 8. Migrate goals
    with op.batch_alter_table("goals", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("target_amount_minor", sa.BigInteger(), nullable=False, server_default="100"))
        batch.add_column(sa.Column("current_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))

    for gid, uid, tgt, cur in _fetchall(
        bind, sa.text("SELECT id, user_id, target_amount, current_amount FROM goals")
    ):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        bind.execute(
            sa.text(
                "UPDATE goals SET workspace_id = :ws, target_amount_minor = :tgt, current_amount_minor = :cur WHERE id = :id"
            ),
            {"ws": ws_id, "tgt": max(1, _safe_paise(tgt)), "cur": max(0, _safe_paise(cur)), "id": gid},
        )

    with op.batch_alter_table("goals", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("target_amount")
        batch.drop_column("current_amount")
        batch.create_foreign_key("fk_goals_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_check_constraint("ck_goal_target_positive", "target_amount_minor > 0")
        batch.create_check_constraint("ck_goal_current_non_negative", "current_amount_minor >= 0")
        batch.create_index("ix_goals_workspace_id", ["workspace_id"])

    # 9. Migrate recurring_items
    with op.batch_alter_table("recurring_items", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("amount_minor", sa.BigInteger(), nullable=False, server_default="0"))

    for rcid, uid, amt in _fetchall(bind, sa.text("SELECT id, user_id, amount FROM recurring_items")):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "personal", user_name_map.get(uid, "User"))
        bind.execute(
            sa.text("UPDATE recurring_items SET workspace_id = :ws, amount_minor = :amt WHERE id = :id"),
            {"ws": ws_id, "amt": abs(_safe_paise(amt)), "id": rcid},
        )

    with op.batch_alter_table("recurring_items", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("amount")
        batch.create_foreign_key("fk_recurring_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_check_constraint("ck_recurring_amount_non_negative", "amount_minor >= 0")
        batch.create_index("ix_recurring_items_workspace_id", ["workspace_id"])

    # 10. Migrate family_members & approval_requests
    with op.batch_alter_table("family_members", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("allowance_amount_minor", sa.BigInteger(), nullable=False, server_default="300000"))
        batch.add_column(sa.Column("monthly_limit_minor", sa.BigInteger(), nullable=False, server_default="500000"))
        batch.add_column(sa.Column("approval_threshold_minor", sa.BigInteger(), nullable=False, server_default="300000"))

    for fmid, allow_amt, mon_lim, appr_thr in _fetchall(
        bind, sa.text("SELECT id, allowance_amount, monthly_limit, approval_threshold FROM family_members")
    ):
        bind.execute(
            sa.text(
                """
                UPDATE family_members
                SET allowance_amount_minor = :a,
                    monthly_limit_minor = :m,
                    approval_threshold_minor = :t
                WHERE id = :id
                """
            ),
            {
                "a": _safe_paise(allow_amt),
                "m": _safe_paise(mon_lim),
                "t": _safe_paise(appr_thr) if appr_thr is not None else DEFAULT_APPROVAL_THRESHOLD_MINOR,
                "id": fmid,
            },
        )

    with op.batch_alter_table("family_members", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_column("allowance_amount")
        batch.drop_column("monthly_limit")
        batch.drop_column("approval_threshold")

    with op.batch_alter_table("approval_requests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("link_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("parent_workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("minor_workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("requested_by_user_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("transaction_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("amount_minor", sa.BigInteger(), nullable=False, server_default="100"))
        batch.add_column(sa.Column("threshold_snapshot_minor", sa.BigInteger(), nullable=False, server_default="300000"))
        batch.add_column(sa.Column("trigger_reason", sa.String(length=50), nullable=False, server_default="threshold_exceeded"))
        batch.add_column(sa.Column("decided_by_user_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))

    for arid, teen_id, amt in _fetchall(bind, sa.text("SELECT id, teen_id, amount FROM approval_requests")):
        minor_ws = _ensure_user_workspace(bind, user_ws_map, teen_id, "minor", user_name_map.get(teen_id, "Minor"))
        parent_ws = _ensure_user_workspace(bind, user_ws_map, teen_id, "parent", user_name_map.get(teen_id, "Parent"))
        bind.execute(
            sa.text(
                """
                UPDATE approval_requests
                SET parent_workspace_id = :pws,
                    minor_workspace_id = :mws,
                    requested_by_user_id = :tid,
                    amount_minor = :amt
                WHERE id = :id
                """
            ),
            {"pws": parent_ws, "mws": minor_ws, "tid": teen_id, "amt": max(1, _safe_paise(amt)), "id": arid},
        )

    with op.batch_alter_table("approval_requests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("family_id", existing_type=sa.String(length=36), nullable=True)
        batch.alter_column("teen_id", existing_type=sa.String(length=36), nullable=True)
        batch.alter_column("parent_workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.alter_column("minor_workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.alter_column("requested_by_user_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("amount")
        batch.create_foreign_key("fk_appr_link", "parent_minor_links", ["link_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_appr_parent_ws", "workspaces", ["parent_workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_appr_minor_ws", "workspaces", ["minor_workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_appr_req_user", "users", ["requested_by_user_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_appr_tx", "transactions", ["transaction_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_appr_decider", "users", ["decided_by_user_id"], ["id"], ondelete="SET NULL")
        batch.create_check_constraint("ck_approval_amount_positive", "amount_minor > 0")
        batch.create_check_constraint("ck_approval_status_valid", "status IN ('pending', 'approved', 'rejected', 'expired')")
        batch.create_index("ix_approval_parent_status", ["parent_workspace_id", "status"])

    # 11. Migrate business_parties & business_invoices
    with op.batch_alter_table("business_parties", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("net_balance_minor", sa.BigInteger(), nullable=False, server_default="0"))

    for pid, uid, bal in _fetchall(bind, sa.text("SELECT id, user_id, balance FROM business_parties")):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "business", user_name_map.get(uid, "Business"))
        bind.execute(
            sa.text("UPDATE business_parties SET workspace_id = :ws, net_balance_minor = :bal WHERE id = :id"),
            {"ws": ws_id, "bal": _safe_paise(bal), "id": pid},
        )

    with op.batch_alter_table("business_parties", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("balance")
        batch.create_foreign_key("fk_biz_party_ws", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_business_parties_workspace_id", ["workspace_id"])

    with op.batch_alter_table("business_invoices", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("subtotal_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("gst_rate_bps", sa.Integer(), nullable=False, server_default="1800"))
        batch.add_column(sa.Column("tax_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("total_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("paid_transaction_id", sa.String(length=36), nullable=True))

    for iid, uid, amt, rate, tax, tot in _fetchall(
        bind, sa.text("SELECT id, user_id, amount, tax_rate_pct, tax_amount, total_amount FROM business_invoices")
    ):
        ws_id = _ensure_user_workspace(bind, user_ws_map, uid, "business", user_name_map.get(uid, "Business"))
        bind.execute(
            sa.text(
                """
                UPDATE business_invoices
                SET workspace_id = :ws,
                    subtotal_minor = :sub,
                    gst_rate_bps = :bps,
                    tax_amount_minor = :tax,
                    total_amount_minor = :tot
                WHERE id = :id
                """
            ),
            {
                "ws": ws_id,
                "sub": _safe_paise(amt),
                "bps": _safe_paise(rate),
                "tax": _safe_paise(tax),
                "tot": _safe_paise(tot),
                "id": iid,
            },
        )

    with op.batch_alter_table("business_invoices", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.alter_column("workspace_id", existing_type=sa.String(length=36), nullable=False)
        batch.drop_column("amount")
        batch.drop_column("tax_rate_pct")
        batch.drop_column("tax_amount")
        batch.drop_column("total_amount")
        batch.create_foreign_key("fk_biz_inv_ws", "workspaces", ["workspace_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_biz_inv_paid_tx", "transactions", ["paid_transaction_id"], ["id"], ondelete="SET NULL")
        batch.create_unique_constraint("uq_invoice_ws_number", ["workspace_id", "invoice_number"])
        batch.create_check_constraint("ck_inv_subtotal_non_negative", "subtotal_minor >= 0")
        batch.create_check_constraint("ck_inv_total_non_negative", "total_amount_minor >= 0")
        batch.create_index("ix_business_invoices_workspace_id", ["workspace_id"])

    # 12. Audit log workspace_id
    with op.batch_alter_table("audit_log", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("workspace_id", sa.String(length=36), nullable=True))
        batch.create_foreign_key("fk_audit_workspace", "workspaces", ["workspace_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_audit_log_workspace_id", ["workspace_id"])

    # 13. Create remaining new domain & reliability tables
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transaction_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("entry_type", sa.String(length=20), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("balance_after_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("entry_type IN ('hold', 'release', 'debit', 'credit', 'reversal')", name="ck_ledger_entry_type"),
    )
    op.create_index("ix_ledger_ws_account_created", "ledger_entries", ["workspace_id", "account_id", "created_at"])

    op.create_table(
        "goal_contributions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal_id", sa.String(length=36), sa.ForeignKey("goals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("transaction_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_goal_contrib_positive"),
    )

    op.create_table(
        "inventory_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False, server_default="pcs"),
        sa.Column("unit_cost_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("selling_price_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reorder_level", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "sku", name="uq_inventory_ws_sku"),
        sa.CheckConstraint("unit_cost_minor >= 0", name="ck_inv_cost_non_negative"),
        sa.CheckConstraint("selling_price_minor >= 0", name="ck_inv_price_non_negative"),
    )

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.String(length=36), sa.ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movement_type", sa.String(length=30), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("unit_cost_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("reference_type", sa.String(length=30), nullable=False, server_default="manual"),
        sa.Column("reference_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("movement_type IN ('stock_in', 'sale_out', 'adjustment')", name="ck_inv_movement_type"),
    )

    op.create_table(
        "business_sales",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("party_id", sa.String(length=36), sa.ForeignKey("business_parties.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("transaction_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("gross_amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("tax_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("net_amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("cogs_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("payment_mode", sa.String(length=30), nullable=False, server_default="upi"),
        sa.Column("sold_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("gross_amount_minor >= 0", name="ck_sale_gross_non_negative"),
        sa.CheckConstraint("net_amount_minor >= 0", name="ck_sale_net_non_negative"),
    )

    op.create_table(
        "business_invoice_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("business_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inventory_item_id", sa.String(length=36), sa.ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False),
        sa.Column("line_total_minor", sa.BigInteger(), nullable=False),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operation", sa.String(length=80), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "operation", "key", name="uq_idemp_ws_op_key"),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="info"),
        sa.Column("action_url", sa.String(length=255), nullable=True),
        sa.Column("related_entity_type", sa.String(length=50), nullable=True),
        sa.Column("related_entity_id", sa.String(length=36), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notif_ws_user_read", "notifications", ["workspace_id", "recipient_user_id", "is_read"])

    op.create_table(
        "revoked_tokens",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("jti", sa.String(length=64), nullable=False, unique=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_revoked_tokens_jti", "revoked_tokens", ["jti"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_table("revoked_tokens")
    op.drop_table("notifications")
    op.drop_table("idempotency_keys")
    op.drop_table("business_invoice_items")
    op.drop_table("business_sales")
    op.drop_table("inventory_movements")
    op.drop_table("inventory_items")
    op.drop_table("goal_contributions")
    op.drop_table("ledger_entries")

    with op.batch_alter_table("audit_log", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_index("ix_audit_log_workspace_id")
        batch.drop_constraint("fk_audit_workspace", type_="foreignkey")
        batch.drop_column("workspace_id")

    # Restore business_invoices
    with op.batch_alter_table("business_invoices", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("amount", sa.Float(), nullable=False, server_default="0.0"))
        batch.add_column(sa.Column("tax_rate_pct", sa.Float(), nullable=False, server_default="18.0"))
        batch.add_column(sa.Column("tax_amount", sa.Float(), nullable=False, server_default="0.0"))
        batch.add_column(sa.Column("total_amount", sa.Float(), nullable=False, server_default="0.0"))

    for iid, sub, bps, tax, tot in _fetchall(
        bind, sa.text("SELECT id, subtotal_minor, gst_rate_bps, tax_amount_minor, total_amount_minor FROM business_invoices")
    ):
        bind.execute(
            sa.text(
                "UPDATE business_invoices SET amount=:a, tax_rate_pct=:r, tax_amount=:tx, total_amount=:tot WHERE id=:id"
            ),
            {"a": _paise_to_float(sub), "r": _paise_to_float(bps), "tx": _paise_to_float(tax), "tot": _paise_to_float(tot), "id": iid},
        )

    with op.batch_alter_table("business_invoices", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("ck_inv_subtotal_non_negative", type_="check")
        batch.drop_constraint("ck_inv_total_non_negative", type_="check")
        batch.drop_index("ix_business_invoices_workspace_id")
        batch.drop_constraint("uq_invoice_ws_number", type_="unique")
        batch.drop_constraint("fk_biz_inv_ws", type_="foreignkey")
        batch.drop_constraint("fk_biz_inv_paid_tx", type_="foreignkey")
        batch.drop_column("paid_transaction_id")
        batch.drop_column("total_amount_minor")
        batch.drop_column("tax_amount_minor")
        batch.drop_column("gst_rate_bps")
        batch.drop_column("subtotal_minor")
        batch.drop_column("workspace_id")

    # Restore business_parties
    with op.batch_alter_table("business_parties", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("balance", sa.Float(), nullable=False, server_default="0.0"))
    for pid, bal in _fetchall(bind, sa.text("SELECT id, net_balance_minor FROM business_parties")):
        bind.execute(sa.text("UPDATE business_parties SET balance=:b WHERE id=:id"), {"b": _paise_to_float(bal), "id": pid})
    with op.batch_alter_table("business_parties", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_index("ix_business_parties_workspace_id")
        batch.drop_constraint("fk_biz_party_ws", type_="foreignkey")
        batch.drop_column("net_balance_minor")
        batch.drop_column("workspace_id")

    # Restore approval_requests & family_members
    with op.batch_alter_table("approval_requests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("amount", sa.Float(), nullable=False, server_default="0.0"))
    for arid, amt in _fetchall(bind, sa.text("SELECT id, amount_minor FROM approval_requests")):
        bind.execute(sa.text("UPDATE approval_requests SET amount=:a WHERE id=:id"), {"a": _paise_to_float(amt), "id": arid})
    with op.batch_alter_table("approval_requests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("ck_approval_amount_positive", type_="check")
        batch.drop_constraint("ck_approval_status_valid", type_="check")
        batch.drop_index("ix_approval_parent_status")
        for fk in ("fk_appr_link", "fk_appr_parent_ws", "fk_appr_minor_ws", "fk_appr_req_user", "fk_appr_tx", "fk_appr_decider"):
            batch.drop_constraint(fk, type_="foreignkey")
        for col in ("decided_at", "decided_by_user_id", "trigger_reason", "threshold_snapshot_minor", "amount_minor", "transaction_id", "requested_by_user_id", "minor_workspace_id", "parent_workspace_id", "link_id"):
            batch.drop_column(col)

    with op.batch_alter_table("family_members", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("allowance_amount", sa.Float(), nullable=False, server_default="3000.0"))
        batch.add_column(sa.Column("monthly_limit", sa.Float(), nullable=False, server_default="5000.0"))
        batch.add_column(sa.Column("approval_threshold", sa.Float(), nullable=False, server_default="3000.0"))
    for fmid, a, m, t in _fetchall(
        bind, sa.text("SELECT id, allowance_amount_minor, monthly_limit_minor, approval_threshold_minor FROM family_members")
    ):
        bind.execute(
            sa.text("UPDATE family_members SET allowance_amount=:a, monthly_limit=:m, approval_threshold=:t WHERE id=:id"),
            {"a": _paise_to_float(a), "m": _paise_to_float(m), "t": _paise_to_float(t), "id": fmid},
        )
    with op.batch_alter_table("family_members", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_column("approval_threshold_minor")
        batch.drop_column("monthly_limit_minor")
        batch.drop_column("allowance_amount_minor")

    # Restore recurring_items, goals, budgets, merchant_rules
    with op.batch_alter_table("recurring_items", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("amount", sa.Float(), nullable=False, server_default="0.0"))
    for rcid, amt in _fetchall(bind, sa.text("SELECT id, amount_minor FROM recurring_items")):
        bind.execute(sa.text("UPDATE recurring_items SET amount=:a WHERE id=:id"), {"a": _paise_to_float(amt), "id": rcid})
    with op.batch_alter_table("recurring_items", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("ck_recurring_amount_non_negative", type_="check")
        batch.drop_index("ix_recurring_items_workspace_id")
        batch.drop_constraint("fk_recurring_workspace", type_="foreignkey")
        batch.drop_column("amount_minor")
        batch.drop_column("workspace_id")

    with op.batch_alter_table("goals", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("target_amount", sa.Float(), nullable=False, server_default="1.0"))
        batch.add_column(sa.Column("current_amount", sa.Float(), nullable=False, server_default="0.0"))
    for gid, tgt, cur in _fetchall(bind, sa.text("SELECT id, target_amount_minor, current_amount_minor FROM goals")):
        bind.execute(
            sa.text("UPDATE goals SET target_amount=:t, current_amount=:c WHERE id=:id"),
            {"t": _paise_to_float(tgt), "c": _paise_to_float(cur), "id": gid},
        )
    with op.batch_alter_table("goals", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("ck_goal_target_positive", type_="check")
        batch.drop_constraint("ck_goal_current_non_negative", type_="check")
        batch.drop_index("ix_goals_workspace_id")
        batch.drop_constraint("fk_goals_workspace", type_="foreignkey")
        batch.drop_column("current_amount_minor")
        batch.drop_column("target_amount_minor")
        batch.drop_column("workspace_id")

    with op.batch_alter_table("budgets", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("monthly_limit", sa.Float(), nullable=False, server_default="0.0"))
    for bid, lim in _fetchall(bind, sa.text("SELECT id, monthly_limit_minor FROM budgets")):
        bind.execute(sa.text("UPDATE budgets SET monthly_limit=:l WHERE id=:id"), {"l": _paise_to_float(lim), "id": bid})
    with op.batch_alter_table("budgets", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("ck_budget_limit_non_negative", type_="check")
        batch.drop_index("ix_budgets_workspace_id")
        batch.drop_constraint("uq_budget_ws_cat", type_="unique")
        batch.drop_constraint("fk_budgets_workspace", type_="foreignkey")
        batch.drop_column("monthly_limit_minor")
        batch.drop_column("workspace_id")

    with op.batch_alter_table("merchant_rules", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_index("ix_merchant_rules_workspace_id")
        batch.drop_constraint("fk_rules_workspace", type_="foreignkey")
        batch.drop_column("workspace_id")

    # Restore transactions
    with op.batch_alter_table("transactions", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("amount", sa.Float(), nullable=False, server_default="0.0"))
        batch.add_column(sa.Column("balance_after", sa.Float(), nullable=True))
    for tid, amt_minor, direction, bal_after in _fetchall(
        bind, sa.text("SELECT id, amount_minor, direction, balance_after_minor FROM transactions")
    ):
        signed = amt_minor if direction == "credit" else -amt_minor
        bind.execute(
            sa.text("UPDATE transactions SET amount=:a, balance_after=:ba WHERE id=:id"),
            {"a": _paise_to_float(signed), "ba": _paise_to_float(bal_after) if bal_after is not None else None, "id": tid},
        )
    with op.batch_alter_table("transactions", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("ck_tx_amount_minor_non_negative", type_="check")
        batch.drop_constraint("ck_tx_direction_valid", type_="check")
        for idx in ("ix_tx_ws_date", "ix_transactions_idempotency_key", "ix_transactions_needs_review", "ix_transactions_dedupe_hash", "ix_transactions_workspace_id"):
            batch.drop_index(idx)
        batch.drop_constraint("uq_tx_workspace_dedupe", type_="unique")
        batch.drop_constraint("fk_tx_workspace", type_="foreignkey")
        batch.drop_constraint("fk_tx_parent", type_="foreignkey")
        for col in ("idempotency_key", "flag_type", "explanation_text", "needs_review", "balance_after_minor", "currency", "direction", "amount_minor", "parent_transaction_id", "workspace_id"):
            batch.drop_column(col)
        batch.create_index("ix_transactions_dedupe_hash", ["dedupe_hash"], unique=True)

    # Restore raw_ingests, categories, accounts
    with op.batch_alter_table("raw_ingests", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_index("ix_raw_ingests_workspace_id")
        batch.drop_constraint("fk_raw_ingests_workspace", type_="foreignkey")
        batch.drop_column("workspace_id")

    with op.batch_alter_table("categories", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("monthly_budget", sa.Float(), nullable=False, server_default="0.0"))
    for cid, mb in _fetchall(bind, sa.text("SELECT id, monthly_budget_minor FROM categories")):
        bind.execute(sa.text("UPDATE categories SET monthly_budget=:mb WHERE id=:id"), {"mb": _paise_to_float(mb), "id": cid})
    with op.batch_alter_table("categories", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_constraint("uq_category_ws_slug", type_="unique")
        batch.drop_index("ix_categories_workspace_id")
        batch.drop_index("ix_categories_slug")
        batch.drop_constraint("fk_categories_workspace", type_="foreignkey")
        batch.drop_column("monthly_budget_minor")
        batch.drop_column("workspace_id")
        batch.create_unique_constraint("uq_categories_name", ["name"])
        batch.create_index("ix_categories_slug", ["slug"], unique=True)

    with op.batch_alter_table("accounts", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.add_column(sa.Column("balance", sa.Float(), nullable=False, server_default="0.0"))
    for aid, bal in _fetchall(bind, sa.text("SELECT id, posted_balance_minor FROM accounts")):
        bind.execute(sa.text("UPDATE accounts SET balance=:b WHERE id=:id"), {"b": _paise_to_float(bal), "id": aid})
    with op.batch_alter_table("accounts", recreate=("always" if bind.dialect.name == "sqlite" else "auto")) as batch:
        batch.drop_index("ix_accounts_workspace_id")
        batch.drop_constraint("fk_accounts_workspace", type_="foreignkey")
        for col in ("is_simulated", "posted_balance_minor", "available_balance_minor", "account_name", "workspace_id"):
            batch.drop_column(col)

    op.drop_table("parent_minor_links")
    op.drop_table("workspace_memberships")
    op.drop_table("workspaces")
