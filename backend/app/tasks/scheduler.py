import asyncio
import structlog
from datetime import datetime, timedelta
from typing import List
from sqlalchemy.orm import Session

from app.db.base import SessionLocal
from app.db.models import Client, AlertRule, BankTransaction, TransactionStatus
from app.services.ai.anomaly_detector import AnomalyDetector
from app.services.matching_engine import MatchingEngine

logger = structlog.get_logger()

class BackgroundReconciliationScheduler:
    """
    Manages continuous micro-reconciliations and anomaly detection loops.
    In a real production environment, this would run on Celery + Redis,
    but we use Python's asyncio for a lightweight local setup.
    """
    
    def __init__(self, interval_hours: int = 4):
        self.interval_hours = interval_hours
        self.is_running = False
        self._task = None

    async def start(self):
        if self.is_running:
            return
        self.is_running = True
        logger.info("scheduler_started", interval_hours=self.interval_hours)
        self._task = asyncio.create_task(self._loop())

    async def stop(self):
        self.is_running = False
        if self._task:
            self._task.cancel()
        logger.info("scheduler_stopped")

    async def _loop(self):
        while self.is_running:
            try:
                await self._run_micro_reconciliations()
            except Exception as e:
                logger.error("scheduler_loop_error", error=str(e))
            
            # Sleep until next interval
            await asyncio.sleep(self.interval_hours * 3600)

    async def _run_micro_reconciliations(self):
        """Runs the continuous reconciliation and anomaly detection pipeline."""
        db: Session = SessionLocal()
        try:
            # 1. Fetch active clients
            clients = db.query(Client).filter(Client.reconciliation_status != "complete").all()
            
            for client in clients:
                logger.info("running_micro_reconciliation", client_id=str(client.id))
                
                # 2. Fetch new un-monitored transactions
                new_txns = db.query(BankTransaction).filter(
                    BankTransaction.client_id == client.id,
                    BankTransaction.status == TransactionStatus.UNMATCHED,
                ).limit(100).all()
                
                # 3. Anomaly Detection
                rules = db.query(AlertRule).filter(AlertRule.client_id == client.id, AlertRule.is_active == True).all()
                if not rules:
                    rules = db.query(AlertRule).filter(AlertRule.firm_id == client.firm_id, AlertRule.client_id == None, AlertRule.is_active == True).all()

                if rules and new_txns:
                    alerts = AnomalyDetector.detect_anomalies(str(client.id), new_txns, rules)
                    AnomalyDetector.dispatch_email_alerts(alerts, rules)

                logger.info("matching_engine_incremental_run", client_id=str(client.id), txns_scanned=len(new_txns))
                
        finally:
            db.close()

# Singleton instance — NOT started on import; main.py calls scheduler.start() conditionally
scheduler = BackgroundReconciliationScheduler(interval_hours=4)
