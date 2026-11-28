import uuid
from datetime import datetime
from sqlalchemy import (
    Column,
    String,
    Boolean,
    Float,
    DateTime,
    ForeignKey,
    Text,
    Integer,
    Index,
    JSON,
)
from sqlalchemy.orm import relationship
from app.db.session import Base

def generate_uuid():
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(50), default="personal", nullable=False) # personal, parent, teen, business
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    totp_secret = Column(String(64), nullable=True)
    is_totp_enabled = Column(Boolean, default=False, nullable=False)
    phone_number = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    accounts = relationship("Account", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user", cascade="all, delete-orphan")
    raw_ingests = relationship("RawIngest", back_populates="user")
    merchant_rules = relationship("MerchantRule", back_populates="user")
    budgets = relationship("Budget", back_populates="user", cascade="all, delete-orphan")
    goals = relationship("Goal", back_populates="user", cascade="all, delete-orphan")
    recurring_items = relationship("RecurringItem", back_populates="user", cascade="all, delete-orphan")
    family_memberships = relationship("FamilyMember", back_populates="user", cascade="all, delete-orphan")
    business_parties = relationship("BusinessParty", back_populates="user", cascade="all, delete-orphan")
    business_invoices = relationship("BusinessInvoice", back_populates="user", cascade="all, delete-orphan")


class Account(Base):
    __tablename__ = "accounts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_number_mask = Column(String(50), nullable=False)
    bank_name = Column(String(100), nullable=False)
    account_type = Column(String(50), default="savings", nullable=False)
    balance = Column(Float, default=0.0, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")


class Category(Base):
    __tablename__ = "categories"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), nullable=False, unique=True)
    slug = Column(String(100), nullable=False, unique=True, index=True)
    parent_id = Column(String(36), ForeignKey("categories.id"), nullable=True)
    icon = Column(String(50), default="tag")
    color = Column(String(20), default="#6366F1")
    is_income = Column(Boolean, default=False, nullable=False)
    monthly_budget = Column(Float, default=0.0, nullable=False)
    is_system = Column(Boolean, default=True, nullable=False)

    subcategories = relationship("Category", backref="parent", remote_side=[id])
    transactions = relationship("Transaction", back_populates="category")
    budgets = relationship("Budget", back_populates="category")


class RawIngest(Base):
    __tablename__ = "raw_ingests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    bank_detected = Column(String(100), nullable=False)
    raw_content = Column(Text, nullable=True)
    row_count = Column(Integer, default=0, nullable=False)
    status = Column(String(50), default="processed", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="raw_ingests")
    transactions = relationship("Transaction", back_populates="raw_ingest")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    raw_ingest_id = Column(String(36), ForeignKey("raw_ingests.id", ondelete="SET NULL"), nullable=True, index=True)

    amount = Column(Float, nullable=False)
    txn_type = Column(String(20), nullable=False)
    date = Column(DateTime, nullable=False, index=True)
    payee_merchant = Column(String(255), nullable=False, index=True)
    upi_ref = Column(String(100), nullable=True, index=True)
    vpa = Column(String(150), nullable=True, index=True)
    description = Column(Text, nullable=True)
    balance_after = Column(Float, nullable=True)

    source = Column(String(50), default="keyword", nullable=False)
    confidence = Column(Float, default=1.0, nullable=False)
    status = Column(String(50), default="verified", nullable=False)
    is_flagged = Column(Boolean, default=False, nullable=False, index=True)
    flag_reason = Column(String(255), nullable=True)

    dedupe_hash = Column(String(64), unique=True, nullable=False, index=True)
    
    notes = Column(Text, nullable=True)
    tags = Column(String(255), nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="transactions")
    account = relationship("Account", back_populates="transactions")
    category = relationship("Category", back_populates="transactions")
    raw_ingest = relationship("RawIngest", back_populates="transactions")


class MerchantRule(Base):
    __tablename__ = "merchant_rules"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    match_pattern = Column(String(255), nullable=False)
    match_type = Column(String(50), default="contains", nullable=False)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    priority = Column(Integer, default=10, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="merchant_rules")


class Budget(Base):
    __tablename__ = "budgets"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, index=True)
    monthly_limit = Column(Float, nullable=False)
    alert_threshold_80 = Column(Boolean, default=True, nullable=False)
    alert_threshold_100 = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="budgets")
    category = relationship("Category", back_populates="budgets")


class Goal(Base):
    __tablename__ = "goals"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    target_amount = Column(Float, nullable=False)
    current_amount = Column(Float, default=0.0, nullable=False)
    target_date = Column(DateTime, nullable=False)
    color = Column(String(20), default="#10B981")
    icon = Column(String(50), default="target")
    is_achieved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="goals")


class RecurringItem(Base):
    __tablename__ = "recurring_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    payee_merchant = Column(String(255), nullable=False)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    amount = Column(Float, nullable=False)
    frequency = Column(String(50), default="monthly", nullable=False)
    next_due_date = Column(DateTime, nullable=False)
    last_seen_date = Column(DateTime, nullable=False)
    confidence = Column(Float, default=1.0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    recurring_type = Column(String(50), default="subscription", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="recurring_items")
    category = relationship("Category")


# ==============================================================================
# FAMILY MODULE MODELS (Parent-Controlled Teen Finance)
# ==============================================================================

class Family(Base):
    __tablename__ = "families"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(150), nullable=False)
    created_by_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    members = relationship("FamilyMember", back_populates="family", cascade="all, delete-orphan")
    approval_requests = relationship("ApprovalRequest", back_populates="family", cascade="all, delete-orphan")


class FamilyMember(Base):
    __tablename__ = "family_members"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    family_id = Column(String(36), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), default="teen", nullable=False) # parent (admin), teen
    allowance_amount = Column(Float, default=3000.0, nullable=False)
    allowance_frequency = Column(String(20), default="monthly", nullable=False) # weekly, monthly
    monthly_limit = Column(Float, default=5000.0, nullable=False)
    approval_threshold = Column(Float, default=1000.0, nullable=False) # Spend above this needs parent approval
    merchant_blocklist = Column(JSON, default=list, nullable=False) # e.g. ["PUBG", "Dream11", "Liquor"]
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    family = relationship("Family", back_populates="members")
    user = relationship("User", back_populates="family_memberships")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    family_id = Column(String(36), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True)
    teen_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    payee_merchant = Column(String(255), nullable=False)
    amount = Column(Float, nullable=False)
    category_name = Column(String(100), default="Shopping", nullable=False)
    purpose_note = Column(String(255), nullable=False)
    status = Column(String(20), default="pending", nullable=False) # pending, approved, rejected
    parent_note = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    family = relationship("Family", back_populates="approval_requests")


# ==============================================================================
# SMALL BUSINESS MODULE MODELS (Kirana / MSME / Shop Owner)
# ==============================================================================

class BusinessParty(Base):
    __tablename__ = "business_parties"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    party_type = Column(String(20), nullable=False) # customer, supplier
    phone = Column(String(20), nullable=True)
    email = Column(String(100), nullable=True)
    gstin = Column(String(20), nullable=True) # e.g. 29ABCDE1234F1Z5
    address = Column(String(255), nullable=True)
    balance = Column(Float, default=0.0, nullable=False) # +ve means they owe you (receivable), -ve means you owe them (payable)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="business_parties")
    invoices = relationship("BusinessInvoice", back_populates="party")


class BusinessInvoice(Base):
    __tablename__ = "business_invoices"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    party_id = Column(String(36), ForeignKey("business_parties.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_number = Column(String(50), nullable=False) # e.g. INV-2026-089
    invoice_type = Column(String(20), nullable=False) # receivable (sales), payable (expense/vendor)
    amount = Column(Float, nullable=False) # Base amount
    tax_rate_pct = Column(Float, default=18.0, nullable=False) # 5, 12, 18, 28% GST
    tax_amount = Column(Float, default=0.0, nullable=False)
    total_amount = Column(Float, nullable=False)
    due_date = Column(DateTime, nullable=False)
    status = Column(String(20), default="pending", nullable=False) # pending, paid, overdue
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="business_invoices")
    party = relationship("BusinessParty", back_populates="invoices")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), nullable=True, index=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=True)
    old_values = Column(JSON, nullable=True)
    new_values = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
