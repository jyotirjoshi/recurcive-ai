"""
QuickBooks Online Integration Service
Uses Hybrid Model: Plaid for bank feeds, QBO API for GL transactions.
Handles OAuth, token refresh, and GL data extraction.
"""
import httpx
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Dict, Optional, Any
from sqlalchemy.orm import Session
import structlog
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type

from app.core.config import settings
from app.db.models import Client, GLTransaction, TransactionStatus

logger = structlog.get_logger()

# Graceful import — intuitlib only needed when QBO OAuth is configured
try:
    from intuitlib.client import AuthClient
    from intuitlib.enums import Scopes
    _intuitlib_available = True
except ImportError:
    _intuitlib_available = False
    logger.warning("intuitlib_not_installed",
                   note="QBO OAuth disabled. pip install intuit-oauth to enable.")


class QBOService:
    BASE_URL_SANDBOX    = "https://sandbox-quickbooks.api.intuit.com"
    BASE_URL_PRODUCTION = "https://quickbooks.api.intuit.com"

    def __init__(self):
        env = settings.QBO_ENV.lower()
        self.BASE_URL = self.BASE_URL_PRODUCTION if env == "production" else self.BASE_URL_SANDBOX

        if _intuitlib_available:
            self.auth_client = AuthClient(
                client_id=settings.QBO_CLIENT_ID,
                client_secret=settings.QBO_CLIENT_SECRET,
                environment=settings.QBO_ENV,
                redirect_uri=settings.QBO_REDIRECT_URI,
            )
        else:
            self.auth_client = None

    def get_auth_url(self, state: str) -> str:
        """Generate OAuth URL for QBO connection."""
        if not self.auth_client:
            raise RuntimeError("intuitlib not installed — run: pip install intuit-oauth")
        return self.auth_client.get_authorization_url([Scopes.ACCOUNTING])

    def exchange_code(self, code: str, realm_id: str) -> Dict[str, str]:
        """Exchange OAuth code for tokens."""
        if not self.auth_client:
            raise RuntimeError("intuitlib not installed")
        self.auth_client.get_bearer_token(code, realm_id=realm_id)
        return {
            "access_token": self.auth_client.access_token,
            "refresh_token": self.auth_client.refresh_token,
            "expires_in": self.auth_client.expires_in,
            "realm_id": realm_id,
        }

    def refresh_token(self, refresh_token_str: str) -> Dict[str, str]:
        """Refresh expired access token."""
        if not self.auth_client:
            raise RuntimeError("intuitlib not installed")
        self.auth_client.refresh(refresh_token=refresh_token_str)
        return {
            "access_token": self.auth_client.access_token,
            "refresh_token": self.auth_client.refresh_token,
            "expires_in": self.auth_client.expires_in,
        }

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    def _api_request(self, client: Client, endpoint: str,
                     params: Dict = None, method: str = "GET",
                     data: Dict = None) -> Dict:
        """Make authenticated request to QBO API with exponential backoff."""
        if not client.platform_access_token:
            raise ValueError("No QBO access token available")

        # Auto-refresh token if expiring within 5 minutes
        if (client.token_expires_at and
                client.token_expires_at < datetime.utcnow() + timedelta(minutes=5)):
            tokens = self.refresh_token(client.platform_refresh_token)
            client.platform_access_token = tokens["access_token"]
            client.platform_refresh_token = tokens["refresh_token"]
            client.token_expires_at = datetime.utcnow() + timedelta(seconds=tokens["expires_in"])

        url = f"{self.BASE_URL}/v3/company/{client.platform_org_id}/{endpoint}"
        headers = {
            "Authorization": f"Bearer {client.platform_access_token}",
            "Accept": "application/json",
        }

        with httpx.Client() as http:
            if method == "GET":
                response = http.get(url, headers=headers, params=params, timeout=30.0)
            elif method == "POST":
                response = http.post(url, headers=headers, json=data, timeout=30.0)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
            response.raise_for_status()
            return response.json()

    def sync_gl_transactions(self, db: Session, client: Client,
                             start_date: datetime, end_date: datetime) -> List[GLTransaction]:
        """Fetch GL transactions from QBO (Purchases, Deposits, Journal Entries)."""
        transactions = []
        start_str = start_date.strftime("%Y-%m-%d")
        end_str   = end_date.strftime("%Y-%m-%d")

        # Purchases (expenses/bills)
        try:
            query = f"SELECT * FROM Purchase WHERE TxnDate >= '{start_str}' AND TxnDate <= '{end_str}'"
            data = self._api_request(client, "query", {"query": query})
            for item in data.get("QueryResponse", {}).get("Purchase", []):
                txn = self._parse_qbo_purchase(client, item)
                db.add(txn)
                transactions.append(txn)
        except Exception as e:
            logger.error("qbo_purchase_sync_failed", error=str(e), client_id=str(client.id))

        # Deposits
        try:
            query = f"SELECT * FROM Deposit WHERE TxnDate >= '{start_str}' AND TxnDate <= '{end_str}'"
            data = self._api_request(client, "query", {"query": query})
            for item in data.get("QueryResponse", {}).get("Deposit", []):
                txn = self._parse_qbo_deposit(client, item)
                db.add(txn)
                transactions.append(txn)
        except Exception as e:
            logger.error("qbo_deposit_sync_failed", error=str(e), client_id=str(client.id))

        # Journal Entries
        try:
            query = f"SELECT * FROM JournalEntry WHERE TxnDate >= '{start_str}' AND TxnDate <= '{end_str}'"
            data = self._api_request(client, "query", {"query": query})
            for item in data.get("QueryResponse", {}).get("JournalEntry", []):
                txn = self._parse_qbo_journal_entry(client, item)
                db.add(txn)
                transactions.append(txn)
        except Exception as e:
            logger.error("qbo_je_sync_failed", error=str(e), client_id=str(client.id))

        db.commit()
        logger.info("qbo_gl_synced", client_id=str(client.id), count=len(transactions))
        return transactions

    def _parse_qbo_purchase(self, client: Client, item: Dict) -> GLTransaction:
        amount = Decimal(str(item.get("TotalAmt", 0)))
        if item.get("PaymentType") == "CreditCard":
            amount = -amount
        vendor = item.get("EntityRef", {}).get("name", "") if item.get("EntityRef") else ""
        return GLTransaction(
            firm_id=client.firm_id,
            client_id=client.id,
            platform_txn_id=item["Id"],
            platform_type="expense" if item.get("PaymentType") != "Check" else "check",
            txn_date=datetime.strptime(item["TxnDate"], "%Y-%m-%d"),
            amount=amount,
            currency="USD",
            description=item.get("PrivateNote", "") or item.get("Memo", ""),
            vendor_name=vendor,
            doc_number=item.get("DocNumber", ""),
            reference=item.get("PaymentRefNum", ""),
            chart_account_id=item.get("AccountRef", {}).get("value", ""),
            chart_account_name=item.get("AccountRef", {}).get("name", ""),
            status=TransactionStatus.UNMATCHED,
            metadata_json={
                "qbo_entity": "Purchase",
                "payment_type": item.get("PaymentType"),
            },
        )

    def _parse_qbo_deposit(self, client: Client, item: Dict) -> GLTransaction:
        amount = Decimal(str(item.get("TotalAmt", 0)))
        customer = item.get("EntityRef", {}).get("name", "") if item.get("EntityRef") else ""
        return GLTransaction(
            firm_id=client.firm_id,
            client_id=client.id,
            platform_txn_id=item["Id"],
            platform_type="deposit",
            txn_date=datetime.strptime(item["TxnDate"], "%Y-%m-%d"),
            amount=amount,
            currency="USD",
            description=item.get("PrivateNote", "") or item.get("Memo", ""),
            customer_name=customer,
            doc_number=item.get("DocNumber", ""),
            chart_account_id=item.get("AccountRef", {}).get("value", ""),
            chart_account_name=item.get("AccountRef", {}).get("name", ""),
            status=TransactionStatus.UNMATCHED,
            metadata_json={"qbo_entity": "Deposit"},
        )

    def _parse_qbo_journal_entry(self, client: Client, item: Dict) -> GLTransaction:
        lines = item.get("Line", [])
        cash_line = None
        for line in lines:
            account = line.get("AccountRef", {}).get("name", "").lower()
            if any(k in account for k in ("cash", "checking", "bank")):
                cash_line = line
                break
        if not cash_line:
            cash_line = lines[0] if lines else {}

        amount = Decimal(str(cash_line.get("Amount", 0)))
        if cash_line.get("JournalEntryLineDetail", {}).get("PostingType") == "Credit":
            amount = -amount

        return GLTransaction(
            firm_id=client.firm_id,
            client_id=client.id,
            platform_txn_id=item["Id"],
            platform_type="journal_entry",
            txn_date=datetime.strptime(item["TxnDate"], "%Y-%m-%d"),
            amount=amount,
            currency="USD",
            description=item.get("PrivateNote", "") or "Journal Entry",
            doc_number=item.get("DocNumber", ""),
            chart_account_id=cash_line.get("AccountRef", {}).get("value", ""),
            chart_account_name=cash_line.get("AccountRef", {}).get("name", ""),
            status=TransactionStatus.UNMATCHED,
            metadata_json={"qbo_entity": "JournalEntry", "line_count": len(lines)},
        )

    def create_journal_entry(self, client: Client, lines: List[Dict],
                             memo: str = "") -> Dict:
        """Post a Journal Entry to QBO."""
        qbo_lines = []
        for i, line in enumerate(lines):
            qbo_lines.append({
                "Id": str(i),
                "Description": line.get("description", memo),
                "Amount": abs(float(line["amount"])),
                "DetailType": "JournalEntryLineDetail",
                "JournalEntryLineDetail": {
                    "PostingType": line["posting_type"],
                    "AccountRef": {"value": line["account_id"]},
                },
            })
        payload = {"Line": qbo_lines, "PrivateNote": memo}
        try:
            response = self._api_request(client, "journalentry", method="POST", data=payload)
            je = response.get("JournalEntry", {})
            logger.info("qbo_je_created", client_id=str(client.id), je_id=je.get("Id"))
            return je
        except Exception as e:
            logger.error("qbo_je_creation_failed", error=str(e), client_id=str(client.id))
            raise
