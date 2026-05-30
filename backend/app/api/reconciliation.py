"""
Reconciliation API Endpoints
Core workflow: Start → Match → Review → Approve → Certificate
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Request
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from datetime import datetime, timedelta
from decimal import Decimal
import structlog

from app.db.base import get_db
from app.db.models import (
    ReconciliationRun, Client, BankAccount, BankTransaction, GLTransaction,
    MatchedPair, ExceptionItem, TransactionStatus, ReconciliationStatus,
    MatchType, User, Firm, AuditLog
)
from app.schemas.reconciliation import (
    ReconciliationStartRequest, ReconciliationStatusResponse, ReconciliationPackage,
    MatchConfirmationRequest, BulkMatchRequest, ExceptionResolutionRequest,
    JournalEntrySuggestion, ClientReconciliationCard, DashboardSummary
)
from app.services.matching_engine import MatchingEngine, ContinuousLearningPipeline
from app.core.security import log_audit_event, decode_token
from app.core.config import settings

# Optional integration services — graceful degradation if not configured
try:
    from app.services.plaid_service import PlaidService
    _plaid_available = True
except ImportError:
    _plaid_available = False

try:
    from app.services.qbo_service import QBOService
    _qbo_available = True
except ImportError:
    _qbo_available = False

try:
    from app.services.xero_service import XeroService
    _xero_available = True
except ImportError:
    _xero_available = False


logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1/reconciliation", tags=["reconciliation"])

def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = auth[7:]
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    return user

def require_preparer(user: User):
    if not user.can_prepare:
        raise HTTPException(status_code=403, detail="Insufficient privileges")

def require_approver(user: User):
    if not user.can_approve:
        raise HTTPException(status_code=403, detail="Approver role required")

@router.post("/start", response_model=ReconciliationStatusResponse)
async def start_reconciliation(
    req: ReconciliationStartRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Initiate a new reconciliation run for a client."""
    require_preparer(user)

    client = db.query(Client).filter(
        Client.id == req.client_id,
        Client.firm_id == user.firm_id
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    # Create run record
    run = ReconciliationRun(
        firm_id=user.firm_id,
        client_id=req.client_id,
        period_start=req.period_start,
        period_end=req.period_end,
        status=ReconciliationStatus.PENDING
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Trigger async matching pipeline as a background task
    background_tasks.add_task(
        _execute_matching_pipeline,
        db_session_factory=str(user.firm_id),
        run_id=str(run.id),
        client_id=str(req.client_id),
        firm_id=str(user.firm_id),
        account_ids=req.account_ids
    )

    ip = request.client.host if request and request.client else None
    log_audit_event(db, str(user.firm_id), str(user.id),
                    "reconciliation_started", "reconciliation_run", str(run.id),
                    ip_address=ip)

    return ReconciliationStatusResponse(
        run_id=str(run.id),
        client_id=str(req.client_id),
        status=ReconciliationStatus.PENDING,
        total_bank_txns=0, total_gl_txns=0,
        auto_matched_count=0, suggested_count=0, exception_count=0,
        started_at=run.started_at,
        completed_at=None
    )

def _execute_matching_pipeline(db_session_factory, run_id: str, client_id: str,
                                 firm_id: str, account_ids: Optional[List[str]]):
    """Background task: sync data, run matching engine, generate package.
    Runs in a FastAPI BackgroundTask thread — uses its own DB session.
    """
    from app.db.base import SessionLocal
    from app.services.qbo_service import QBOService
    from app.services.xero_service import XeroService
    import threading

    # Use a thread-local session to avoid sharing connections across threads
    db = SessionLocal()
    run = None
    try:
        run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
        if not run:
            return

        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            return

        # Step 1: Sync bank transactions
        if client.platform.value == "qbo":
            pass  # QBO bank data comes from Plaid (already in DB)
        else:
            try:
                xero = XeroService()
                accounts = db.query(BankAccount).filter(BankAccount.client_id == client_id)
                if account_ids:
                    accounts = accounts.filter(BankAccount.id.in_(account_ids))
                for acct in accounts.all():
                    if acct.platform_account_id:
                        xero.sync_bank_transactions(
                            db, client, acct.platform_account_id,
                            run.period_start, run.period_end
                        )
            except Exception as e:
                logger.warning("xero_bank_sync_skipped", error=str(e))

        # Step 2: Sync GL transactions
        try:
            if client.platform.value == "qbo":
                qbo = QBOService()
                qbo.sync_gl_transactions(db, client, run.period_start, run.period_end)
            else:
                xero = XeroService()
                xero.sync_gl_transactions(db, client, run.period_start, run.period_end)
        except Exception as e:
            logger.warning("gl_sync_skipped", error=str(e))

        # Step 3: Run matching engine
        engine = MatchingEngine(db, client_id, firm_id)
        result = engine.run_matching(
            run_id=run_id,
            auto_threshold=float(client.auto_approve_threshold or 0.90),
            suggest_threshold=0.60,
        )

        # Step 4: Update run statistics and commit — single write, then release lock
        run.total_bank_txns = result.stats["total_bank"]
        run.total_gl_txns = result.stats["total_gl"]
        run.auto_matched_count = result.stats["auto_matched"]
        run.suggested_count = result.stats["suggested"]
        run.exception_count = result.stats["exceptions"]
        run.status = ReconciliationStatus.IN_REVIEW
        run.completed_at = datetime.utcnow()
        db.commit()

        logger.info("reconciliation_pipeline_complete", run_id=run_id, **result.stats)

    except Exception as e:
        logger.error("reconciliation_pipeline_failed", run_id=run_id, error=str(e))
        try:
            if run:
                run.status = ReconciliationStatus.PENDING
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()

@router.get("/package/{run_id}", response_model=ReconciliationPackage)
async def get_reconciliation_package(
    run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Retrieve the Ready-to-Review package for a reconciliation run."""
    run = db.query(ReconciliationRun).filter(
        ReconciliationRun.id == run_id,
        ReconciliationRun.firm_id == user.firm_id
    ).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    client = db.query(Client).filter(Client.id == run.client_id).first()

    # Auto-matched items
    auto_matched = []
    for match in run.matches.filter(MatchedPair.auto_matched == True):
        bank_txns = [{
            "id": str(b.id),
            "date": b.transaction_date,
            "amount": b.amount,
            "description": b.raw_description
        } for b in match.bank_txns]
        gl_txns = [{
            "id": str(g.id),
            "date": g.txn_date,
            "amount": g.amount,
            "description": g.description
        } for g in match.gl_txns]

        auto_matched.append({
            "match_id": str(match.id),
            "match_type": match.match_type.value,
            "confidence": float(match.confidence_score),
            "bank_transactions": bank_txns,
            "gl_transactions": gl_txns,
            "notes": match.composite_notes
        })

    # Suggested matches
    suggested = []
    for match in run.matches.filter(MatchedPair.auto_matched == False, 
                                     MatchedPair.is_reversed == False):
        bank_txns = [{
            "id": str(b.id),
            "date": b.transaction_date,
            "amount": b.amount,
            "description": b.raw_description
        } for b in match.bank_txns]
        gl_txns = [{
            "id": str(g.id),
            "date": g.txn_date,
            "amount": g.amount,
            "description": g.description
        } for g in match.gl_txns]

        suggested.append({
            "match_id": str(match.id),
            "match_type": match.match_type.value,
            "confidence": float(match.confidence_score),
            "bank_transactions": bank_txns,
            "gl_transactions": gl_txns,
            "notes": match.composite_notes
        })

    # Exceptions
    exceptions = []
    for exc in run.exceptions:
        exceptions.append({
            "exception_id": str(exc.id),
            "type": exc.exception_type.value,
            "severity": exc.severity,
            "description": exc.description,
            "suggested_resolution": exc.suggested_resolution,
            "bank_txn": {
                "id": str(exc.bank_txn.id),
                "date": exc.bank_txn.transaction_date,
                "amount": exc.bank_txn.amount,
                "description": exc.bank_txn.raw_description
            } if exc.bank_txn else None,
            "gl_txn": {
                "id": str(exc.gl_txn.id),
                "date": exc.gl_txn.txn_date,
                "amount": exc.gl_txn.amount,
                "description": exc.gl_txn.description
            } if exc.gl_txn else None,
            "resolved": exc.resolved_at is not None
        })

    # Balance statement
    bank_balance = db.query(func.sum(BankTransaction.amount)).filter(
        BankTransaction.client_id == run.client_id,
        BankTransaction.transaction_date >= run.period_start,
        BankTransaction.transaction_date <= run.period_end
    ).scalar() or Decimal("0")

    gl_balance = db.query(func.sum(GLTransaction.amount)).filter(
        GLTransaction.client_id == run.client_id,
        GLTransaction.txn_date >= run.period_start,
        GLTransaction.txn_date <= run.period_end
    ).scalar() or Decimal("0")

    balance_statement = {
        "bank_balance": float(bank_balance),
        "book_balance": float(gl_balance),
        "difference": float(bank_balance - gl_balance),
        "unmatched_bank": sum(1 for e in exceptions if e["type"] == "missing_gl_entry"),
        "unmatched_gl": sum(1 for e in exceptions if e["type"] == "missing_bank_entry")
    }

    return ReconciliationPackage(
        run_id=run_id,
        client_id=str(run.client_id),
        client_name=client.name,
        period_start=run.period_start,
        period_end=run.period_end,
        auto_matched=auto_matched,
        suggested_matches=suggested,
        exceptions=exceptions,
        balance_statement=balance_statement,
        can_approve=user.can_approve,
        requires_reviewer=not user.can_approve
    )

@router.post("/confirm-matches")
async def confirm_matches(
    req: BulkMatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Confirm or reject suggested matches (keyboard shortcuts Y/N)."""
    require_preparer(user)

    results = {"confirmed": 0, "rejected": 0, "errors": []}
    learning = ContinuousLearningPipeline(db)

    for conf in req.confirmations:
        match = db.query(MatchedPair).filter(
            MatchedPair.id == conf.match_id,
            MatchedPair.firm_id == user.firm_id
        ).first()
        if not match:
            results["errors"].append(f"Match {conf.match_id} not found")
            continue

        if conf.confirmed:
            # Upgrade to approved
            match.approved_by_user_id = user.id
            match.approved_at = datetime.utcnow()

            # Update linked transactions
            for b in match.bank_txns:
                b.status = TransactionStatus.MATCHED
            for g in match.gl_txns:
                g.status = TransactionStatus.MATCHED
                g.is_reconciled = True

            log_audit_event(db, str(user.firm_id), str(user.id),
                          "match_confirmed", "matched_pair", conf.match_id,
                          after_value={"status": "confirmed"},
                          ip_address=request.client.host if request else None)

            learning.record_feedback(conf.match_id, str(user.id), was_correct=True)
            results["confirmed"] += 1
        else:
            # Reject: unmatch and return to pool
            for b in match.bank_txns:
                b.status = TransactionStatus.UNMATCHED
                b.match_id = None
                b.confidence_score = None
            for g in match.gl_txns:
                g.status = TransactionStatus.UNMATCHED
                g.match_id = None
                g.confidence_score = None

            match.is_reversed = True
            match.reversed_at = datetime.utcnow()
            match.reversed_by_user_id = user.id

            log_audit_event(db, str(user.firm_id), str(user.id),
                          "match_rejected", "matched_pair", conf.match_id,
                          after_value={"status": "rejected"},
                          ip_address=request.client.host if request else None)

            learning.record_feedback(conf.match_id, str(user.id), was_correct=False, 
                                    correction_type="rejected")
            results["rejected"] += 1

    db.commit()
    return results

@router.post("/approve/{run_id}")
async def approve_reconciliation(
    run_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Final approval of reconciliation - generates certificate."""
    require_approver(user)

    run = db.query(ReconciliationRun).filter(
        ReconciliationRun.id == run_id,
        ReconciliationRun.firm_id == user.firm_id
    ).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if run.status == ReconciliationStatus.COMPLETE:
        raise HTTPException(status_code=400, detail="Already approved")

    # Verify all exceptions resolved (contact_client exceptions are allowed to be pending)
    unresolved = db.query(ExceptionItem).filter(
        ExceptionItem.run_id == run_id,
        ExceptionItem.resolved_at == None,
        ExceptionItem.client_query_sent == False  # client_query exceptions are OK pending
    ).count()
    if unresolved > 0:
        raise HTTPException(status_code=400, 
                          detail=f"{unresolved} exceptions must be resolved before approval")

    run.status = ReconciliationStatus.COMPLETE
    run.approved_by_user_id = user.id
    run.approved_at = datetime.utcnow()

    # Update client last reconciled
    client = db.query(Client).filter(Client.id == run.client_id).first()
    client.last_reconciled_at = datetime.utcnow()
    client.reconciliation_status = ReconciliationStatus.COMPLETE

    # Generate certificate (in production, generate PDF and upload to S3)
    run.certificate_pdf_url = f"/certificates/{run_id}.pdf"

    log_audit_event(db, str(user.firm_id), str(user.id),
                  "reconciliation_approved", "reconciliation_run", run_id,
                  after_value={"status": "complete", "approved_at": run.approved_at.isoformat()},
                  ip_address=request.client.host if request else None)

    db.commit()
    return {"status": "approved", "certificate_url": run.certificate_pdf_url}

@router.post("/resolve-exception")
async def resolve_exception(
    req: ExceptionResolutionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Resolve an exception item."""
    require_preparer(user)

    exc = db.query(ExceptionItem).filter(
        ExceptionItem.id == req.exception_id,
        ExceptionItem.firm_id == user.firm_id
    ).first()
    if not exc:
        raise HTTPException(status_code=404, detail="Exception not found")

    exc.resolved_by_user_id = user.id
    exc.resolved_at = datetime.utcnow()
    exc.resolution_notes = req.notes

    if req.resolution_type == "create_je" and req.journal_entry_data:
        # Post JE to QBO/Xero via writeback service
        try:
            from app.services.qbo_service import QBOService
            from app.services.xero_service import XeroService
            client = db.query(Client).filter(Client.id == exc.client_id).first()
            if client:
                lines = req.journal_entry_data.get("lines", [])
                memo = req.journal_entry_data.get("memo", req.notes or "Exception resolution")
                if client.platform.value == "qbo":
                    qbo = QBOService()
                    qbo.create_journal_entry(client, lines, memo)
                else:
                    xero = XeroService()
                    xero.create_manual_journal(client, lines, memo)
        except Exception as e:
            logger.error("exception_je_failed", exception_id=req.exception_id, error=str(e))
            # Don't block resolution even if JE posting fails
    elif req.resolution_type == "mark_reconciling":
        # Mark linked bank/GL transactions as reconciling items (outstanding check, deposit in transit)
        if exc.bank_txn_id:
            bank_txn = db.query(BankTransaction).filter(BankTransaction.id == exc.bank_txn_id).first()
            if bank_txn:
                bank_txn.status = TransactionStatus.APPROVED
        if exc.gl_txn_id:
            gl_txn = db.query(GLTransaction).filter(GLTransaction.id == exc.gl_txn_id).first()
            if gl_txn:
                gl_txn.status = TransactionStatus.APPROVED
                gl_txn.is_reconciled = True
    elif req.resolution_type == "contact_client":
        # Mark as client query sent
        exc.client_query_sent = True
        exc.resolved_at = None  # Not fully resolved until client responds
        exc.resolved_by_user_id = None

    log_audit_event(db, str(user.firm_id), str(user.id),
                  "exception_resolved", "exception_item", req.exception_id,
                  after_value={"resolution_type": req.resolution_type},
                  ip_address=request.client.host if request else None)

    db.commit()
    return {"status": "resolved"}

@router.get("/dashboard", response_model=DashboardSummary)
async def get_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Firm-level dashboard summary."""
    firm_id = str(user.firm_id)

    total_clients = db.query(Client).filter(Client.firm_id == firm_id).count()
    pending = db.query(ReconciliationRun).filter(
        ReconciliationRun.firm_id == firm_id,
        ReconciliationRun.status == ReconciliationStatus.PENDING
    ).count()
    in_review = db.query(ReconciliationRun).filter(
        ReconciliationRun.firm_id == firm_id,
        ReconciliationRun.status == ReconciliationStatus.IN_REVIEW
    ).count()
    completed_today = db.query(ReconciliationRun).filter(
        ReconciliationRun.firm_id == firm_id,
        ReconciliationRun.status == ReconciliationStatus.COMPLETE,
        ReconciliationRun.approved_at >= datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    ).count()
    total_exceptions = db.query(ExceptionItem).filter(
        ExceptionItem.firm_id == firm_id,
        ExceptionItem.resolved_at == None
    ).count()

    # Calculate hours saved (3 min saved per AI-matched transaction)
    total_matched = db.query(MatchedPair).filter(
        MatchedPair.firm_id == firm_id,
        MatchedPair.created_at >= datetime.utcnow() - timedelta(days=30)
    ).count()
    hours_saved = round(total_matched * 0.05, 1)  # ~3 min each

    return DashboardSummary(
        firm_id=firm_id,
        total_clients=total_clients,
        pending_reconciliations=pending,
        in_review_count=in_review,
        completed_today=completed_today,
        total_exceptions=total_exceptions,
        hours_saved_this_month=hours_saved
    )

@router.get("/clients", response_model=List[ClientReconciliationCard])
async def get_client_cards(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """List all clients with current reconciliation status."""
    clients = db.query(Client).filter(Client.firm_id == user.firm_id).all()

    cards = []
    for client in clients:
        latest_run = db.query(ReconciliationRun).filter(
            ReconciliationRun.client_id == client.id
        ).order_by(ReconciliationRun.started_at.desc()).first()

        exc_count = 0
        match_rate = 0.0
        if latest_run:
            total = latest_run.total_bank_txns + latest_run.total_gl_txns
            if total > 0:
                match_rate = (latest_run.auto_matched_count / total) * 100
            exc_count = latest_run.exception_count

        accounts = db.query(BankAccount).filter(BankAccount.client_id == client.id).all()

        cards.append(ClientReconciliationCard(
            client_id=str(client.id),
            client_name=client.name,
            status=client.reconciliation_status,
            last_reconciled=client.last_reconciled_at,
            exception_count=exc_count,
            match_rate=round(match_rate, 1),
            account_names=[a.name for a in accounts]
        ))

    return cards


@router.get("/status/{run_id}", response_model=ReconciliationStatusResponse)
async def get_run_status(
    run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Poll the status of a reconciliation run (used by frontend while pending)."""
    run = db.query(ReconciliationRun).filter(
        ReconciliationRun.id == run_id,
        ReconciliationRun.firm_id == user.firm_id,
    ).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    return ReconciliationStatusResponse(
        run_id=str(run.id),
        client_id=str(run.client_id),
        status=run.status,
        total_bank_txns=run.total_bank_txns or 0,
        total_gl_txns=run.total_gl_txns or 0,
        auto_matched_count=run.auto_matched_count or 0,
        suggested_count=run.suggested_count or 0,
        exception_count=run.exception_count or 0,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.get("/flux/{client_id}")
async def get_flux_analysis(
    client_id: str,
    year: int = None,
    month: int = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Month-over-Month variance (flux) analysis for a client's GL accounts.
    Returns accounts with significant balance changes and AI-generated explanations.
    """
    client = db.query(Client).filter(
        Client.id == client_id,
        Client.firm_id == user.firm_id,
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    from app.services.ai.flux_analyzer import FluxAnalyzer
    from datetime import timezone

    now = datetime.utcnow()
    target_year = year or now.year
    target_month = month or now.month
    period_start = datetime(target_year, target_month, 1, tzinfo=timezone.utc)

    result = FluxAnalyzer.analyze_mom_variance(db, client_id, period_start)
    return result


@router.post("/enrich/{client_id}")
async def enrich_transactions(
    client_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Trigger AI enrichment (Level 4) for all unmatched bank transactions of a client.
    Runs in the background and improves match rates on the next reconciliation run.
    """
    require_preparer(user)

    client = db.query(Client).filter(
        Client.id == client_id,
        Client.firm_id == user.firm_id,
    ).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    unmatched = db.query(BankTransaction).filter(
        BankTransaction.client_id == client_id,
        BankTransaction.status == TransactionStatus.UNMATCHED,
        BankTransaction.cleaned_description == None,
    ).limit(500).all()

    if not unmatched:
        return {"message": "No unmatched transactions to enrich", "count": 0}

    txn_ids = [str(t.id) for t in unmatched]

    # Try Celery first, fall back to background task
    try:
        from app.tasks.reconciliation import enrich_unmatched_transactions
        enrich_unmatched_transactions.delay(txn_ids, client_id, "manual")
        return {"message": "Enrichment queued via Celery", "count": len(txn_ids)}
    except Exception:
        from app.tasks.reconciliation import enrich_unmatched_transactions as _enrich
        background_tasks.add_task(_enrich_sync, txn_ids, client_id)
        return {"message": "Enrichment queued", "count": len(txn_ids)}


def _enrich_sync(txn_ids: list, client_id: str):
    """Synchronous enrichment fallback for when Celery is not running."""
    from app.db.base import SessionLocal
    from app.services.ai.enrichment_service import EnrichmentService
    from app.db.models import BankTransaction
    from datetime import datetime

    db = SessionLocal()
    try:
        service = EnrichmentService()
        txns = db.query(BankTransaction).filter(BankTransaction.id.in_(txn_ids)).all()
        for txn in txns:
            try:
                enrichment = service.enrich_description(txn.raw_description)
                if enrichment:
                    txn.cleaned_description = enrichment.get("cleaned_description")
                    txn.merchant_name = enrichment.get("merchant_name")
                    txn.metadata_json = {
                        **(txn.metadata_json or {}),
                        "ai_enrichment": enrichment,
                        "enriched_at": datetime.utcnow().isoformat(),
                    }
            except Exception:
                continue
        db.commit()
    finally:
        db.close()


@router.get("/audit-log")
async def get_audit_log(
    limit: int = 50,
    offset: int = 0,
    entity_type: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return the immutable audit log for the firm (SOX compliance)."""
    try:
        q = db.query(AuditLog).filter(AuditLog.firm_id == user.firm_id)
        if entity_type:
            q = q.filter(AuditLog.entity_type == entity_type)
        logs = q.order_by(AuditLog.timestamp.desc()).offset(offset).limit(min(limit, 200)).all()
        return [
            {
                "id": str(log.id),
                "action": log.action,
                "entity_type": log.entity_type,
                "entity_id": log.entity_id,
                "user_id": str(log.user_id) if log.user_id else None,
                "timestamp": log.timestamp,
                "ip_address": log.ip_address,
                "before_value": log.before_value,
                "after_value": log.after_value,
            }
            for log in logs
        ]
    except Exception as e:
        logger.error("audit_log_query_failed", error=str(e))
        return []
