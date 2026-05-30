"""
Writeback API — post journal entries directly to QBO or Xero.
POST /journal-entries   → Create a balanced JE in the client's accounting platform.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID
import structlog

from app.api.auth import get_current_user_from_token
from app.db.base import get_db
from app.db.models import User, Client, PlatformType
from pydantic import BaseModel

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1", tags=["writeback"])

# Graceful import — services may not be configured in all environments
try:
    from app.services.qbo_service import QBOService
    _qbo_available = True
except ImportError:
    _qbo_available = False
    logger.warning("qbo_service_unavailable", reason="intuitlib not installed")

try:
    from app.services.xero_service import XeroService
    _xero_available = True
except ImportError:
    _xero_available = False
    logger.warning("xero_service_unavailable", reason="xero-python not installed")


class JournalEntryLine(BaseModel):
    account_id: str
    amount: float
    is_credit: bool
    description: str = ""


class JournalEntryCreate(BaseModel):
    client_id: UUID
    memo: str
    lines: List[JournalEntryLine]


@router.post("/journal-entries", response_model=dict)
async def create_journal_entry(
    je: JournalEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_token),
):
    """
    Creates a new journal entry directly in the client's accounting platform.
    Typically used for resolving exceptions (bank fees, rounding differences, etc.).
    The entry must be balanced (total debits == total credits).
    """
    client = db.query(Client).filter(
        Client.id == je.client_id,
        Client.firm_id == current_user.firm_id,
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    # Validate the JE is balanced
    credits = sum(line.amount for line in je.lines if line.is_credit)
    debits = sum(line.amount for line in je.lines if not line.is_credit)
    if abs(credits - debits) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Journal entry must be balanced (debits={debits:.2f}, credits={credits:.2f}).",
        )

    if client.platform == PlatformType.QBO:
        if not _qbo_available:
            raise HTTPException(
                status_code=503,
                detail="QBO integration not available. Install intuitlib to enable.",
            )
        qbo_lines = [
            {
                "amount": line.amount,
                "posting_type": "Credit" if line.is_credit else "Debit",
                "account_id": line.account_id,
                "description": line.description,
            }
            for line in je.lines
        ]
        try:
            qbo = QBOService()
            result = qbo.create_journal_entry(client, qbo_lines, je.memo)
            logger.info("qbo_je_posted", client_id=str(client.id),
                        je_id=result.get("Id"))
            return {"status": "success", "platform": "qbo",
                    "reference": result.get("Id")}
        except Exception as e:
            logger.error("qbo_je_failed", error=str(e))
            raise HTTPException(status_code=500,
                                detail=f"Failed to post to QBO: {str(e)}")

    elif client.platform == PlatformType.XERO:
        if not _xero_available:
            raise HTTPException(
                status_code=503,
                detail="Xero integration not available. Install xero-python to enable.",
            )
        xero_lines = [line.dict() for line in je.lines]
        try:
            xero = XeroService()
            result = xero.create_manual_journal(client, xero_lines, je.memo)
            logger.info("xero_je_posted", client_id=str(client.id),
                        je_id=result.get("ManualJournalID"))
            return {"status": "success", "platform": "xero",
                    "reference": result.get("ManualJournalID")}
        except Exception as e:
            logger.error("xero_je_failed", error=str(e))
            raise HTTPException(status_code=500,
                                detail=f"Failed to post to Xero: {str(e)}")

    else:
        raise HTTPException(status_code=400, detail="Unsupported platform")


@router.get("/journal-entries/templates")
async def get_je_templates(
    current_user: User = Depends(get_current_user_from_token),
):
    """
    Return pre-built JE templates for common exception types.
    Account IDs are placeholders — the frontend maps them to the client's chart of accounts.
    """
    return {
        "templates": [
            {
                "id": "bank_fee",
                "name": "Bank Service Charge",
                "description": "Monthly bank maintenance fee",
                "lines": [
                    {"account_id": "bank_fees_expense", "amount": 0,
                     "is_credit": False, "description": "Bank service charge"},
                    {"account_id": "operating_checking", "amount": 0,
                     "is_credit": True, "description": "Bank service charge"},
                ],
            },
            {
                "id": "interest_income",
                "name": "Interest Income",
                "description": "Interest earned on bank account",
                "lines": [
                    {"account_id": "operating_checking", "amount": 0,
                     "is_credit": False, "description": "Interest income"},
                    {"account_id": "interest_income", "amount": 0,
                     "is_credit": True, "description": "Interest income"},
                ],
            },
            {
                "id": "rounding",
                "name": "Rounding Difference",
                "description": "Minor rounding adjustment",
                "lines": [
                    {"account_id": "rounding_adjustment", "amount": 0,
                     "is_credit": False, "description": "Rounding difference"},
                    {"account_id": "operating_checking", "amount": 0,
                     "is_credit": True, "description": "Rounding difference"},
                ],
            },
            {
                "id": "nsf_fee",
                "name": "NSF / Returned Item Fee",
                "description": "Non-sufficient funds fee",
                "lines": [
                    {"account_id": "bank_fees_expense", "amount": 0,
                     "is_credit": False, "description": "NSF fee"},
                    {"account_id": "operating_checking", "amount": 0,
                     "is_credit": True, "description": "NSF fee"},
                ],
            },
            {
                "id": "fx_gain",
                "name": "Foreign Exchange Gain",
                "description": "FX gain on foreign currency transaction",
                "lines": [
                    {"account_id": "operating_checking", "amount": 0,
                     "is_credit": False, "description": "FX gain"},
                    {"account_id": "fx_gain_loss", "amount": 0,
                     "is_credit": True, "description": "FX gain"},
                ],
            },
        ]
    }
