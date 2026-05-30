from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Dict, List, Any
import structlog
from datetime import datetime, timedelta
import calendar

from app.db.models import GLTransaction, Client, TransactionStatus

logger = structlog.get_logger()

class FluxAnalyzer:
    """
    Analyzes Month-over-Month (MoM) balance changes for a client's GL accounts
    and generates automated variance explanations using rule-based/AI heuristics.
    """

    @staticmethod
    def analyze_mom_variance(db: Session, client_id: str, current_month_start: datetime) -> Dict[str, Any]:
        
        # Calculate previous month boundaries
        prev_month_end = current_month_start - timedelta(days=1)
        prev_month_start = datetime(prev_month_end.year, prev_month_end.month, 1, tzinfo=current_month_start.tzinfo)
        
        # Calculate current month end
        _, last_day = calendar.monthrange(current_month_start.year, current_month_start.month)
        current_month_end = datetime(current_month_start.year, current_month_start.month, last_day, 23, 59, 59, tzinfo=current_month_start.tzinfo)

        # 1. Aggregate Current Month Balances by Account
        curr_balances = db.query(
            GLTransaction.chart_account_id,
            GLTransaction.chart_account_name,
            func.sum(GLTransaction.amount).label("total")
        ).filter(
            GLTransaction.client_id == client_id,
            GLTransaction.txn_date >= current_month_start,
            GLTransaction.txn_date <= current_month_end
        ).group_by(GLTransaction.chart_account_id, GLTransaction.chart_account_name).all()

        # 2. Aggregate Previous Month Balances by Account
        prev_balances = db.query(
            GLTransaction.chart_account_id,
            func.sum(GLTransaction.amount).label("total")
        ).filter(
            GLTransaction.client_id == client_id,
            GLTransaction.txn_date >= prev_month_start,
            GLTransaction.txn_date <= prev_month_end
        ).group_by(GLTransaction.chart_account_id).all()

        prev_map = {row.chart_account_id: float(row.total or 0) for row in prev_balances}
        
        variances = []
        for row in curr_balances:
            curr_val = float(row.total or 0)
            prev_val = prev_map.get(row.chart_account_id, 0.0)
            variance_amt = curr_val - prev_val
            
            # Only care about significant variances (e.g., > 10% or > $1000)
            if abs(variance_amt) > 1000 or (prev_val != 0 and abs(variance_amt / prev_val) > 0.1):
                explanation = FluxAnalyzer._generate_explanation(db, client_id, row.chart_account_id, current_month_start, current_month_end, variance_amt)
                
                variances.append({
                    "account_id": row.chart_account_id,
                    "account_name": row.chart_account_name,
                    "current_balance": curr_val,
                    "previous_balance": prev_val,
                    "variance_amount": variance_amt,
                    "variance_pct": (variance_amt / prev_val * 100) if prev_val != 0 else 100,
                    "explanation": explanation
                })

        return {
            "period": f"{current_month_start.strftime('%B %Y')}",
            "variances": sorted(variances, key=lambda x: abs(x["variance_amount"]), reverse=True)
        }

    @staticmethod
    def _generate_explanation(db: Session, client_id: str, account_id: str, start: datetime, end: datetime, variance: float) -> str:
        """
        Looks for the biggest drivers of the variance in the current month.
        """
        # Find the largest transactions in this account for the current month
        top_txns = db.query(GLTransaction).filter(
            GLTransaction.client_id == client_id,
            GLTransaction.chart_account_id == account_id,
            GLTransaction.txn_date >= start,
            GLTransaction.txn_date <= end
        ).order_by(func.abs(GLTransaction.amount).desc()).limit(2).all()

        if not top_txns:
            return "Variance is driven by aggregate small transactions."

        drivers = []
        for txn in top_txns:
            amount_str = f"${abs(txn.amount):,.2f}"
            drivers.append(f"'{txn.description or txn.vendor_name or txn.platform_type}' ({amount_str})")

        driver_text = " and ".join(drivers)
        direction = "increased" if variance > 0 else "decreased"
        
        return f"Balance {direction} by ${abs(variance):,.2f} primarily driven by {driver_text}."
