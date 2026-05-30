from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
import structlog
from datetime import datetime

from app.api.auth import get_current_user_from_token
from app.db.base import get_db
from app.db.models import User, UserRole, ExceptionItem, TransactionStatus
from pydantic import BaseModel

logger = structlog.get_logger()
router = APIRouter()

class ClientQueryResponse(BaseModel):
    exception_id: str
    response_text: str

@router.get("/portal/queries")
async def get_client_queries(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_token)
):
    """
    Returns pending queries (exceptions) for the client portal.
    """
    if current_user.role != UserRole.CLIENT:
        raise HTTPException(status_code=403, detail="Only client users can access the portal API.")

    exceptions = db.query(ExceptionItem).filter(
        ExceptionItem.client_id == current_user.client_id,
        ExceptionItem.resolved_at == None,
        ExceptionItem.client_query_sent == True
    ).all()

    return [{"id": str(e.id), "description": e.description, "severity": e.severity} for e in exceptions]

@router.post("/portal/queries/respond")
async def respond_to_query(
    payload: ClientQueryResponse,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_token)
):
    """
    Client responds to a query, attaching notes/receipts.
    """
    if current_user.role != UserRole.CLIENT:
        raise HTTPException(status_code=403, detail="Access denied")

    exception = db.query(ExceptionItem).filter(
        ExceptionItem.id == payload.exception_id,
        ExceptionItem.client_id == current_user.client_id
    ).first()

    if not exception:
        raise HTTPException(status_code=404, detail="Query not found")

    exception.client_response = payload.response_text
    exception.client_query_sent = False # Moves back to accountant's queue
    
    db.commit()
    logger.info("client_query_responded", exception_id=str(exception.id), client_id=str(current_user.client_id))
    
    return {"status": "success", "message": "Response submitted"}
