from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Dict, Any
from decimal import Decimal
from datetime import datetime
from enum import Enum

# Enums
class PlatformType(str, Enum):
    QBO = "qbo"
    XERO = "xero"

class ReconciliationStatus(str, Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    COMPLETE = "complete"

class MatchType(str, Enum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    COMPOSITE = "composite"
    PARTIAL = "partial"
    MANUAL = "manual"

class ExceptionCategory(str, Enum):
    MISSING_GL = "missing_gl_entry"
    MISSING_BANK = "missing_bank_entry"
    AMOUNT_MISMATCH = "amount_mismatch"
    DUPLICATE = "duplicate"
    NEW_VENDOR = "new_vendor"
    TIMING = "timing_difference"

# Firm / White Label
class FirmBrandingSchema(BaseModel):
    primary_color: str = "#2563eb"
    secondary_color: str = "#1e40af"
    accent_color: str = "#10b981"
    logo_url: Optional[str] = None
    portal_title: Optional[str] = "Client Portal"
    custom_css: Optional[str] = None

class FirmCreate(BaseModel):
    name: str
    slug: str
    email: str
    password: str

class FirmResponse(BaseModel):
    id: str
    name: str
    slug: str
    primary_color: str
    logo_url: Optional[str]
    plan_tier: str
    created_at: datetime

# Client
class ClientCreate(BaseModel):
    name: str
    industry: Optional[str] = None
    platform: PlatformType
    auto_approve_threshold: Optional[float] = 0.90

class ClientResponse(BaseModel):
    id: str
    name: str
    industry: Optional[str]
    platform: PlatformType
    last_reconciled_at: Optional[datetime]
    reconciliation_status: ReconciliationStatus
    bank_account_count: int = 0

class ClientDetail(ClientResponse):
    branding: Optional[FirmBrandingSchema] = None
    settings: Dict[str, Any] = {}

# Bank Account
class BankAccountCreate(BaseModel):
    name: str
    account_type: str
    currency: str = "USD"
    plaid_public_token: Optional[str] = None

class BankAccountResponse(BaseModel):
    id: str
    name: str
    account_type: str
    currency: str
    bank_balance: Optional[Decimal]
    book_balance: Optional[Decimal]
    last_synced_at: Optional[datetime]
    is_active: bool

# Transaction
class TransactionResponse(BaseModel):
    id: str
    date: datetime
    amount: Decimal
    currency: str
    description: str
    status: str
    confidence_score: Optional[float] = None
    match_id: Optional[str] = None

class MatchConfirmationRequest(BaseModel):
    match_id: str
    confirmed: bool  # True = confirm, False = reject
    notes: Optional[str] = None

class BulkMatchRequest(BaseModel):
    confirmations: List[MatchConfirmationRequest]

# Reconciliation Run
class ReconciliationStartRequest(BaseModel):
    client_id: str
    account_ids: Optional[List[str]] = None  # None = all accounts
    period_start: datetime
    period_end: datetime

class ReconciliationStatusResponse(BaseModel):
    run_id: str
    client_id: str
    status: ReconciliationStatus
    total_bank_txns: int
    total_gl_txns: int
    auto_matched_count: int
    suggested_count: int
    exception_count: int
    started_at: datetime
    completed_at: Optional[datetime] = None

class ReconciliationPackage(BaseModel):
    run_id: str
    client_id: str
    client_name: str
    period_start: datetime
    period_end: datetime

    # Sections
    auto_matched: List[Dict[str, Any]]
    suggested_matches: List[Dict[str, Any]]
    exceptions: List[Dict[str, Any]]
    balance_statement: Dict[str, Any]

    # Actions
    can_approve: bool
    requires_reviewer: bool

class ExceptionResolutionRequest(BaseModel):
    exception_id: str
    resolution_type: str  # create_je, mark_reconciling, contact_client, ignore
    notes: Optional[str] = None
    journal_entry_data: Optional[Dict[str, Any]] = None

class JournalEntrySuggestion(BaseModel):
    exception_id: str
    description: str
    debit_account_id: str
    credit_account_id: str
    amount: Decimal
    suggested_memo: str

# Dashboard
class DashboardSummary(BaseModel):
    firm_id: str
    total_clients: int
    pending_reconciliations: int
    in_review_count: int
    completed_today: int
    total_exceptions: int
    hours_saved_this_month: float

class ClientReconciliationCard(BaseModel):
    client_id: str
    client_name: str
    status: ReconciliationStatus
    last_reconciled: Optional[datetime]
    exception_count: int
    match_rate: float
    account_names: List[str]

# White Label
class WhiteLabelConfig(BaseModel):
    firm_name: str
    primary_color: str
    logo_url: Optional[str]
    custom_domain: Optional[str]
    email_from_name: Optional[str]
    portal_title: Optional[str]
