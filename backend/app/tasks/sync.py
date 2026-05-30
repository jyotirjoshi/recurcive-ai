from celery import shared_task
from sqlalchemy.orm import Session
from app.db.base import SessionLocal
import structlog

logger = structlog.get_logger()

@shared_task
def sync_all_firm_clients(firm_id: str):
    """Bulk sync all clients for a firm (e.g., nightly)."""
    db = SessionLocal()
    try:
        from app.db.models import Client, BankAccount
        from app.services.plaid_service import PlaidService
        from app.services.qbo_service import QBOService
        from app.services.xero_service import XeroService
        from datetime import datetime, timedelta

        clients = db.query(Client).filter(
            Client.firm_id == firm_id,
            Client.is_active == True
        ).all()

        synced = 0
        errors = 0
        for client in clients:
            try:
                if client.platform.value == "qbo":
                    # Sync bank via Plaid
                    plaid = PlaidService()
                    accounts = db.query(BankAccount).filter(
                        BankAccount.client_id == client.id,
                        BankAccount.is_active == True
                    ).all()
                    for acct in accounts:
                        if acct.plaid_access_token:
                            plaid.sync_transactions(db, acct, days_back=35)

                    # Sync GL via QBO API
                    if client.platform_access_token:
                        qbo = QBOService()
                        end = datetime.utcnow()
                        start = end - timedelta(days=35)
                        qbo.sync_gl_transactions(db, client, start, end)

                elif client.platform.value == "xero":
                    if client.platform_access_token:
                        xero = XeroService()
                        end = datetime.utcnow()
                        start = end - timedelta(days=35)
                        accounts = db.query(BankAccount).filter(
                            BankAccount.client_id == client.id,
                            BankAccount.is_active == True
                        ).all()
                        for acct in accounts:
                            if acct.platform_account_id:
                                xero.sync_bank_transactions(db, client, acct.platform_account_id, start, end)
                        xero.sync_gl_transactions(db, client, start, end)

                synced += 1
            except Exception as e:
                logger.error("client_sync_failed", client_id=str(client.id), error=str(e))
                errors += 1

        logger.info("firm_sync_complete", firm_id=firm_id, synced=synced, errors=errors)
        return {"synced": synced, "errors": errors}
    finally:
        db.close()


@shared_task
def sync_single_client(client_id: str, days_back: int = 35):
    """Sync a single client's bank and GL data."""
    db = SessionLocal()
    try:
        from app.db.models import Client, BankAccount
        from app.services.plaid_service import PlaidService
        from app.services.qbo_service import QBOService
        from app.services.xero_service import XeroService
        from datetime import datetime, timedelta

        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            return {"error": "Client not found"}

        end = datetime.utcnow()
        start = end - timedelta(days=days_back)

        if client.platform.value == "qbo":
            plaid = PlaidService()
            accounts = db.query(BankAccount).filter(
                BankAccount.client_id == client_id,
                BankAccount.is_active == True
            ).all()
            for acct in accounts:
                if acct.plaid_access_token:
                    plaid.sync_transactions(db, acct, days_back=days_back)

            if client.platform_access_token:
                qbo = QBOService()
                qbo.sync_gl_transactions(db, client, start, end)

        elif client.platform.value == "xero":
            if client.platform_access_token:
                xero = XeroService()
                accounts = db.query(BankAccount).filter(
                    BankAccount.client_id == client_id,
                    BankAccount.is_active == True
                ).all()
                for acct in accounts:
                    if acct.platform_account_id:
                        xero.sync_bank_transactions(db, client, acct.platform_account_id, start, end)
                xero.sync_gl_transactions(db, client, start, end)

        logger.info("single_client_synced", client_id=client_id)
        return {"synced": True, "client_id": client_id}
    except Exception as e:
        logger.error("single_client_sync_failed", client_id=client_id, error=str(e))
        return {"error": str(e)}
    finally:
        db.close()
