"""
Clients & Bank Accounts CRUD API
- GET    /api/v1/clients              → List clients for current firm
- POST   /api/v1/clients              → Create new client
- GET    /api/v1/clients/{id}         → Get client detail
- PUT    /api/v1/clients/{id}         → Update client settings
- DELETE /api/v1/clients/{id}         → Soft-delete client
- GET    /api/v1/clients/{id}/accounts        → List bank accounts
- POST   /api/v1/clients/{id}/accounts        → Add bank account
- PUT    /api/v1/clients/{id}/accounts/{aid}  → Update account
- GET    /api/v1/clients/{id}/transactions     → Get transactions
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import List, Optional
from decimal import Decimal
from datetime import datetime, date
from pydantic import BaseModel
import structlog
import uuid

from app.db.base import get_db
from app.db.models import (
    Client, BankAccount, BankTransaction, GLTransaction,
    PlatformType, AccountType, ReconciliationStatus, TransactionStatus, User
)
from app.core.security import decode_token
from app.core.config import settings

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1/clients", tags=["clients"])


# ── Auth helper ───────────────────────────────────────────────────────────────

def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    payload = decode_token(auth[7:])
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    return user


# ── Schemas ───────────────────────────────────────────────────────────────────

class ClientCreateRequest(BaseModel):
    name: str
    industry: Optional[str] = None
    platform: str  # "qbo" | "xero"
    auto_approve_threshold: float = 0.90
    date_tolerance_days: int = 5
    amount_tolerance_pct: float = 0.05


class ClientUpdateRequest(BaseModel):
    name: Optional[str] = None
    industry: Optional[str] = None
    auto_approve_threshold: Optional[float] = None
    date_tolerance_days: Optional[int] = None


class BankAccountCreateRequest(BaseModel):
    name: str
    account_type: str  # "checking" | "savings" | "credit_card"
    currency: str = "USD"
    bank_balance: Optional[float] = None
    book_balance: Optional[float] = None


class TransactionCreateRequest(BaseModel):
    transaction_id: str
    transaction_date: datetime
    amount: float
    raw_description: str
    reference_number: Optional[str] = None
    check_number: Optional[str] = None


class GLTransactionCreateRequest(BaseModel):
    platform_txn_id: str
    platform_type: str
    txn_date: datetime
    amount: float
    description: Optional[str] = None
    vendor_name: Optional[str] = None
    doc_number: Optional[str] = None
    reference: Optional[str] = None
    chart_account_name: Optional[str] = None


# ── Client Endpoints ──────────────────────────────────────────────────────────

@router.get("")
async def list_clients(
    request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    clients = db.query(Client).filter(Client.firm_id == user.firm_id).all()
    result = []
    for c in clients:
        accounts = db.query(BankAccount).filter(BankAccount.client_id == c.id).all()
        result.append({
            "id": str(c.id),
            "name": c.name,
            "industry": c.industry,
            "platform": c.platform.value,
            "reconciliation_status": c.reconciliation_status.value,
            "last_reconciled_at": c.last_reconciled_at,
            "bank_account_count": len(accounts),
            "auto_approve_threshold": float(c.auto_approve_threshold or 0.90),
        })
    return result


@router.post("", status_code=201)
async def create_client(
    req: ClientCreateRequest, request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    try:
        platform = PlatformType(req.platform)
    except ValueError:
        raise HTTPException(status_code=400, detail="Platform must be 'qbo' or 'xero'")

    client = Client(
        firm_id=user.firm_id,
        name=req.name,
        industry=req.industry,
        platform=platform,
        auto_approve_threshold=Decimal(str(req.auto_approve_threshold)),
        date_tolerance_days=req.date_tolerance_days,
        amount_tolerance_pct=Decimal(str(req.amount_tolerance_pct)),
        reconciliation_status=ReconciliationStatus.PENDING,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    logger.info("client_created", client_id=str(client.id), firm_id=str(user.firm_id))
    return {"id": str(client.id), "name": client.name, "platform": client.platform.value}


@router.get("/{client_id}")
async def get_client(
    client_id: str, request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    accounts = db.query(BankAccount).filter(BankAccount.client_id == client.id).all()
    return {
        "id": str(client.id),
        "name": client.name,
        "industry": client.industry,
        "platform": client.platform.value,
        "reconciliation_status": client.reconciliation_status.value,
        "last_reconciled_at": client.last_reconciled_at,
        "auto_approve_threshold": float(client.auto_approve_threshold or 0.90),
        "date_tolerance_days": client.date_tolerance_days,
        "amount_tolerance_pct": float(client.amount_tolerance_pct or 0.05),
        "bank_accounts": [
            {
                "id": str(a.id),
                "name": a.name,
                "account_type": a.account_type.value,
                "currency": a.currency,
                "bank_balance": float(a.bank_balance) if a.bank_balance else None,
                "book_balance": float(a.book_balance) if a.book_balance else None,
                "last_synced_at": a.last_synced_at,
                "is_active": a.is_active,
            }
            for a in accounts
        ],
    }


@router.put("/{client_id}")
async def update_client(
    client_id: str, req: ClientUpdateRequest,
    request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    if req.name is not None:
        client.name = req.name
    if req.industry is not None:
        client.industry = req.industry
    if req.auto_approve_threshold is not None:
        client.auto_approve_threshold = Decimal(str(req.auto_approve_threshold))
    if req.date_tolerance_days is not None:
        client.date_tolerance_days = req.date_tolerance_days

    db.commit()
    return {"status": "updated", "id": client_id}


# ── Bank Account Endpoints ────────────────────────────────────────────────────

@router.get("/{client_id}/accounts")
async def list_accounts(
    client_id: str, request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    accounts = db.query(BankAccount).filter(BankAccount.client_id == client_id).all()
    return [
        {
            "id": str(a.id),
            "name": a.name,
            "account_type": a.account_type.value,
            "currency": a.currency,
            "bank_balance": float(a.bank_balance) if a.bank_balance else None,
            "book_balance": float(a.book_balance) if a.book_balance else None,
            "last_synced_at": a.last_synced_at,
            "is_active": a.is_active,
        }
        for a in accounts
    ]


@router.post("/{client_id}/accounts", status_code=201)
async def create_account(
    client_id: str, req: BankAccountCreateRequest,
    request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    try:
        acct_type = AccountType(req.account_type)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid account_type")

    account = BankAccount(
        client_id=client_id,
        firm_id=str(user.firm_id),
        name=req.name,
        account_type=acct_type,
        currency=req.currency,
        bank_balance=Decimal(str(req.bank_balance)) if req.bank_balance else None,
        book_balance=Decimal(str(req.book_balance)) if req.book_balance else None,
        is_active=True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return {"id": str(account.id), "name": account.name}


# ── Transaction Endpoints (for import/manual entry) ───────────────────────────

@router.post("/{client_id}/accounts/{account_id}/bank-transactions", status_code=201)
async def import_bank_transactions(
    client_id: str, account_id: str,
    transactions: List[TransactionCreateRequest],
    request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    created = 0
    skipped = 0
    for txn_data in transactions:
        # Upsert: skip if transaction_id already exists for this account
        existing = db.query(BankTransaction).filter(
            BankTransaction.account_id == account_id,
            BankTransaction.transaction_id == txn_data.transaction_id,
        ).first()
        if existing:
            skipped += 1
            continue

        txn = BankTransaction(
            firm_id=str(user.firm_id),
            client_id=client_id,
            account_id=account_id,
            transaction_id=txn_data.transaction_id,
            transaction_date=txn_data.transaction_date,
            amount=Decimal(str(txn_data.amount)),
            raw_description=txn_data.raw_description,
            reference_number=txn_data.reference_number,
            check_number=txn_data.check_number,
            status=TransactionStatus.UNMATCHED,
        )
        db.add(txn)
        created += 1

    db.commit()
    return {"created": created, "skipped": skipped}


@router.post("/{client_id}/gl-transactions", status_code=201)
async def import_gl_transactions(
    client_id: str,
    transactions: List[GLTransactionCreateRequest],
    request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    created = 0
    skipped = 0
    for txn_data in transactions:
        existing = db.query(GLTransaction).filter(
            GLTransaction.client_id == client_id,
            GLTransaction.platform_txn_id == txn_data.platform_txn_id,
        ).first()
        if existing:
            skipped += 1
            continue

        txn = GLTransaction(
            firm_id=str(user.firm_id),
            client_id=client_id,
            platform_txn_id=txn_data.platform_txn_id,
            platform_type=txn_data.platform_type,
            txn_date=txn_data.txn_date,
            amount=Decimal(str(txn_data.amount)),
            description=txn_data.description,
            vendor_name=txn_data.vendor_name,
            doc_number=txn_data.doc_number,
            reference=txn_data.reference,
            chart_account_name=txn_data.chart_account_name,
            status=TransactionStatus.UNMATCHED,
        )
        db.add(txn)
        created += 1

    db.commit()
    return {"created": created, "skipped": skipped}


@router.get("/{client_id}/transactions")
async def get_transactions(
    client_id: str,
    tx_type: str = "bank",  # "bank" | "gl"
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    request: Request = None,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    client = db.query(Client).filter(
        Client.id == client_id, Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    if tx_type == "bank":
        q = db.query(BankTransaction).filter(BankTransaction.client_id == client_id)
        if status:
            q = q.filter(BankTransaction.status == status)
        txns = q.order_by(BankTransaction.transaction_date.desc()).offset(offset).limit(limit).all()
        return [
            {
                "id": str(t.id),
                "date": t.transaction_date,
                "amount": float(t.amount),
                "description": t.raw_description,
                "status": t.status.value,
                "confidence_score": float(t.confidence_score) if t.confidence_score else None,
            }
            for t in txns
        ]
    else:
        q = db.query(GLTransaction).filter(GLTransaction.client_id == client_id)
        if status:
            q = q.filter(GLTransaction.status == status)
        txns = q.order_by(GLTransaction.txn_date.desc()).offset(offset).limit(limit).all()
        return [
            {
                "id": str(t.id),
                "date": t.txn_date,
                "amount": float(t.amount),
                "description": t.description,
                "vendor": t.vendor_name,
                "status": t.status.value,
                "doc_number": t.doc_number,
            }
            for t in txns
        ]
