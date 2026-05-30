from typing import List, Dict, Any, Optional
from datetime import datetime
from decimal import Decimal
import numpy as np
import structlog
from app.db.models import BankTransaction, AlertRule, Client

try:
    from sklearn.ensemble import IsolationForest
except ImportError:
    pass

logger = structlog.get_logger()

class AnomalyDetector:
    """
    Scans new bank transactions in real-time and detects anomalies
    using statistical ML (Isolation Forest) on transaction embeddings
    (amount, day of week, day of month, etc.) instead of hardcoded rules.
    """

    @staticmethod
    def detect_anomalies(client_id: str, new_transactions: List[BankTransaction], rules: List[AlertRule], historical_transactions: List[BankTransaction] = None) -> List[Dict[str, Any]]:
        alerts = []
        if not new_transactions:
            return alerts

        # Use rules mapping for notification preferences
        rule_map = {rule.alert_type: rule for rule in rules if rule.is_active}
        default_rule_id = str(rules[0].id) if rules else None

        # Build training data from historical + new (if historical provided)
        # Features: [amount, day_of_week, day_of_month, is_weekend, round_dollar_flag]
        def extract_features(tx: BankTransaction) -> List[float]:
            amt = float(tx.amount)
            dt = tx.transaction_date
            is_weekend = 1.0 if dt.weekday() >= 5 else 0.0
            is_round = 1.0 if (abs(amt) >= 1000 and abs(amt) % 100 == 0) else 0.0
            return [amt, float(dt.weekday()), float(dt.day), is_weekend, is_round]

        try:
            # Prepare ML Dataset
            all_txns = (historical_transactions or []) + new_transactions
            if len(all_txns) < 10:
                # Fallback to simple heuristics if not enough data to fit a model
                return AnomalyDetector._fallback_heuristic(new_transactions, rule_map)

            X_train = np.array([extract_features(tx) for tx in all_txns])
            
            # Train Isolation Forest
            # contamination defines the proportion of outliers in the data set
            clf = IsolationForest(contamination=0.05, random_state=42)
            clf.fit(X_train)

            # Predict on new transactions
            X_new = np.array([extract_features(tx) for tx in new_transactions])
            predictions = clf.predict(X_new)  # -1 for outliers, 1 for inliers
            scores = clf.decision_function(X_new)  # lower means more abnormal

            for i, txn in enumerate(new_transactions):
                if predictions[i] == -1:
                    # Flagged as anomaly
                    score_val = float(scores[i])
                    alerts.append({
                        "type": "statistical_anomaly",
                        "transaction_id": str(txn.id),
                        "description": f"Statistical anomaly detected for {txn.raw_description} (${txn.amount}). Confidence score: {score_val:.2f}",
                        "rule_id": default_rule_id,
                        "amount": float(txn.amount)
                    })
                    
        except Exception as e:
            logger.error("ml_anomaly_detection_failed", error=str(e), client_id=client_id)
            return AnomalyDetector._fallback_heuristic(new_transactions, rule_map)

        return alerts

    @staticmethod
    def _fallback_heuristic(new_transactions: List[BankTransaction], rule_map: Dict) -> List[Dict]:
        alerts = []
        for txn in new_transactions:
            if txn.transaction_date.weekday() >= 5 and "weekend_transaction" in rule_map:
                alerts.append({
                    "type": "weekend_transaction",
                    "transaction_id": str(txn.id),
                    "description": f"Transaction {txn.raw_description} occurred on a weekend.",
                    "rule_id": str(rule_map["weekend_transaction"].id),
                    "amount": float(txn.amount)
                })
            elif "high_amount" in rule_map and rule_map["high_amount"].threshold_value is not None:
                if abs(txn.amount) >= rule_map["high_amount"].threshold_value:
                    alerts.append({
                        "type": "high_amount",
                        "transaction_id": str(txn.id),
                        "description": f"Transaction {txn.raw_description} of {txn.amount} exceeds high amount threshold.",
                        "rule_id": str(rule_map["high_amount"].id),
                        "amount": float(txn.amount)
                    })
        return alerts

    @staticmethod
    def dispatch_email_alerts(alerts: List[Dict[str, Any]], rules: List[AlertRule]):
        if not alerts:
            return
            
        rule_map = {str(rule.id): rule for rule in rules}
        
        for alert in alerts:
            rule = rule_map.get(alert.get("rule_id"))
            if rule and rule.notify_email:
                logger.info(
                    "dispatch_email_alert",
                    to_email=rule.notify_email,
                    subject=f"ReconcileAI ML Alert: {alert['type']}",
                    body=alert["description"]
                )
                print(f"📧 [ML ALERT DISPATCHED] To: {rule.notify_email} | Subject: {alert['type']} | {alert['description']}")
