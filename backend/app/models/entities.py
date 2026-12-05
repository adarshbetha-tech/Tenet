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
    text,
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
    __table_args__ = (
        Index(
            "uq_users_verified_phone",
            "phone_number",
            unique=True,
            sqlite_where=text("phone_verified_at IS NOT NULL"),
            postgresql_where=text("phone_verified_at IS NOT NULL"),
        ),
    )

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
    phone_number = Column(String(20), nullable=True, index=True)
    phone_verified_at = Column(DateTime(timezone=True), nullable=True)
    onboarding_completed_at = Column(DateTime(timezone=True), nullable=True)
    onboarding_status = Column(String(30), default="completed", nullable=False)
    onboarding_step = Column(Integer, default=7, nullable=False)
    onboarding_metadata = Column(JSON, nullable=True)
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
    otp_challenges = relationship("OtpChallenge", back_populates="user", cascade="all, delete-orphan")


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
    profile_metadata = Column(JSON, nullable=True)
    onboarding_completed = Column(Boolean, default=True, nullable=False)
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
    weekly_limit_minor = Column(BigInteger, nullable=True)
    monthly_limit_minor = Column(BigInteger, default=500000, nullable=False)  # ₹5,000 default cap
    per_tx_limit_minor = Column(BigInteger, nullable=True)
    approval_threshold_minor = Column(BigInteger, default=300000, nullable=False)  # ₹3,000 initial demo threshold
    category_limits_minor = Column(JSON, default=dict, nullable=False)
    restricted_categories = Column(JSON, default=list, nullable=False)
    merchant_blocklist = Column(JSON, default=list, nullable=False)
    approval_expiry_hours = Column(Integer, default=24, nullable=False)
    notification_preferences = Column(JSON, default=dict, nullable=False)
    monitoring_permissions = Column(JSON, default=dict, nullable=False)
    next_allowance_due_at = Column(DateTime(timezone=True), nullable=True)
    last_allowance_paid_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    education_mode = Column(Boolean, default=True, nullable=False)
    created_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    parent_workspace = relationship("Workspace", back_populates="parent_links", foreign_keys=[parent_workspace_id])
    minor_workspace = relationship("Workspace", back_populates="minor_links", foreign_keys=[minor_workspace_id])
    approval_requests = relationship("ApprovalRequest", back_populates="link", cascade="all, delete-orphan")


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "ownership_type IN ('personal', 'family', 'joint')",
            name="ck_account_ownership_type",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_name = Column(String(150), default="Primary Account", nullable=False)
    account_number_mask = Column(String(50), nullable=False)
    bank_name = Column(String(100), nullable=False)
    account_type = Column(String(50), default="savings", nullable=False)
    ownership_type = Column(String(30), default="personal", nullable=False, index=True)
    available_balance_minor = Column(BigInteger, default=0, nullable=False)
    posted_balance_minor = Column(BigInteger, default=0, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    is_simulated = Column(Boolean, default=True, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False, index=True)
    integration_provider = Column(String(50), nullable=True)
    external_account_ref = Column(String(120), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    nickname = Column(String(100), nullable=True)
    account_holder_name = Column(String(150), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    connection_source = Column(String(30), default="manual", nullable=False)
    connection_status = Column(String(30), default="connected", nullable=False)
    provider_account_ref = Column(String(120), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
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
    transactions = relationship("Transaction", back_populates="category", foreign_keys="[Transaction.category_id]")
    budgets = relationship("Budget", back_populates="category")


class RawIngest(Base):
    __tablename__ = "raw_ingests"
    __table_args__ = (
        Index(
            "uq_raw_ingest_ws_active_sha256",
            "workspace_id",
            "file_sha256",
            unique=True,
            sqlite_where=text("file_sha256 IS NOT NULL AND status IN ('processed', 'confirmed')"),
            postgresql_where=text("file_sha256 IS NOT NULL AND status IN ('processed', 'confirmed')"),
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    bank_consent_id = Column(String(36), ForeignKey("bank_consents.id", ondelete="SET NULL"), nullable=True)
    sync_source = Column(String(30), default="upload", nullable=False)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_sha256 = Column(String(64), nullable=True, index=True)
    bank_detected = Column(String(100), nullable=False)
    raw_content = Column(Text, nullable=True)
    apply_to_balance = Column(Boolean, default=False, nullable=False)
    total_rows = Column(Integer, default=0, nullable=False)
    row_count = Column(Integer, default=0, nullable=False)
    duplicate_count = Column(Integer, default=0, nullable=False)
    ambiguous_count = Column(Integer, default=0, nullable=False)
    preview_rows = Column(JSON, nullable=True)
    status = Column(String(50), default="processed", nullable=False)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    reversed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="raw_ingests")
    transactions = relationship("Transaction", back_populates="raw_ingest")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount_minor >= 0", name="ck_tx_amount_minor_non_negative"),
        CheckConstraint("direction IN ('debit', 'credit')", name="ck_tx_direction_valid"),
        Index(
            "uq_tx_ws_active_dedupe",
            "workspace_id",
            "dedupe_hash",
            unique=True,
            sqlite_where=text("is_deleted = 0 AND status != 'reversed'"),
            postgresql_where=text("is_deleted = false AND status != 'reversed'"),
        ),
        Index("ix_tx_ws_date", "workspace_id", "date"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    suggested_category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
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
    category_review_status = Column(String(30), default="auto", nullable=False, index=True)
    category_alternatives = Column(JSON, nullable=True)
    explanation_text = Column(Text, nullable=True)
    status = Column(String(50), default="succeeded", nullable=False, index=True)
    is_flagged = Column(Boolean, default=False, nullable=False, index=True)
    flag_type = Column(String(50), nullable=True)
    flag_reason = Column(String(255), nullable=True)
    anomaly_score = Column(Float, nullable=True)
    anomaly_severity = Column(String(20), nullable=True)
    anomaly_explanation = Column(Text, nullable=True)
    anomaly_evidence = Column(JSON, nullable=True)
    anomaly_detected_at = Column(DateTime(timezone=True), nullable=True)
    anomaly_review_status = Column(String(30), nullable=True, index=True)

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
    category = relationship("Category", back_populates="transactions", foreign_keys="[Transaction.category_id]")
    suggested_category = relationship("Category", foreign_keys="[Transaction.suggested_category_id]")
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
        CheckConstraint("warning_threshold_pct BETWEEN 1 AND 100", name="ck_budget_warn_pct"),
        CheckConstraint("critical_threshold_pct BETWEEN 1 AND 200", name="ck_budget_crit_pct"),
        Index(
            "uq_budget_ws_cat_active",
            "workspace_id",
            "category_id",
            unique=True,
            sqlite_where=text("category_id IS NOT NULL AND is_active = 1"),
            postgresql_where=text("category_id IS NOT NULL AND is_active = true"),
        ),
        Index(
            "uq_budget_ws_monthly_active",
            "workspace_id",
            unique=True,
            sqlite_where=text("category_id IS NULL AND is_active = 1"),
            postgresql_where=text("category_id IS NULL AND is_active = true"),
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(120), nullable=True)
    monthly_limit_minor = Column(BigInteger, nullable=False)
    warning_threshold_pct = Column(Integer, default=80, nullable=False)
    critical_threshold_pct = Column(Integer, default=100, nullable=False)
    alert_threshold_80 = Column(Boolean, default=True, nullable=False)
    alert_threshold_100 = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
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
        CheckConstraint("priority IN ('high', 'medium', 'low')", name="ck_goal_priority_valid"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    target_amount_minor = Column(BigInteger, nullable=False)
    current_amount_minor = Column(BigInteger, default=0, nullable=False)
    target_date = Column(DateTime(timezone=True), nullable=False)
    priority = Column(String(20), default="medium", nullable=False)
    color = Column(String(20), default="#10B981")
    icon = Column(String(50), default="target")
    is_achieved = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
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
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_approval_status_valid",
        ),
        Index("ix_approval_parent_status", "parent_workspace_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    link_id = Column(String(36), ForeignKey("parent_minor_links.id", ondelete="CASCADE"), nullable=True, index=True)
    parent_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    minor_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    family_id = Column(String(36), ForeignKey("families.id", ondelete="SET NULL"), nullable=True)
    teen_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    payee_merchant = Column(String(255), nullable=False)
    vpa = Column(String(150), nullable=True)
    amount_minor = Column(BigInteger, nullable=False)
    threshold_snapshot_minor = Column(BigInteger, default=300000, nullable=False)
    category_name = Column(String(100), default="Shopping", nullable=False)
    trigger_reason = Column(String(50), default="threshold_exceeded", nullable=False)
    purpose_note = Column(String(255), nullable=False)
    status = Column(String(20), default="pending", nullable=False)
    idempotency_key = Column(String(128), nullable=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    decided_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    parent_note = Column(String(255), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    link = relationship("ParentMinorLink", back_populates="approval_requests")
    family = relationship("Family", back_populates="approval_requests")


class AllowanceAllocation(Base):
    __tablename__ = "allowance_allocations"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_allowance_alloc_positive"),
        CheckConstraint("allocation_type IN ('manual', 'recurring')", name="ck_allowance_alloc_type"),
        Index(
            "uq_allowance_link_period",
            "link_id",
            "period_key",
            unique=True,
            sqlite_where=text("period_key IS NOT NULL"),
            postgresql_where=text("period_key IS NOT NULL"),
        ),
        Index(
            "uq_allowance_ws_idemp",
            "parent_workspace_id",
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key IS NOT NULL"),
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    link_id = Column(String(36), ForeignKey("parent_minor_links.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    minor_workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    minor_account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    debit_tx_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    credit_tx_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    amount_minor = Column(BigInteger, nullable=False)
    frequency = Column(String(20), default="monthly", nullable=False)
    allocation_type = Column(String(20), default="manual", nullable=False)
    period_key = Column(String(40), nullable=True)
    idempotency_key = Column(String(128), nullable=True)
    notes = Column(String(255), nullable=True)
    created_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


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
    is_active = Column(Boolean, default=True, nullable=False)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="business_parties")
    invoices = relationship("BusinessInvoice", back_populates="party")
    sales = relationship("BusinessSale", back_populates="party")


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("workspace_id", "sku", name="uq_inventory_ws_sku"),
        CheckConstraint("unit_cost_minor >= 0", name="ck_inv_cost_non_negative"),
        CheckConstraint("selling_price_minor >= 0", name="ck_inv_price_non_negative"),
        CheckConstraint("quantity_on_hand >= 0", name="ck_inv_qty_non_negative"),
        CheckConstraint("reorder_level >= 0", name="ck_inv_reorder_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    sku = Column(String(64), nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(String(255), nullable=True)
    unit = Column(String(20), default="pcs", nullable=False)
    unit_cost_minor = Column(BigInteger, default=0, nullable=False)
    selling_price_minor = Column(BigInteger, default=0, nullable=False)
    gst_rate_bps = Column(Integer, default=1800, nullable=False)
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
            "movement_type IN ('stock_in', 'sale_out', 'adjustment', 'return_in')",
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
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    item = relationship("InventoryItem", back_populates="movements")


class BusinessSale(Base):
    __tablename__ = "business_sales"
    __table_args__ = (
        CheckConstraint("gross_amount_minor >= 0", name="ck_sale_gross_non_negative"),
        CheckConstraint("discount_amount_minor >= 0", name="ck_sale_discount_non_negative"),
        CheckConstraint("net_amount_minor >= 0", name="ck_sale_net_non_negative"),
        CheckConstraint("paid_amount_minor >= 0", name="ck_sale_paid_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    party_id = Column(String(36), ForeignKey("business_parties.id", ondelete="SET NULL"), nullable=True, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    invoice_id = Column(
        String(36),
        ForeignKey("business_invoices.id", ondelete="SET NULL", use_alter=True, name="fk_business_sales_invoice_id"),
        nullable=True,
        index=True,
    )
    sale_number = Column(String(50), nullable=True)
    gross_amount_minor = Column(BigInteger, nullable=False)
    discount_amount_minor = Column(BigInteger, default=0, nullable=False)
    tax_amount_minor = Column(BigInteger, default=0, nullable=False)
    net_amount_minor = Column(BigInteger, nullable=False)
    paid_amount_minor = Column(BigInteger, default=0, nullable=False)
    cogs_minor = Column(BigInteger, default=0, nullable=False)
    payment_mode = Column(String(30), default="upi", nullable=False)
    payment_status = Column(String(20), default="paid", nullable=False)  # paid, partial, unpaid, reversed
    status = Column(String(20), default="completed", nullable=False)  # completed, reversed
    idempotency_key = Column(String(128), nullable=True, index=True)
    notes = Column(String(255), nullable=True)
    sold_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    party = relationship("BusinessParty", back_populates="sales")
    items = relationship("BusinessSaleItem", back_populates="sale", cascade="all, delete-orphan")


class BusinessSaleItem(Base):
    __tablename__ = "business_sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_item_qty_positive"),
        CheckConstraint("unit_price_minor >= 0", name="ck_sale_item_price_non_negative"),
        CheckConstraint("line_total_minor >= 0", name="ck_sale_item_total_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    sale_id = Column(String(36), ForeignKey("business_sales.id", ondelete="CASCADE"), nullable=False, index=True)
    inventory_item_id = Column(String(36), ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True, index=True)
    item_name = Column(String(200), nullable=False)
    sku = Column(String(64), nullable=True)
    quantity = Column(Integer, nullable=False)
    unit_price_minor = Column(BigInteger, nullable=False)
    unit_cost_minor = Column(BigInteger, default=0, nullable=False)
    discount_minor = Column(BigInteger, default=0, nullable=False)
    tax_minor = Column(BigInteger, default=0, nullable=False)
    line_total_minor = Column(BigInteger, nullable=False)

    sale = relationship("BusinessSale", back_populates="items")


class BusinessInvoice(Base):
    __tablename__ = "business_invoices"
    __table_args__ = (
        UniqueConstraint("workspace_id", "invoice_number", name="uq_invoice_ws_number"),
        CheckConstraint("subtotal_minor >= 0", name="ck_inv_subtotal_non_negative"),
        CheckConstraint("discount_amount_minor >= 0", name="ck_inv_discount_non_negative"),
        CheckConstraint("total_amount_minor >= 0", name="ck_inv_total_non_negative"),
        CheckConstraint("paid_amount_minor >= 0", name="ck_inv_paid_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    party_id = Column(String(36), ForeignKey("business_parties.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_number = Column(String(50), nullable=False)
    invoice_type = Column(String(20), nullable=False)  # receivable, payable
    subtotal_minor = Column(BigInteger, nullable=False)
    discount_amount_minor = Column(BigInteger, default=0, nullable=False)
    gst_rate_bps = Column(Integer, default=1800, nullable=False)  # 1800 bps = 18.00%
    tax_amount_minor = Column(BigInteger, default=0, nullable=False)
    cgst_minor = Column(BigInteger, default=0, nullable=False)
    sgst_minor = Column(BigInteger, default=0, nullable=False)
    igst_minor = Column(BigInteger, default=0, nullable=False)
    supply_type = Column(String(20), default="intra_state", nullable=False)  # intra_state, inter_state
    total_amount_minor = Column(BigInteger, nullable=False)
    paid_amount_minor = Column(BigInteger, default=0, nullable=False)
    paid_transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    sale_id = Column(String(36), ForeignKey("business_sales.id", ondelete="SET NULL"), nullable=True, index=True)
    due_date = Column(DateTime(timezone=True), nullable=False)
    issued_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(20), default="pending", nullable=False)
    idempotency_key = Column(String(128), nullable=True, index=True)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="business_invoices")
    party = relationship("BusinessParty", back_populates="invoices")
    items = relationship("BusinessInvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    payments = relationship("BusinessInvoicePayment", back_populates="invoice", cascade="all, delete-orphan")


class BusinessInvoiceItem(Base):
    __tablename__ = "business_invoice_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    invoice_id = Column(String(36), ForeignKey("business_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    inventory_item_id = Column(String(36), ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True)
    description = Column(String(255), nullable=False)
    quantity = Column(Integer, default=1, nullable=False)
    unit_price_minor = Column(BigInteger, nullable=False)
    discount_minor = Column(BigInteger, default=0, nullable=False)
    gst_rate_bps = Column(Integer, default=1800, nullable=False)
    tax_amount_minor = Column(BigInteger, default=0, nullable=False)
    line_total_minor = Column(BigInteger, nullable=False)

    invoice = relationship("BusinessInvoice", back_populates="items")


class BusinessInvoicePayment(Base):
    __tablename__ = "business_invoice_payments"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_inv_payment_positive"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(String(36), ForeignKey("business_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    party_id = Column(String(36), ForeignKey("business_parties.id", ondelete="SET NULL"), nullable=True, index=True)
    amount_minor = Column(BigInteger, nullable=False)
    payment_mode = Column(String(30), default="upi", nullable=False)
    reference = Column(String(120), nullable=True)
    idempotency_key = Column(String(128), nullable=True, index=True)
    notes = Column(String(255), nullable=True)
    paid_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    invoice = relationship("BusinessInvoice", back_populates="payments")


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
    __table_args__ = (
        Index("ix_notif_ws_user_read", "workspace_id", "recipient_user_id", "is_read"),
        Index(
            "uq_notif_ws_user_dedupe",
            "workspace_id",
            "recipient_user_id",
            "dedupe_key",
            unique=True,
            sqlite_where=text("dedupe_key IS NOT NULL"),
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(50), nullable=False)
    dedupe_key = Column(String(120), nullable=True, index=True)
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


class OtpChallenge(Base):
    """Persistent mobile OTP challenge metadata (never stores plaintext OTP codes)."""

    __tablename__ = "otp_challenges"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('register', 'login', 'phone_verify', 'unified')",
            name="ck_otp_purpose_valid",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_otp_attempt_non_negative"),
        CheckConstraint("max_attempts > 0", name="ck_otp_max_attempts_pos"),
        CheckConstraint(
            "status IN ('pending', 'verified', 'consumed', 'expired', 'locked', 'superseded', 'failed')",
            name="ck_otp_status_valid",
        ),
        Index("ix_otp_phone_purpose_created", "phone_number", "purpose", "created_at"),
        Index("ix_otp_ip_created", "request_ip", "created_at"),
        Index("ix_otp_expires_at", "expires_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    phone_number = Column(String(20), nullable=False, index=True)
    purpose = Column(String(30), nullable=False)  # register, login, phone_verify
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    registration_email = Column(String(255), nullable=True)
    request_ip = Column(String(64), nullable=True)
    provider = Column(String(20), nullable=False, default="twilio")
    provider_verification_sid = Column(String(128), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempt_count = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    resend_available_at = Column(DateTime(timezone=True), nullable=False)
    resend_count = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="pending")
    verified_at = Column(DateTime(timezone=True), nullable=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    verification_token_jti = Column(String(64), nullable=True, unique=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="otp_challenges")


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


# ==============================================================================
# T6: MULTI-AGENT AI ASSISTANT & MINOR FINANCIAL LEARNING
# ==============================================================================


class AiConversation(Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (
        Index("ix_ai_conv_ws_user_updated", "workspace_id", "user_id", "updated_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), default="FinSight Assistant", nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    messages = relationship("AiMessage", back_populates="conversation", cascade="all, delete-orphan")


class AiMessage(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="ck_ai_message_role"),
        Index("ix_ai_msg_conv_created", "conversation_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column(String(36), ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    structured_response = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    conversation = relationship("AiConversation", back_populates="messages")


class AiToolRun(Base):
    __tablename__ = "ai_tool_runs"
    __table_args__ = (
        Index("ix_ai_tool_ws_created", "workspace_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column(String(36), ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    message_id = Column(String(36), ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False)
    tool_name = Column(String(80), nullable=False)
    sanitized_arguments = Column(JSON, nullable=True)
    status = Column(String(24), default="success", nullable=False)
    execution_ms = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class MinorLearningProgress(Base):
    __tablename__ = "minor_learning_progress"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", "module_slug", name="uq_minor_learn_ws_user_mod"),
        CheckConstraint("score_pct >= 0 AND score_pct <= 100", name="ck_minor_learn_score_range"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    module_slug = Column(String(64), nullable=False)
    completed = Column(Boolean, default=False, nullable=False)
    score_pct = Column(Integer, default=0, nullable=False)
    correct_answers = Column(Integer, default=0, nullable=False)
    total_questions = Column(Integer, default=0, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    last_answers = Column(JSON, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class BankConsent(Base):
    """Persistent Account Aggregator consent and discovery session metadata."""

    __tablename__ = "bank_consents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'revoked', 'failed')",
            name="ck_bank_consent_status_valid",
        ),
        Index("ix_bank_consents_ws_status", "workspace_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    provider_name = Column(String(120), nullable=False, default="FinSight AA Sandbox")
    is_simulated = Column(Boolean, default=True, nullable=False)
    bank_name = Column(String(100), nullable=False)
    account_type = Column(String(50), nullable=False, default="savings")
    account_holder_name = Column(String(150), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    nickname = Column(String(100), nullable=True)
    consent_handle = Column(String(120), nullable=False, unique=True, index=True)
    redirect_url = Column(String(500), nullable=True)
    discovered_accounts = Column(JSON, nullable=True)
    selected_account_ref = Column(String(120), nullable=True)
    selected_account_mask = Column(String(50), nullable=True)
    status = Column(String(24), default="pending", nullable=False, index=True)
    error_reason = Column(String(255), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class SavedSimulation(Base):
    """Persisted read-only Financial Digital Twin scenario and computed snapshot."""

    __tablename__ = "saved_simulations"
    __table_args__ = (
        Index("ix_saved_simulations_ws_created", "workspace_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(180), nullable=False)
    scenario_type = Column(String(64), nullable=False, index=True)
    horizon_days = Column(Integer, default=30, nullable=False)
    parameters = Column(JSON, nullable=False)
    result_snapshot = Column(JSON, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Receipt(Base):
    """Uploaded receipt metadata, bounded extraction result, and transaction link."""

    __tablename__ = "receipts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'analyzed', 'matched', 'confirmed', 'failed', 'deleted')",
            name="ck_receipt_status_valid",
        ),
        Index("ix_receipts_ws_status", "workspace_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True)
    file_name = Column(String(255), nullable=False)
    mime_type = Column(String(80), nullable=False)
    file_size_bytes = Column(Integer, default=0, nullable=False)
    file_sha256 = Column(String(64), nullable=False, index=True)
    width_px = Column(Integer, nullable=True)
    height_px = Column(Integer, nullable=True)
    page_count = Column(Integer, nullable=True)
    merchant_name = Column(String(200), nullable=True)
    receipt_number = Column(String(100), nullable=True)
    receipt_date = Column(DateTime(timezone=True), nullable=True)
    subtotal_minor = Column(BigInteger, default=0, nullable=False)
    tax_minor = Column(BigInteger, default=0, nullable=False)
    discount_minor = Column(BigInteger, default=0, nullable=False)
    total_minor = Column(BigInteger, default=0, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    payment_reference = Column(String(120), nullable=True)
    extraction_provider = Column(String(64), nullable=True)
    extraction_confidence = Column(Float, nullable=True)
    ai_consent_granted = Column(Boolean, default=False, nullable=False)
    raw_extracted_summary = Column(JSON, nullable=True)
    status = Column(String(24), default="uploaded", nullable=False, index=True)
    error_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    items = relationship("ReceiptItem", back_populates="receipt", cascade="all, delete-orphan")


class ReceiptItem(Base):
    """Individual line item extracted from an uploaded receipt."""

    __tablename__ = "receipt_items"
    __table_args__ = (
        CheckConstraint("total_minor >= 0", name="ck_receipt_item_total_non_neg"),
        Index("ix_receipt_items_receipt_line", "receipt_id", "line_index"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    receipt_id = Column(String(36), ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    line_index = Column(Integer, default=0, nullable=False)
    item_name = Column(String(200), nullable=False)
    quantity = Column(Float, default=1.0, nullable=False)
    unit_price_minor = Column(BigInteger, default=0, nullable=False)
    total_minor = Column(BigInteger, default=0, nullable=False)
    suggested_category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    confirmed_category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    confidence = Column(Float, nullable=True)
    needs_review = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    receipt = relationship("Receipt", back_populates="items")


class TransactionCategoryAllocation(Base):
    """Split category allocations for a single transaction without mutating ledger totals."""

    __tablename__ = "transaction_category_allocations"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_tx_alloc_pos_amount"),
        Index("ix_tx_alloc_ws_tx", "workspace_id", "transaction_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_id = Column(String(36), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    receipt_id = Column(String(36), ForeignKey("receipts.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    amount_minor = Column(BigInteger, nullable=False)
    note = Column(String(255), nullable=True)
    created_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class FinancialHealthSnapshot(Base):
    """Deterministic explainable financial wellness snapshot per workspace."""

    __tablename__ = "financial_health_snapshots"
    __table_args__ = (
        CheckConstraint("status IN ('computed', 'insufficient_data')", name="ck_health_snap_status"),
        Index("ix_health_snap_ws_computed", "workspace_id", "computed_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    workspace_type = Column(String(24), nullable=False)
    score = Column(Integer, nullable=True)
    status = Column(String(24), default="computed", nullable=False)
    data_coverage_pct = Column(Float, default=0.0, nullable=False)
    calculation_version = Column(String(32), default="v2.0", nullable=False)
    period_days = Column(Integer, default=30, nullable=False)
    components = Column(JSON, nullable=False)
    positive_factors = Column(JSON, nullable=False)
    improvement_opportunities = Column(JSON, nullable=False)
    supporting_evidence = Column(JSON, nullable=False)
    computed_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ProactiveInsight(Base):
    """Deduplicated proactive financial insight with evidence and resolution lifecycle."""

    __tablename__ = "proactive_insights"
    __table_args__ = (
        CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name="ck_proactive_priority"),
        CheckConstraint("status IN ('active', 'dismissed', 'resolved', 'expired')", name="ck_proactive_status"),
        Index("ix_proactive_ws_status", "workspace_id", "status"),
        Index("ix_proactive_ws_dedupe", "workspace_id", "dedupe_key"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    insight_type = Column(String(64), nullable=False, index=True)
    priority = Column(String(16), default="medium", nullable=False)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    why_it_matters = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=False)
    supporting_evidence = Column(JSON, nullable=False)
    confidence = Column(Float, default=0.85, nullable=False)
    limitations = Column(String(255), nullable=True)
    period_label = Column(String(64), nullable=True)
    dedupe_key = Column(String(180), nullable=False)
    status = Column(String(24), default="active", nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class BackgroundJobState(Base):
    """Persistent lightweight scheduler state with single-instance lock & retry limits."""

    __tablename__ = "background_job_states"
    __table_args__ = (
        CheckConstraint("status IN ('idle', 'running', 'completed', 'failed')", name="ck_bg_job_status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    job_name = Column(String(100), nullable=False, unique=True, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)
    status = Column(String(24), default="idle", nullable=False)
    lock_owner = Column(String(120), nullable=True)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    last_error = Column(String(500), nullable=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True)
    last_duration_ms = Column(Integer, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class NotificationPreference(Base):
    """Per-user, per-workspace notification and proactive insight preferences."""

    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", "workspace_id", name="uq_notif_pref_user_ws"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    in_app_enabled = Column(Boolean, default=True, nullable=False)
    proactive_daily_enabled = Column(Boolean, default=True, nullable=False)
    proactive_weekly_enabled = Column(Boolean, default=True, nullable=False)
    bill_reminders_enabled = Column(Boolean, default=True, nullable=False)
    parent_alerts_enabled = Column(Boolean, default=True, nullable=False)
    business_alerts_enabled = Column(Boolean, default=True, nullable=False)
    timezone_name = Column(String(64), default="Asia/Kolkata", nullable=False)
    quiet_hours_start = Column(Integer, nullable=True)
    quiet_hours_end = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class FamilySharedExpense(Base):
    __tablename__ = "family_shared_expenses"
    __table_args__ = (
        CheckConstraint("total_amount_minor > 0", name="ck_fam_shared_exp_positive"),
        CheckConstraint("split_mode IN ('equal', 'custom', 'percentage')", name="ck_fam_shared_split_mode"),
        CheckConstraint("status IN ('active', 'settled')", name="ck_fam_shared_status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    family_id = Column(String(36), ForeignKey("families.id", ondelete="SET NULL"), nullable=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    paid_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    paid_by_name = Column(String(150), nullable=False)
    title = Column(String(200), nullable=False)
    category_name = Column(String(100), default="Household", nullable=False)
    total_amount_minor = Column(BigInteger, nullable=False)
    split_mode = Column(String(20), default="equal", nullable=False)
    expense_date = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    notes = Column(String(255), nullable=True)
    status = Column(String(20), default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    contributions = relationship("FamilyContribution", back_populates="shared_expense", cascade="all, delete-orphan")


class FamilyContribution(Base):
    __tablename__ = "family_contributions"
    __table_args__ = (
        CheckConstraint("target_share_minor >= 0", name="ck_fam_contrib_target_non_neg"),
        CheckConstraint("contributed_minor >= 0", name="ck_fam_contrib_paid_non_neg"),
        CheckConstraint("status IN ('pending', 'partial', 'settled')", name="ck_fam_contrib_status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    shared_expense_id = Column(String(36), ForeignKey("family_shared_expenses.id", ondelete="CASCADE"), nullable=True, index=True)
    member_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    member_name = Column(String(150), nullable=False)
    member_role = Column(String(40), default="member", nullable=False)
    target_share_minor = Column(BigInteger, default=0, nullable=False)
    contributed_minor = Column(BigInteger, default=0, nullable=False)
    status = Column(String(20), default="pending", nullable=False)
    contributed_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    shared_expense = relationship("FamilySharedExpense", back_populates="contributions")
