from celery import shared_task
from sqlalchemy.orm import Session
from app.db.base import SessionLocal
from datetime import datetime, timedelta
import structlog

logger = structlog.get_logger()

@shared_task
def generate_weekly_firm_report(firm_id: str):
    """Generate weekly reconciliation metrics report."""
    db = SessionLocal()
    try:
        from app.db.models import ReconciliationRun, Client

        week_ago = datetime.utcnow() - timedelta(days=7)
        runs = db.query(ReconciliationRun).filter(
            ReconciliationRun.firm_id == firm_id,
            ReconciliationRun.completed_at >= week_ago
        ).all()

        total_matched = sum(r.auto_matched_count for r in runs)
        total_exceptions = sum(r.exception_count for r in runs)

        report = {
            "firm_id": firm_id,
            "period": f"{week_ago.date()} to {datetime.utcnow().date()}",
            "reconciliations_completed": len(runs),
            "total_auto_matched": total_matched,
            "total_exceptions": total_exceptions,
            "avg_match_rate": (total_matched / max(total_matched + total_exceptions, 1)) * 100
        }

        logger.info("weekly_report_generated", firm_id=firm_id, report=report)
        return report
    finally:
        db.close()

@shared_task
def generate_monthly_billing_report(firm_id: str):
    """Calculate billable metrics for firm invoicing."""
    db = SessionLocal()
    try:
        from app.db.models import Client, ReconciliationRun

        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0)
        clients = db.query(Client).filter(Client.firm_id == firm_id).all()

        billing_data = []
        for client in clients:
            runs = db.query(ReconciliationRun).filter(
                ReconciliationRun.client_id == client.id,
                ReconciliationRun.completed_at >= month_start
            ).count()

            billing_data.append({
                "client_id": str(client.id),
                "client_name": client.name,
                "reconciliations_completed": runs,
                "billable": runs > 0
            })

        return billing_data
    finally:
        db.close()


@shared_task
def generate_all_firm_reports():
    """Beat-scheduled task: generate weekly reports for all active firms."""
    db = SessionLocal()
    try:
        from app.db.models import Firm
        firms = db.query(Firm).filter(Firm.is_active == True).all()
        for firm in firms:
            generate_weekly_firm_report.delay(str(firm.id))
        logger.info("all_firm_reports_queued", count=len(firms))
        return {"queued": len(firms)}
    finally:
        db.close()
