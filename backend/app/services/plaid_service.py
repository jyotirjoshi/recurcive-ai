"""
Bank Feed Ingestion Layer via Plaid
Handles bank connection, transaction sync, and webhook processing.
"""
from plaid.api import plaid_api
from plaid.model.transactions_get_request import TransactionsGetRequest
from plaid.model.accounts_get_request import AccountsGetRequest
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.products import Products
from plaid.model.country_code import CountryCode
from plaid.configuration import Configuration
from plaid.api_client import ApiClient
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Dict, Optional
from sqlalchemy.orm import Session
import structlog

from app.core.config import settings
from app.db.models import BankAccount, BankTransaction, Firm, Client

logger = structlog.get_logger()

class PlaidService:
    def __init__(self):
        configuration = Configuration(
            host=self._get_host(),
            api_key={
                "clientId": settings.PLAID_CLIENT_ID,
                "secret": settings.PLAID_SECRET
            }
        )
        api_client = ApiClient(configuration)
        self.client = plaid_api.PlaidApi(api_client)

    def _get_host(self):
        env = settings.PLAID_ENV.lower()
        if env == "production":
            return "https://production.plaid.com"
        elif env == "development":
            return "https://development.plaid.com"
        return "https://sandbox.plaid.com"

    def create_link_token(self, user_id: str, client_id: str, 
                          redirect_uri: Optional[str] = None) -> str:
        """Generate a Plaid Link token for client bank connection."""
        request = LinkTokenCreateRequest(
            products=[Products("transactions")],
            client_name="ReconcileAI",
            country_codes=[CountryCode("US")],
            language="en",
            user=LinkTokenCreateRequestUser(client_user_id=user_id),
            redirect_uri=redirect_uri
        )
        response = self.client.link_token_create(request)
        return response["link_token"]

    def exchange_public_token(self, public_token: str) -> Dict:
        """Exchange public token for permanent access_token and item_id."""
        request = ItemPublicTokenExchangeRequest(public_token=public_token)
        response = self.client.item_public_token_exchange(request)
        return {
            "access_token": response["access_token"],
            "item_id": response["item_id"]
        }

    def sync_transactions(self, db: Session, account: BankAccount, 
                          days_back: int = 30) -> List[BankTransaction]:
        """Fetch and store transactions for a linked bank account."""
        if not account.plaid_access_token:
            logger.error("no_plaid_token", account_id=str(account.id))
            return []

        start_date = (datetime.now() - timedelta(days=days_back)).date()
        end_date = datetime.now().date()

        request = TransactionsGetRequest(
            access_token=account.plaid_access_token,
            start_date=start_date,
            end_date=end_date
        )

        response = self.client.transactions_get(request)
        transactions = response["transactions"]

        created = []
        for t in transactions:
            # Filter to specific account if plaid_account_id is set
            if account.plaid_account_id and t["account_id"] != account.plaid_account_id:
                continue

            # Determine amount sign: Plaid returns positive for outflow on credit, negative for inflow
            # We normalize: positive = inflow, negative = outflow
            amount = Decimal(str(t["amount"]))
            if t.get("iso_currency_code") == "USD":
                # Plaid: positive = outflow for depository, positive = inflow for credit
                if account.account_type.value == "credit_card":
                    amount = -amount  # Flip: inflow (payment) should be positive

            txn = BankTransaction(
                firm_id=account.firm_id,
                client_id=account.client_id,
                account_id=account.id,
                transaction_id=t["transaction_id"],
                transaction_date=datetime.strptime(t["date"], "%Y-%m-%d"),
                amount=amount,
                currency=t.get("iso_currency_code", "USD"),
                raw_description=t["name"],
                cleaned_description=None,  # Set by normalization engine
                merchant_name=t.get("merchant_name"),
                category=",".join(t.get("category", [])) if t.get("category") else None,
                reference_number=t.get("check_number") or t.get("payment_meta", {}).get("reference_number"),
                metadata_json={
                    "plaid_transaction_id": t["transaction_id"],
                    "pending": t.get("pending", False),
                    "location": t.get("location", {}),
                    "payment_channel": t.get("payment_channel")
                }
            )
            db.add(txn)
            created.append(txn)

        account.last_synced_at = datetime.utcnow()
        db.commit()

        logger.info("transactions_synced", 
                   account_id=str(account.id), 
                   count=len(created))
        return created

    def get_account_balances(self, access_token: str) -> List[Dict]:
        """Retrieve current balances for all accounts in an item."""
        request = AccountsGetRequest(access_token=access_token)
        response = self.client.accounts_get(request)
        return [
            {
                "account_id": a["account_id"],
                "name": a["name"],
                "type": a["type"],
                "subtype": a["subtype"],
                "balance": a["balances"]["current"]
            }
            for a in response["accounts"]
        ]

    def handle_webhook(self, payload: Dict, signature: str) -> bool:
        """Process Plaid webhooks for real-time updates."""
        webhook_type = payload.get("webhook_type")
        webhook_code = payload.get("webhook_code")
        item_id = payload.get("item_id")

        logger.info("plaid_webhook_received", type=webhook_type, code=webhook_code)

        if webhook_type == "TRANSACTIONS" and webhook_code == "INITIAL_UPDATE":
            # New transactions available - trigger async sync
            return True
        elif webhook_type == "TRANSACTIONS" and webhook_code == "DEFAULT_UPDATE":
            return True

        return False
