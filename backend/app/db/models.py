from sqlalchemy import (
    Column, String, DateTime, Numeric, Boolean, Text, ForeignKey, 
    Enum, Integer, JSON, Index, UniqueConstraint, create_engine
)
from sqlalchemy.types import TypeDecorator, CHAR
from sqlalchemy.orm import relationship, validates
from sqlalchemy.sql import func
from app.db.base import Base
import uuid
import enum

# UUID type that works with both SQLite and PostgreSQL
class UUID(TypeDecorator):
    """Platform-independent UUID type. Uses PostgreSQL's UUID type when
    available, otherwise uses CHAR(36) for SQLite.
    Accepts as_uuid=True kwarg for PostgreSQL-style compatibility."""
    impl = CHAR
    cache_ok = True

    def __init__(self, as_uuid=True, *args, **kwargs):
        # Accept as_uuid but ignore it — we always handle UUIDs as strings internally
        self.as_uuid = as_uuid
        super().__init__(*args, **kwargs)

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        try:
            return uuid.UUID(str(value))
        except (ValueError, AttributeError):
            return value

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            # Lazy import to avoid pulling the full postgresql dialect at module level
            from sqlalchemy.dialects.postgresql import UUID as PG_UUID
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))


# Enums
class UserRole(str, enum.Enum):
    FIRM_ADMIN = "firm_admin"
    ACCOUNTANT = "accountant"
    REVIEWER = "reviewer"
    READ_ONLY = "read_only"
    CLIENT = "client"

class AccountType(str, enum.Enum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"
    LOAN = "loan"

class TransactionStatus(str, enum.Enum):
    PENDING = "pending"
    UNMATCHED = "unmatched"
    MATCHED = "matched"
    SUGGESTED = "suggested"
    EXCEPTION = "exception"
    APPROVED = "approved"

class ReconciliationStatus(str, enum.Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    COMPLETE = "complete"

class MatchType(str, enum.Enum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    COMPOSITE = "composite"
    PARTIAL = "partial"
    MANUAL = "manual"

class ExceptionCategory(str, enum.Enum):
    MISSING_GL = "missing_gl_entry"
    MISSING_BANK = "missing_bank_entry"
    AMOUNT_MISMATCH = "amount_mismatch"
    DUPLICATE = "duplicate"
    NEW_VENDOR = "new_vendor"
    TIMING = "timing_difference"

class PlatformType(str, enum.Enum):
    QBO = "qbo"
    XERO = "xero"

# Firm (Tenant)
class Firm(Base):
    __tablename__ = "firms"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    is_active = Column(Boolean, default=True)

    # White-label settings
    primary_color = Column(String(7), default="#2563eb")
    logo_url = Column(String(500), nullable=True)
    custom_domain = Column(String(255), nullable=True)
    email_from_name = Column(String(100), nullable=True)

    # Billing
    plan_tier = Column(String(50), default="starter")
    monthly_price_per_client = Column(Numeric(10, 2), default=75.00)
    setup_fee_paid = Column(Boolean, default=False)

    # Integrations
    plaid_secret = Column(String(255), nullable=True)  # Encrypted at application layer

    # Relationships
    users = relationship("User", back_populates="firm", lazy="dynamic")
    clients = relationship("Client", back_populates="firm", lazy="dynamic")
    branding = relationship("FirmBranding", back_populates="firm", uselist=False)

class FirmBranding(Base):
    __tablename__ = "firm_brandings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False)

    # UI Theming
    primary_color = Column(String(7), default="#2563eb")
    secondary_color = Column(String(7), default="#1e40af")
    accent_color = Column(String(7), default="#10b981")
    logo_url = Column(String(500), nullable=True)
    favicon_url = Column(String(500), nullable=True)
    custom_css = Column(Text, nullable=True)

    # Email templates
    email_header_html = Column(Text, nullable=True)
    email_footer_html = Column(Text, nullable=True)

    # Client portal
    portal_title = Column(String(100), default="Client Portal")
    portal_subdomain = Column(String(100), nullable=True, unique=True)

    firm = relationship("Firm", back_populates="branding")

class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    email = Column(String(255), nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    role = Column(Enum(UserRole), default=UserRole.ACCOUNTANT, nullable=False)
    is_active = Column(Boolean, default=True)
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String(255), nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Segregation of duties: preparer cannot approve
    can_prepare = Column(Boolean, default=True)
    can_approve = Column(Boolean, default=False)

    firm = relationship("Firm", back_populates="users")
    client = relationship("Client", back_populates="users")

    __table_args__ = (UniqueConstraint("firm_id", "email", name="uq_firm_user_email"),)

class Client(Base):
    __tablename__ = "clients"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    parent_client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    industry = Column(String(100), nullable=True)

    # Accounting platform
    platform = Column(Enum(PlatformType), nullable=False)
    platform_org_id = Column(String(255), nullable=True)  # QBO Realm ID or Xero Org ID

    # OAuth tokens (encrypted)
    platform_access_token = Column(Text, nullable=True)
    platform_refresh_token = Column(Text, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)

    # Reconciliation settings
    auto_approve_threshold = Column(Numeric(5, 2), default=0.90)
    date_tolerance_days = Column(Integer, default=5)
    amount_tolerance_pct = Column(Numeric(5, 2), default=0.05)
    amount_tolerance_absolute = Column(Numeric(10, 2), default=1.00)

    # Status
    is_active = Column(Boolean, default=True)
    last_reconciled_at = Column(DateTime(timezone=True), nullable=True)
    reconciliation_status = Column(Enum(ReconciliationStatus), default=ReconciliationStatus.PENDING)

    firm = relationship("Firm", back_populates="clients")
    users = relationship("User", back_populates="client", lazy="dynamic")
    parent = relationship("Client", remote_side=[id], back_populates="subsidiaries")
    subsidiaries = relationship("Client", back_populates="parent")
    bank_accounts = relationship("BankAccount", back_populates="client", lazy="dynamic")
    gl_transactions = relationship("GLTransaction", back_populates="client", lazy="dynamic")
    reconciliation_runs = relationship("ReconciliationRun", back_populates="client", lazy="dynamic")

    __table_args__ = (Index("idx_client_firm_status", "firm_id", "reconciliation_status"),)

class BankAccount(Base):
    __tablename__ = "bank_accounts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)

    name = Column(String(255), nullable=False)
    account_type = Column(Enum(AccountType), nullable=False)
    currency = Column(String(3), default="USD")

    # Plaid identifiers
    plaid_account_id = Column(String(255), nullable=True)
    plaid_item_id = Column(String(255), nullable=True)
    plaid_access_token = Column(Text, nullable=True)  # Encrypted

    # QBO/Xero identifiers
    platform_account_id = Column(String(255), nullable=True)

    # Current balances
    bank_balance = Column(Numeric(15, 2), nullable=True)
    book_balance = Column(Numeric(15, 2), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)

    is_active = Column(Boolean, default=True)

    client = relationship("Client", back_populates="bank_accounts")
    transactions = relationship("BankTransaction", back_populates="account", lazy="dynamic")

class BankTransaction(Base):
    __tablename__ = "bank_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    account_id = Column(UUID(as_uuid=True), ForeignKey("bank_accounts.id"), nullable=False, index=True)

    # Transaction data
    transaction_id = Column(String(255), nullable=False)  # Bank's ID
    transaction_date = Column(DateTime(timezone=True), nullable=False, index=True)
    posted_date = Column(DateTime(timezone=True), nullable=True)
    amount = Column(Numeric(15, 2), nullable=False)  # Positive = inflow, Negative = outflow
    currency = Column(String(3), default="USD")

    # Description fields
    raw_description = Column(Text, nullable=False)
    cleaned_description = Column(Text, nullable=True)
    merchant_name = Column(String(255), nullable=True)
    category = Column(String(100), nullable=True)

    # Reference data
    check_number = Column(String(50), nullable=True)
    reference_number = Column(String(255), nullable=True)

    # Status
    status = Column(Enum(TransactionStatus), default=TransactionStatus.UNMATCHED)

    # Matching
    match_id = Column(UUID(as_uuid=True), ForeignKey("matched_pairs.id"), nullable=True)
    confidence_score = Column(Numeric(5, 2), nullable=True)

    # Metadata
    imported_at = Column(DateTime(timezone=True), server_default=func.now())
    metadata_json = Column(JSON, nullable=True)  # Plaid metadata, location, etc.

    account = relationship("BankAccount", back_populates="transactions")
    match = relationship("MatchedPair", back_populates="bank_txns", foreign_keys=[match_id])

    __table_args__ = (
        UniqueConstraint("account_id", "transaction_id", name="uq_bank_txn_per_account"),
        Index("idx_bank_txn_client_status_amount", "client_id", "status", "amount"),
        Index("idx_bank_txn_client_date_status", "client_id", "transaction_date", "status"),
    )

class GLTransaction(Base):
    __tablename__ = "gl_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)

    # Platform data
    platform_txn_id = Column(String(255), nullable=False)
    platform_type = Column(String(50), nullable=False)  # invoice, bill, payment, journal, expense

    # Transaction data
    txn_date = Column(DateTime(timezone=True), nullable=False, index=True)
    amount = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(3), default="USD")

    # Description / Counterparty
    description = Column(Text, nullable=True)
    vendor_name = Column(String(255), nullable=True)
    customer_name = Column(String(255), nullable=True)

    # Reference
    doc_number = Column(String(100), nullable=True)  # Invoice #, Bill #
    reference = Column(String(255), nullable=True)

    # Account mapping
    chart_account_id = Column(String(255), nullable=True)
    chart_account_name = Column(String(255), nullable=True)

    # Status
    status = Column(Enum(TransactionStatus), default=TransactionStatus.UNMATCHED)
    is_reconciled = Column(Boolean, default=False)  # In our system

    # Matching
    match_id = Column(UUID(as_uuid=True), ForeignKey("matched_pairs.id"), nullable=True)
    confidence_score = Column(Numeric(5, 2), nullable=True)

    imported_at = Column(DateTime(timezone=True), server_default=func.now())
    metadata_json = Column(JSON, nullable=True)

    client = relationship("Client", back_populates="gl_transactions")
    match = relationship("MatchedPair", back_populates="gl_txns", foreign_keys=[match_id])

    __table_args__ = (
        UniqueConstraint("client_id", "platform_txn_id", name="uq_gl_txn_per_client"),
        Index("idx_gl_txn_client_status_amount", "client_id", "status", "amount"),
        Index("idx_gl_txn_client_date_status", "client_id", "txn_date", "status"),
    )

class MatchedPair(Base):
    __tablename__ = "matched_pairs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    run_id = Column(UUID(as_uuid=True), ForeignKey("reconciliation_runs.id"), nullable=False, index=True)

    match_type = Column(Enum(MatchType), nullable=False)
    confidence_score = Column(Numeric(5, 2), nullable=False)

    # For composite matches
    is_composite = Column(Boolean, default=False)
    composite_notes = Column(Text, nullable=True)

    # Approval
    auto_matched = Column(Boolean, default=False)
    approved_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)

    # Reversibility
    is_reversed = Column(Boolean, default=False)
    reversed_at = Column(DateTime(timezone=True), nullable=True)
    reversed_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    bank_txns = relationship("BankTransaction", back_populates="match", foreign_keys="BankTransaction.match_id")
    gl_txns = relationship("GLTransaction", back_populates="match", foreign_keys="GLTransaction.match_id")
    reconciliation_run = relationship("ReconciliationRun", back_populates="matches")

class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    account_id = Column(UUID(as_uuid=True), ForeignKey("bank_accounts.id"), nullable=True)

    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)

    # Statistics
    total_bank_txns = Column(Integer, default=0)
    total_gl_txns = Column(Integer, default=0)
    auto_matched_count = Column(Integer, default=0)
    suggested_count = Column(Integer, default=0)
    exception_count = Column(Integer, default=0)

    # Status
    status = Column(Enum(ReconciliationStatus), default=ReconciliationStatus.PENDING)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    approved_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)

    # Certificate generation
    certificate_pdf_url = Column(String(500), nullable=True)

    client = relationship("Client", back_populates="reconciliation_runs")
    matches = relationship("MatchedPair", back_populates="reconciliation_run", lazy="dynamic")
    exceptions = relationship("ExceptionItem", back_populates="reconciliation_run", lazy="dynamic")

class ExceptionItem(Base):
    __tablename__ = "exception_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    run_id = Column(UUID(as_uuid=True), ForeignKey("reconciliation_runs.id"), nullable=False, index=True)

    exception_type = Column(Enum(ExceptionCategory), nullable=False)
    severity = Column(String(20), default="medium")  # low, medium, high

    # Linked transactions (one or both may be null)
    bank_txn_id = Column(UUID(as_uuid=True), ForeignKey("bank_transactions.id"), nullable=True)
    gl_txn_id = Column(UUID(as_uuid=True), ForeignKey("gl_transactions.id"), nullable=True)

    # Details
    description = Column(Text, nullable=False)
    suggested_resolution = Column(Text, nullable=True)
    resolved_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolution_notes = Column(Text, nullable=True)

    # Client communication
    client_query_sent = Column(Boolean, default=False)
    client_response = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    reconciliation_run = relationship("ReconciliationRun", back_populates="exceptions")
    bank_txn = relationship("BankTransaction")
    gl_txn = relationship("GLTransaction")

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    action = Column(String(100), nullable=False)  # e.g., "match_confirmed", "exception_resolved"
    entity_type = Column(String(100), nullable=False)  # "matched_pair", "exception_item"
    entity_id = Column(String(255), nullable=False)

    before_value = Column(JSON, nullable=True)
    after_value = Column(JSON, nullable=True)

    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("idx_audit_firm_time", "firm_id", "timestamp"),
        Index("idx_audit_entity", "entity_type", "entity_id"),
    )

class RecurringPattern(Base):
    """ML-discovered recurring transaction patterns for auto-rule creation."""
    __tablename__ = "recurring_patterns"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)

    pattern_name = Column(String(255), nullable=False)
    merchant_name = Column(String(255), nullable=False)
    amount = Column(Numeric(15, 2), nullable=True)
    amount_variance_pct = Column(Numeric(5, 2), default=0.0)
    frequency = Column(String(50), nullable=False)  # weekly, monthly, biweekly
    day_of_month = Column(Integer, nullable=True)

    chart_account_id = Column(String(255), nullable=True)
    vendor_id = Column(String(255), nullable=True)

    confidence = Column(Numeric(5, 2), default=0.0)
    occurrence_count = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), nullable=True)

class ExceptionResolutionStrategy(Base):
    """Predictive ML learning table for auto-resolving exceptions."""
    __tablename__ = "exception_resolution_strategies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    
    exception_type = Column(Enum(ExceptionCategory), nullable=False)
    trigger_condition_json = Column(JSON, nullable=False)
    resolution_action_json = Column(JSON, nullable=False)
    
    success_count = Column(Integer, default=0)
    confidence_score = Column(Numeric(5, 2), default=0.0)
    is_active = Column(Boolean, default=True)

class AlertRule(Base):
    """Real-time monitoring thresholds for anomalies."""
    __tablename__ = "alert_rules"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firms.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    
    alert_type = Column(String(100), nullable=False)
    threshold_value = Column(Numeric(15, 2), nullable=True)
    is_active = Column(Boolean, default=True)
    
    notify_email = Column(String(255), nullable=True)

