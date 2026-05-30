"""Quick verification script — run with: python run_tests.py"""
import sys
sys.path.insert(0, '.')

print("=" * 60)
print("ReconcileAI Backend Verification")
print("=" * 60)

# ── Imports ───────────────────────────────────────────────────────
from app.core.config import settings
from app.core.security import verify_password, get_password_hash, create_access_token, decode_token
from app.db.base import engine, Base, get_db
from app.db.models import (Firm, User, Client, BankAccount, BankTransaction,
                            GLTransaction, MatchedPair, ReconciliationRun,
                            ExceptionItem, AuditLog, AlertRule)
from app.services.matching_engine import MatchingEngine, ContinuousLearningPipeline, ConfidenceScorer
from app.services.ai.enrichment_service import EnrichmentService, VendorMasterDataService
from app.services.ai.anomaly_detector import AnomalyDetector
from app.services.ai.flux_analyzer import FluxAnalyzer
from app.services.ai.exception_predictor import ExceptionPredictor
from app.services.compliance import AccessControlManager
from app.api.auth import router as auth_router
from app.api.clients import router as clients_router
from app.api.branding import router as branding_router
from app.api.reconciliation import router as recon_router
from app.api.writeback import router as writeback_router
from app.api.client_api import router as client_api_router
from app.api.webhooks import router as webhooks_router
from app.tasks.celery_config import celery_app
from app.tasks.reconciliation import execute_reconciliation_pipeline
from app.tasks.ai_enrichment import retrain_client_model, detect_anomalies, retrain_all_client_models
from app.tasks.notifications import send_email_notification, notify_reconciliation_ready
from app.tasks.sync import sync_all_firm_clients, sync_single_client
from app.tasks.reporting import generate_weekly_firm_report, generate_all_firm_reports
print("IMPORTS:          OK")

# ── ConfidenceScorer ──────────────────────────────────────────────
from decimal import Decimal
from datetime import datetime
s = ConfidenceScorer()
assert s.amount_score(Decimal('100.00'), Decimal('100.00')) == 1.0
assert s.amount_score(Decimal('100.00'), Decimal('100.50')) > 0.5
assert s.amount_score(Decimal('100.00'), Decimal('200.00')) == 0.0
d1, d2 = datetime(2024, 4, 1), datetime(2024, 4, 3)
assert s.date_score(d1, d2, 5) > 0.5
assert s.date_score(d1, datetime(2024, 4, 10), 5) == 0.0
print("ConfidenceScorer: OK")

# ── EnrichmentService rule-based ──────────────────────────────────
svc = EnrichmentService()
r = svc._enrich_rule_based('POS DEBIT AMZN*AWS 800-555-1212 WA')
assert r is not None and 'Amazon' in r.merchant_name and r.confidence > 0.5
r2 = svc._enrich_rule_based('ACH CREDIT PAYROLL ADP TX 987654')
assert r2.transaction_type == 'payroll'
r3 = svc._enrich_rule_based('WIRE OUT CHASE BANK REF: INV-2026-0042')
assert r3.invoice_numbers == ['INV-2026-0042']
print("EnrichmentService: OK")

# ── VendorMasterDataService ───────────────────────────────────────
from app.db.base import SessionLocal
db = SessionLocal()
vms = VendorMasterDataService(db)
vms.upsert_vendor('firm1', 'Acme Corp', category='Manufacturing', aliases=['ACME INC', 'ACME CO'])
found = vms.find_vendor_by_alias('firm1', 'ACME INC PAYMENT')
assert found == 'Acme Corp', f'Expected Acme Corp, got {found}'
acct = vms.suggest_chart_account('firm1', 'ADP Payroll', 'payroll')
assert acct == '6100 - Payroll Expenses'
acct2 = vms.suggest_chart_account('firm1', 'Chase Bank', 'fee')
assert acct2 == '6900 - Bank Fees & Charges'
db.close()
print("VendorMasterData:  OK")

# ── Security ──────────────────────────────────────────────────────
hashed = get_password_hash('TestPass123!')
assert verify_password('TestPass123!', hashed)
assert not verify_password('wrong', hashed)
token = create_access_token({'sub': 'user-123', 'firm_id': 'firm-456'})
payload = decode_token(token)
assert payload['sub'] == 'user-123'
print("Security:          OK")

# ── DB tables ─────────────────────────────────────────────────────
Base.metadata.create_all(bind=engine)
print("DB tables:         OK")

print()
print("=" * 60)
print("ALL TESTS PASSED")
print("=" * 60)
print()
print(f"AI Provider:  {settings.AI_PROVIDER}")
print(f"NVIDIA model: {settings.NVIDIA_MODEL}")
print(f"Mistral model:{settings.MISTRAL_MODEL}")
print()
print("Start server:  uvicorn app.main:app --reload --port 8000")
print("API docs:      http://localhost:8000/docs")
print("Login:         admin@pinnacleaccounting.com / Demo@123!")
