from celery import shared_task
from app.db.base import SessionLocal
import structlog

logger = structlog.get_logger()

@shared_task
def retrain_client_model(client_id: str):
    """Weekly retraining of client-specific matching model."""
    db = SessionLocal()
    try:
        from app.services.matching_engine import ContinuousLearningPipeline
        pipeline = ContinuousLearningPipeline(db)
        patterns = pipeline.detect_recurring_patterns(client_id, months_of_history=6)

        logger.info("model_retrained", client_id=client_id, patterns_found=len(patterns))
        return {"patterns": len(patterns)}
    finally:
        db.close()

@shared_task
def detect_anomalies(run_id: str):
    """Fraud detection: flag unusual patterns in reconciliation run."""
    db = SessionLocal()
    try:
        from app.db.models import BankTransaction, ReconciliationRun, AlertRule, TransactionStatus
        from app.services.ai.anomaly_detector import AnomalyDetector

        run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
        if not run:
            return {"error": "Run not found"}

        # Fetch all bank transactions for this run's period
        new_txns = db.query(BankTransaction).filter(
            BankTransaction.client_id == run.client_id,
            BankTransaction.transaction_date >= run.period_start,
            BankTransaction.transaction_date <= run.period_end,
        ).all()

        if not new_txns:
            return {"anomalies_found": 0}

        # Fetch historical transactions for ML baseline (last 90 days before period)
        from datetime import timedelta
        historical_txns = db.query(BankTransaction).filter(
            BankTransaction.client_id == run.client_id,
            BankTransaction.transaction_date >= run.period_start - timedelta(days=90),
            BankTransaction.transaction_date < run.period_start,
        ).all()

        # Fetch alert rules for this client/firm
        rules = db.query(AlertRule).filter(
            AlertRule.client_id == run.client_id,
            AlertRule.is_active == True
        ).all()
        if not rules:
            rules = db.query(AlertRule).filter(
                AlertRule.firm_id == run.firm_id,
                AlertRule.client_id == None,
                AlertRule.is_active == True
            ).all()

        if not rules:
            default_rule = AlertRule(
                firm_id=run.firm_id,
                client_id=run.client_id,
                alert_type="statistical_anomaly",
                is_active=True,
            )
            db.add(default_rule)
            db.flush()
            rules = [default_rule]

        alerts = AnomalyDetector.detect_anomalies(
            str(run.client_id), new_txns, rules, historical_txns
        )

        if alerts:
            AnomalyDetector.dispatch_email_alerts(alerts, rules)

        logger.info("anomaly_scan_complete", run_id=run_id, anomalies_found=len(alerts))
        return {"anomalies_found": len(alerts), "alerts": alerts}
    except Exception as e:
        logger.error("anomaly_detection_failed", run_id=run_id, error=str(e))
        return {"error": str(e)}
    finally:
        db.close()


@shared_task
def retrain_all_client_models():
    """Beat-scheduled task: retrain models for all active clients weekly."""
    db = SessionLocal()
    try:
        from app.db.models import Client
        clients = db.query(Client).filter(Client.is_active == True).all()
        for client in clients:
            retrain_client_model.delay(str(client.id))
        logger.info("all_models_retrain_queued", count=len(clients))
        return {"queued": len(clients)}
    finally:
        db.close()
