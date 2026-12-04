import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.db.session import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp stored consistently across SQLite and PostgreSQL."""
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    # Kept minimal for legacy schema continuity; workspace permissions live in workspace_memberships.
    role = Column(String(50), default="personal", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    totp_secret = Column(String(64), nullable=True)
    is_totp_enabled = Column(Boolean, default=False, nullable=False)
    phone_number = Column(String(20), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    owned_workspaces = relationship(
        "Workspace",
        back_populates="owner_user",
        cascade="all, delete-orphan",
        foreign_keys="Workspace.owner_user_id",
    )
    memberships = relationship("WorkspaceMembership", back_populates="user", cascade="all, delete-orphan")
    accounts = relationship("Account", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user", cascade="all, delete-orphan")
    raw_ingests = relationship("RawIngest", back_populates="user", cascade="all, delete-orphan")
    merchant_rules = relationship("MerchantRule", back_populates="user", cascade="all, delete-orphan")
    budgets = relationship("Budget", back_populates="user", cascade="all, delete-orphan")
    goals = relationship("Goal", back_populates="user", cascade="all, delete-orphan")
    recurring_items = relationship("RecurringItem", back_populates="user", cascade="all, delete-orphan")
    family_memberships = relationship("FamilyMember", back_populates="user", cascade="all, delete-orphan")
    business_parties = relationship("BusinessParty", back_populates="user", cascade="all, delete-orphan")
    business_invoices = relationship("BusinessInvoice", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="recipient_user", cascade="all, delete-orphan")
    revoked_tokens = relationship("RevokedToken", back_populates="user", cascade="all, delete-orphan")


class Workspace(Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        CheckConstraint(
            "workspace_type IN ('personal', 'minor', 'parent', 'business')",
            name="ck_workspace_type_valid",
        ),
        Index("ix_workspaces_owner_type", "owner_user_id", "workspace_type"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(150), nullable=False)
    workspace_type = Column(String(30), nullable=False, index=True)  # personal, minor, parent, business
    owner_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    currency = Column(String(10), default="INR", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    owner_user = relationship("User", back_populates="owned_workspaces", foreign_keys=[owner_user_id])
    memberships = relationship("WorkspaceMembership", back_populates="workspace", cascade="all, delete-orphan")
    accounts = relationship("Account", back_populates="workspace", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="workspace", cascade="all, delete-orphan")
    ledger_entries = relationship("LedgerEntry", back_populates="workspace", cascade="all, delete-orphan")
    budgets = relationship("Budget", back_populates="workspace", cascade="all, delete-orphan")
    goals = relationship("Goal", back_populates="workspace", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="workspace", cascade="all, delete-orphan")
    parent_links = relationship(
        "ParentMinorLink",
        back_populates="parent_workspace",
        cascade="all, delete-orphan",
        foreign_keys="ParentMinorLink.parent_workspace_id",
    )
    minor_links = relationship(
        "ParentMinorLink",
        back_populates="minor_workspace",
        cascade="all, delete-orphan",
        foreign_keys="ParentMinorLink.minor_workspace_id",
    )


class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_membership_ws_user"),
        CheckConstraint(
            "role IN ('owner', 'parent_guardian', 'minor_member', 'business_manager', 'viewer')",
            name="ck_membership_role_valid",
        ),
        CheckConstraint(
            "status IN ('active', 'invited', 'suspended')",
            name="ck_membership_status_valid",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(30), nullable=False, default="owner")
    status = Column(String(20), nullable=False, default="active")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="memberships")
    user = relationship("User", back_populates="memberships")


class ParentMinorLink(Base):
    __tablename__ = "parent_minor_links"
    __table_args__ = (
        UniqueConstraint("parent_workspace_id", "minor_workspace_id", name="uq_parent_minor_link"),
        CheckConstraint("parent_workspace_id != minor_workspace_id", name="ck_parent_minor_distinct"),
        CheckConstraint(
            "link_status IN ('pending', 'active', 'paused', 'revoked')",
            name="ck_parent_minor_link_status",
        ),
        CheckConstraint("allowance_amount_minor >= 0", name="ck_allowance_non_negative"),
        CheckConstraint("monthly_limit_minor >= 0", name="ck_monthly_limit_non_negative"),
        CheckConstraint("approval_threshold_minor >= 0", name="ck_threshold_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    parent_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    minor_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    link_status = Column(String(20), default="pending", nullable=False, index=True)
    allowance_amount_minor = Column(BigInteger, default=0, nullable=False)
    allowance_frequency = Column(String(20), default="monthly", nullable=False)
    daily_limit_minor = Column(BigInteger, nullable=True)
    monthly_limit_minor = Column(BigInteger, default=500000, nullable=False)  # ₹5,000 default cap
    approval_threshold_minor = Column(BigInteger, default=300000, nullable=False)  # ₹3,000 initial demo threshold
    merchant_blocklist = Column(JSON, default=list, nullable=False)
    education_mode = Column(Boolean, default=True, nullable=False)
    created_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    parent_workspace = relationship("Workspace", back_populates="parent_links", foreign_keys=[parent_workspace_id])
    minor_workspace = relationship("Workspace", back_populates="minor_links", foreign_keys=[minor_workspace_id])
    approval_requests = relationship("ApprovalRequest", back_populates="link", cascade="all, delete-orphan")


class Account(Base):
    __tablename__ = "accounts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_name = Column(String(150), default="Primary Account", nullable=False)
    account_number_mask = Column(String(50), nullable=False)
    bank_name = Column(String(100), nullable=False)
    account_type = Column(String(50), default="savings", nullable=False)
    available_balance_minor = Column(BigInteger, default=0, nullable=False)
    posted_balance_minor = Column(BigInteger, default=0, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    is_simulated = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="accounts")
    user = relationship("User", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")
    ledger_entries = relationship("LedgerEntry", back_populates="account", cascade="all, delete-orphan")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("monthly_budget_minor >= 0", name="ck_category_budget_non_negative"),
        UniqueConstraint("workspace_id", "slug", name="uq_category_ws_slug"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False, index=True)
    parent_id = Column(String(36), ForeignKey("categories.id"), nullable=True)
    icon = Column(String(50), default="tag")
    color = Column(String(20), default="#6366F1")
    is_income = Column(Boolean, default=False, nullable=False)
    monthly_budget_minor = Column(BigInteger, default=0, nullable=False)
    is_system = Column(Boolean, default=True, nullable=False)

    subcategories = relationship("Category", backref="parent", remote_side=[id])
    transactions = relationship("Transaction", back_populates="category")
    budgets = relationship("Budget", back_populates="category")


class RawIngest(Base):
    __tablename__ = "raw_ingests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    bank_detected = Column(String(100), nullable=False)
    raw_content = Column(Text, nullable=True)
    row_count = Column(Integer, default=0, nullable=False)
    status = Column(String(50), default="processed", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="raw_ingests")
    transactions = relationship("Transaction", back_populates="raw_ingest")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount_minor >= 0", name="ck_tx_amount_minor_non_negative"),
        CheckConstraint("direction IN ('debit', 'credit')", name="ck_tx_direction_valid"),
        UniqueConstraint("workspace_id", "dedupe_hash", name="uq_tx_workspace_dedupe"),
        Index("ix_tx_ws_date", "workspace_id", "date"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    raw_ingest_id = Column(String(36), ForeignKey("raw_ingests.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)

    amount_minor = Column(BigInteger, nullable=False)
    direction = Column(String(10), nullable=False)  # debit | credit
    txn_type = Column(String(20), nullable=False)  # debit | credit
    currency = Column(String(10), default="INR", nullable=False)
    balance_after_minor = Column(BigInteger, nullable=True)

    date = Column(DateTime(timezone=True), nullable=False, index=True)
    payee_merchant = Column(String(255), nullable=False, index=True)
    upi_ref = Column(String(100), nullable=True, index=True)
    vpa = Column(String(150), nullable=True, index=True)
    description = Column(Text, nullable=True)

    source = Column(String(50), default="keyword", nullable=False)
    confidence = Column(Float, default=1.0, nullable=False)
    needs_review = Column(Boolean, default=False, nullable=False, index=True)
    explanation_text = Column(Text, nullable=True)
    status = Column(String(50), default="succeeded", nullable=False, index=True)
    is_flagged = Column(Boolean, default=False, nullable=False, index=True)
    flag_type = Column(String(50), nullable=True)
    flag_reason = Column(String(255), nullable=True)

    dedupe_hash = Column(String(64), nullable=False, index=True)
    idempotency_key = Column(String(128), nullable=True, index=True)

    notes = Column(Text, nullable=True)
    tags = Column(String(255), nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="transactions")
    user = relationship("User", back_populates="transactions")
    account = relationship("Account", back_populates="transactions")
    category = relationship("Category", back_populates="transactions")
    raw_ingest = relationship("RawIngest", back_populates="transactions")
    ledger_entries = relationship("LedgerEntry", back_populates="transaction")

    @property
    def signed_amount_minor(self) -> int:
        return self.amount_minor if self.direction == "credit" else -self.amount_minor


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('hold', 'release', 'debit', 'credit', 'reversal')",
            name="ck_ledger_entry_type",
        ),
        Index("ix_ledger_ws_account_created", "workspace_id", "account_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True)
    entry_type = Column(String(20), nullable=False)
    amount_minor = Column(BigInteger, nullable=False)  # signed delta (+ credit, - debit)
    balance_after_minor = Column(BigInteger, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="ledger_entries")
    account = relationship("Account", back_populates="ledger_entries")
    transaction = relationship("Transaction", back_populates="ledger_entries")


class MerchantRule(Base):
    __tablename__ = "merchant_rules"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    match_pattern = Column(String(255), nullable=False)
    match_type = Column(String(50), default="contains", nullable=False)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    priority = Column(Integer, default=10, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="merchant_rules")


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("monthly_limit_minor >= 0", name="ck_budget_limit_non_negative"),
        UniqueConstraint("workspace_id", "category_id", name="uq_budget_ws_cat"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, index=True)
    monthly_limit_minor = Column(BigInteger, nullable=False)
    alert_threshold_80 = Column(Boolean, default=True, nullable=False)
    alert_threshold_100 = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="budgets")
    user = relationship("User", back_populates="budgets")
    category = relationship("Category", back_populates="budgets")


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("target_amount_minor > 0", name="ck_goal_target_positive"),
        CheckConstraint("current_amount_minor >= 0", name="ck_goal_current_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    target_amount_minor = Column(BigInteger, nullable=False)
    current_amount_minor = Column(BigInteger, default=0, nullable=False)
    target_date = Column(DateTime(timezone=True), nullable=False)
    color = Column(String(20), default="#10B981")
    icon = Column(String(50), default="target")
    is_achieved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="goals")
    user = relationship("User", back_populates="goals")
    contributions = relationship("GoalContribution", back_populates="goal", cascade="all, delete-orphan")


class GoalContribution(Base):
    __tablename__ = "goal_contributions"
    __table_args__ = (CheckConstraint("amount_minor > 0", name="ck_goal_contrib_positive"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    goal_id = Column(String(36), ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    amount_minor = Column(BigInteger, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    goal = relationship("Goal", back_populates="contributions")


class RecurringItem(Base):
    __tablename__ = "recurring_items"
    __table_args__ = (CheckConstraint("amount_minor >= 0", name="ck_recurring_amount_non_negative"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    payee_merchant = Column(String(255), nullable=False)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    amount_minor = Column(BigInteger, nullable=False)
    frequency = Column(String(50), default="monthly", nullable=False)
    next_due_date = Column(DateTime(timezone=True), nullable=False)
    last_seen_date = Column(DateTime(timezone=True), nullable=False)
    confidence = Column(Float, default=1.0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    recurring_type = Column(String(50), default="subscription", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="recurring_items")
    category = relationship("Category")


# ==============================================================================
# PARENT-MINOR & APPROVAL MODELS
# ==============================================================================

class Family(Base):
    """Legacy container preserved cleanly alongside Workspace + ParentMinorLink."""
    __tablename__ = "families"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(150), nullable=False)
    created_by_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    members = relationship("FamilyMember", back_populates="family", cascade="all, delete-orphan")
    approval_requests = relationship("ApprovalRequest", back_populates="family")


class FamilyMember(Base):
    __tablename__ = "family_members"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    family_id = Column(String(36), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), default="teen", nullable=False)
    allowance_amount_minor = Column(BigInteger, default=300000, nullable=False)
    allowance_frequency = Column(String(20), default="monthly", nullable=False)
    monthly_limit_minor = Column(BigInteger, default=500000, nullable=False)
    approval_threshold_minor = Column(BigInteger, default=300000, nullable=False)
    merchant_blocklist = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    family = relationship("Family", back_populates="members")
    user = relationship("User", back_populates="family_memberships")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_approval_amount_positive"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired')",
            name="ck_approval_status_valid",
        ),
        Index("ix_approval_parent_status", "parent_workspace_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    link_id = Column(String(36), ForeignKey("parent_minor_links.id", ondelete="CASCADE"), nullable=True, index=True)
    parent_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    minor_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    family_id = Column(String(36), ForeignKey("families.id", ondelete="SET NULL"), nullable=True)
    teen_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    payee_merchant = Column(String(255), nullable=False)
    amount_minor = Column(BigInteger, nullable=False)
    threshold_snapshot_minor = Column(BigInteger, default=300000, nullable=False)
    category_name = Column(String(100), default="Shopping", nullable=False)
    trigger_reason = Column(String(50), default="threshold_exceeded", nullable=False)
    purpose_note = Column(String(255), nullable=False)
    status = Column(String(20), default="pending", nullable=False)
    decided_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    parent_note = Column(String(255), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    link = relationship("ParentMinorLink", back_populates="approval_requests")
    family = relationship("Family", back_populates="approval_requests")


# ==============================================================================
# SMALL BUSINESS MODELS (Sales, Inventory, Invoices & Parties)
# ==============================================================================

class BusinessParty(Base):
    __tablename__ = "business_parties"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    party_type = Column(String(20), nullable=False)  # customer, supplier
    phone = Column(String(20), nullable=True)
    email = Column(String(100), nullable=True)
    gstin = Column(String(20), nullable=True)
    address = Column(String(255), nullable=True)
    net_balance_minor = Column(BigInteger, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="business_parties")
    invoices = relationship("BusinessInvoice", back_populates="party")


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("workspace_id", "sku", name="uq_inventory_ws_sku"),
        CheckConstraint("unit_cost_minor >= 0", name="ck_inv_cost_non_negative"),
        CheckConstraint("selling_price_minor >= 0", name="ck_inv_price_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    sku = Column(String(64), nullable=False)
    name = Column(String(200), nullable=False)
    unit = Column(String(20), default="pcs", nullable=False)
    unit_cost_minor = Column(BigInteger, default=0, nullable=False)
    selling_price_minor = Column(BigInteger, default=0, nullable=False)
    quantity_on_hand = Column(Integer, default=0, nullable=False)
    reorder_level = Column(Integer, default=5, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    movements = relationship("InventoryMovement", back_populates="item", cascade="all, delete-orphan")


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('stock_in', 'sale_out', 'adjustment')",
            name="ck_inv_movement_type",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(String(36), ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False, index=True)
    movement_type = Column(String(30), nullable=False)
    quantity_delta = Column(Integer, nullable=False)
    unit_cost_minor = Column(BigInteger, default=0, nullable=False)
    reference_type = Column(String(30), default="manual", nullable=False)
    reference_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    item = relationship("InventoryItem", back_populates="movements")


class BusinessSale(Base):
    __tablename__ = "business_sales"
    __table_args__ = (
        CheckConstraint("gross_amount_minor >= 0", name="ck_sale_gross_non_negative"),
        CheckConstraint("net_amount_minor >= 0", name="ck_sale_net_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    party_id = Column(String(36), ForeignKey("business_parties.id", ondelete="SET NULL"), nullable=True, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    gross_amount_minor = Column(BigInteger, nullable=False)
    tax_amount_minor = Column(BigInteger, default=0, nullable=False)
    net_amount_minor = Column(BigInteger, nullable=False)
    cogs_minor = Column(BigInteger, default=0, nullable=False)
    payment_mode = Column(String(30), default="upi", nullable=False)
    sold_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class BusinessInvoice(Base):
    __tablename__ = "business_invoices"
    __table_args__ = (
        UniqueConstraint("workspace_id", "invoice_number", name="uq_invoice_ws_number"),
        CheckConstraint("subtotal_minor >= 0", name="ck_inv_subtotal_non_negative"),
        CheckConstraint("total_amount_minor >= 0", name="ck_inv_total_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    party_id = Column(String(36), ForeignKey("business_parties.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_number = Column(String(50), nullable=False)
    invoice_type = Column(String(20), nullable=False)  # receivable, payable
    subtotal_minor = Column(BigInteger, nullable=False)
    gst_rate_bps = Column(Integer, default=1800, nullable=False)  # 1800 bps = 18.00%
    tax_amount_minor = Column(BigInteger, default=0, nullable=False)
    total_amount_minor = Column(BigInteger, nullable=False)
    paid_transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    due_date = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), default="pending", nullable=False)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="business_invoices")
    party = relationship("BusinessParty", back_populates="invoices")
    items = relationship("BusinessInvoiceItem", back_populates="invoice", cascade="all, delete-orphan")


class BusinessInvoiceItem(Base):
    __tablename__ = "business_invoice_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    invoice_id = Column(String(36), ForeignKey("business_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    inventory_item_id = Column(String(36), ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True)
    description = Column(String(255), nullable=False)
    quantity = Column(Integer, default=1, nullable=False)
    unit_price_minor = Column(BigInteger, nullable=False)
    line_total_minor = Column(BigInteger, nullable=False)

    invoice = relationship("BusinessInvoice", back_populates="items")


# ==============================================================================
# RELIABILITY, NOTIFICATIONS, SESSION REVOCATION & AUDIT LOGS
# ==============================================================================

class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("workspace_id", "operation", "key", name="uq_idemp_ws_op_key"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    operation = Column(String(80), nullable=False)
    key = Column(String(128), nullable=False)
    request_hash = Column(String(64), nullable=False)
    response_status = Column(Integer, nullable=False)
    response_body = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notif_ws_user_read", "workspace_id", "recipient_user_id", "is_read"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(50), nullable=False)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(20), default="info", nullable=False)
    action_url = Column(String(255), nullable=True)
    related_entity_type = Column(String(50), nullable=True)
    related_entity_id = Column(String(36), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    workspace = relationship("Workspace", back_populates="notifications")
    recipient_user = relationship("User", back_populates="notifications")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    jti = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="revoked_tokens")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=True)
    old_values = Column(JSON, nullable=True)
    new_values = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
