"""
Xero Integration Service
Uses native BankTransactions API for bank feeds and Accounting API for GL.
"""
import httpx
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
import structlog
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type

from app.core.config import settings
from app.db.models import Client, GLTransaction, BankTransaction, TransactionStatus

logger = structlog.get_logger()

class XeroService:
    BASE_URL = "https://api.xero.com/api.xro/2.0"
    IDENTITY_URL = "https://api.xero.com/connections"

    def __init__(self):
        self.client_id = settings.XERO_CLIENT_ID
        self.client_secret = settings.XERO_CLIENT_SECRET

    def refresh_token(self, refresh_token: str) -> Dict:
        """Refresh Xero access token."""
        with httpx.Client() as client:
            response = client.post(
                "https://identity.xero.com/connect/token",
                data={
                    "grant_type": "refresh_token",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": refresh_token
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            response.raise_for_status()
            data = response.json()
            return {
                "access_token": data["access_token"],
                "refresh_token": data.get("refresh_token", refresh_token),
                "expires_in": data["expires_in"]
            }

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    def _api_request(self, client: Client, endpoint: str, params: Dict = None, method: str = "GET", data: Dict = None) -> Dict:
        """Make authenticated request to Xero API with exponential backoff retries."""
        if not client.platform_access_token:
            raise ValueError("No Xero access token available")

        # Refresh if expiring soon
        if client.token_expires_at and client.token_expires_at < datetime.utcnow() + timedelta(minutes=5):
            tokens = self.refresh_token(client.platform_refresh_token)
            client.platform_access_token = tokens["access_token"]
            client.platform_refresh_token = tokens["refresh_token"]
            client.token_expires_at = datetime.utcnow() + timedelta(seconds=tokens["expires_in"])

        url = f"{self.BASE_URL}/{endpoint}"
        headers = {
            "Authorization": f"Bearer {client.platform_access_token}",
            "Xero-tenant-id": client.platform_org_id,
            "Accept": "application/json"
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

    def sync_bank_transactions(self, db: Session, client: Client, 
                             account_id: str, start_date: datetime, 
                             end_date: datetime) -> List[BankTransaction]:
        """Fetch bank transactions from Xero BankTransactions endpoint."""

        # Xero uses BankTransactions endpoint for statement lines
        params = {
            "BankAccountID": account_id,
            "DateFrom": start_date.strftime("%Y-%m-%d"),
            "DateTo": end_date.strftime("%Y-%m-%d"),
            "Status": "UNRECONCILED"  # Only get unreconciled items
        }

        data = self._api_request(client, "BankTransactions", params)
        items = data.get("BankTransactions", [])

        created = []
        for item in items:
            # Xero bank transactions: positive = receipt (inflow), negative = payment (outflow)
            amount = Decimal(str(item.get("Total", 0)))

            txn = BankTransaction(
                firm_id=client.firm_id,
                client_id=client.id,
                account_id=account_id,  # This should map to our internal BankAccount.id
                transaction_id=item["BankTransactionID"],
                transaction_date=datetime.strptime(item["Date"], "%Y-%m-%dT%H:%M:%S"),
                amount=amount,
                currency=item.get("CurrencyCode", "USD"),
                raw_description=item.get("Reference", "") or item.get("LineItems", [{}])[0].get("Description", ""),
                reference_number=item.get("Reference", ""),
                status=TransactionStatus.UNMATCHED,
                metadata_json={
                    "xero_bank_transaction_id": item["BankTransactionID"],
                    "type": item.get("Type"),
                    "is_reconciled": item.get("IsReconciled", False)
                }
            )
            db.add(txn)
            created.append(txn)

        db.commit()
        logger.info("xero_bank_synced", client_id=str(client.id), count=len(created))
        return created

    def sync_gl_transactions(self, db: Session, client: Client,
                             start_date: datetime, end_date: datetime) -> List[GLTransaction]:
        """Fetch GL transactions from Xero."""
        transactions = []

        # Invoices
        params = {
            "DateFrom": start_date.strftime("%Y-%m-%d"),
            "DateTo": end_date.strftime("%Y-%m-%d"),
            "Status": "PAID"
        }
        try:
            data = self._api_request(client, "Invoices", params)
            for item in data.get("Invoices", []):
                txn = self._parse_xero_invoice(client, item)
                db.add(txn)
                transactions.append(txn)
        except Exception as e:
            logger.error("xero_invoice_sync_failed", error=str(e))

        # Bills
        try:
            data = self._api_request(client, "BankTransactions", {
                "DateFrom": start_date.strftime("%Y-%m-%d"),
                "DateTo": end_date.strftime("%Y-%m-%d"),
                "Type": "SPEND"
            })
            for item in data.get("BankTransactions", []):
                txn = self._parse_xero_spend(client, item)
                db.add(txn)
                transactions.append(txn)
        except Exception as e:
            logger.error("xero_spend_sync_failed", error=str(e))

        db.commit()
        return transactions

    def _parse_xero_invoice(self, client: Client, item: Dict) -> GLTransaction:
        amount = Decimal(str(item.get("Total", 0)))
        # Invoices are positive (receivable), but when paid they become bank inflow
        # For matching, we want the payment amount

        return GLTransaction(
            firm_id=client.firm_id,
            client_id=client.id,
            platform_txn_id=item["InvoiceID"],
            platform_type="invoice",
            txn_date=datetime.strptime(item["Date"], "%Y-%m-%dT%H:%M:%S"),
            amount=amount,
            currency=item.get("CurrencyCode", "USD"),
            description=item.get("Reference", "") or f"Invoice {item.get('InvoiceNumber', '')}",
            customer_name=item.get("Contact", {}).get("Name", ""),
            doc_number=item.get("InvoiceNumber", ""),
            reference=item.get("Reference", ""),
            status=TransactionStatus.UNMATCHED,
            metadata_json={"xero_type": "Invoice", "status": item.get("Status")}
        )

    def _parse_xero_spend(self, client: Client, item: Dict) -> GLTransaction:
        amount = -Decimal(str(item.get("Total", 0)))  # Spend is outflow

        return GLTransaction(
            firm_id=client.firm_id,
            client_id=client.id,
            platform_txn_id=item["BankTransactionID"],
            platform_type="expense",
            txn_date=datetime.strptime(item["Date"], "%Y-%m-%dT%H:%M:%S"),
            amount=amount,
            currency=item.get("CurrencyCode", "USD"),
            description=item.get("Reference", "") or item.get("LineItems", [{}])[0].get("Description", ""),
            vendor_name=item.get("Contact", {}).get("Name", ""),
            reference=item.get("Reference", ""),
            status=TransactionStatus.UNMATCHED,
            metadata_json={"xero_type": "Spend"}
        )

    def create_manual_journal(self, client: Client, lines: List[Dict], narration: str = "") -> Dict:
        """
        Creates a Manual Journal in Xero.
        `lines` should be a list of dicts with 'amount', 'account_id', 'is_credit' (bool).
        """
        journal_lines = []
        for line in lines:
            amt = abs(float(line["amount"]))
            journal_lines.append({
                "LineAmount": amt if not line.get("is_credit") else -amt,
                "AccountCode": line["account_id"],
                "Description": line.get("description", narration)
            })

        payload = {
            "ManualJournals": [
                {
                    "Narration": narration,
                    "JournalLines": journal_lines,
                    "Status": "POSTED"
                }
            ]
        }

        try:
            response = self._api_request(client, "ManualJournals", method="POST", data=payload)
            logger.info("xero_journal_created", client_id=str(client.id))
            return response.get("ManualJournals", [{}])[0]
        except Exception as e:
            logger.error("xero_journal_creation_failed", error=str(e), client_id=str(client.id))
            raise e
