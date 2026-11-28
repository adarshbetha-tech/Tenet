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


class Account(Base):
    __tablename__ = "accounts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_number_mask = Column(String(50), nullable=False) # e.g. "XX4392"
    bank_name = Column(String(100), nullable=False) # SBI, HDFC, ICICI, Axis, Indian Bank, Cash, etc.
    account_type = Column(String(50), default="savings", nullable=False) # savings, current, credit_card, cash, business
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


class RawIngest(Base):
    __tablename__ = "raw_ingests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False) # csv, xlsx, pdf, webhook, aa_mock, manual
    bank_detected = Column(String(100), nullable=False)
    raw_content = Column(Text, nullable=True) # Full raw payload stored for idempotent reprocessing
    row_count = Column(Integer, default=0, nullable=False)
    status = Column(String(50), default="processed", nullable=False) # processed, rolled_back, failed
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

    amount = Column(Float, nullable=False) # Negative for debit/expense, positive for credit/income
    txn_type = Column(String(20), nullable=False) # debit, credit
    date = Column(DateTime, nullable=False, index=True)
    payee_merchant = Column(String(255), nullable=False, index=True) # Merchant name, e.g. Swiggy, Amazon
    upi_ref = Column(String(100), nullable=True, index=True) # 12-digit UPI RRN e.g. 432190881290
    vpa = Column(String(150), nullable=True, index=True) # e.g. swiggy@icici
    description = Column(Text, nullable=True)
    balance_after = Column(Float, nullable=True)

    source = Column(String(50), default="keyword", nullable=False) # rule, keyword, ml, user, manual, webhook
    confidence = Column(Float, default=1.0, nullable=False)
    status = Column(String(50), default="verified", nullable=False) # verified, flagged, pending_review
    is_flagged = Column(Boolean, default=False, nullable=False, index=True)
    flag_reason = Column(String(255), nullable=True)

    # Unique deterministic dedupe_hash to prevent duplicate imports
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
    match_type = Column(String(50), default="contains", nullable=False) # contains, exact, vpa
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    priority = Column(Integer, default=10, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="merchant_rules")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), nullable=True, index=True)
    action = Column(String(100), nullable=False) # CREATE_TX, EDIT_CATEGORY, SPLIT_TX, IMPORT_STATEMENT, UNDO_IMPORT, LOGIN
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=True)
    old_values = Column(JSON, nullable=True)
    new_values = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
