"""
Seed script: Populates the database with realistic demo data for ReconcileAI.

Creates:
  - 1 Demo Accounting Firm (slug: demo-accounting)
  - 2 Users: Admin (preparer+approver) + Reviewer
  - 5 Clients across QBO/Xero platforms
  - Bank accounts for each client
  - ~200 realistic bank transactions (mix of types)
  - ~200 GL transactions (paired to bank with intentional mismatches)
  - 1 completed reconciliation run with auto-matches, suggested matches, exceptions

Run with:
    cd backend
    python -m app.db.seed
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from decimal import Decimal
from datetime import datetime, timedelta
import random
import uuid

from app.db.base import SessionLocal, engine, Base
from app.db.models import (
    Firm, FirmBranding, User, Client, BankAccount, BankTransaction,
    GLTransaction, MatchedPair, ReconciliationRun, ExceptionItem,
    UserRole, AccountType, PlatformType, TransactionStatus,
    ReconciliationStatus, MatchType, ExceptionCategory
)
from app.core.security import get_password_hash

random.seed(42)


# ── Demo Data ─────────────────────────────────────────────────────────────────

DEMO_FIRM = {
    "name": "Pinnacle Accounting Partners",
    "slug": "pinnacle-accounting",
    "primary_color": "#6366f1",
    "logo_url": None,
}

DEMO_USERS = [
    {
        "email": "admin@pinnacleaccounting.com",
        "password": "Demo@123!",
        "first_name": "Sarah",
        "last_name": "Chen",
        "role": UserRole.FIRM_ADMIN,
        "can_prepare": True,
        "can_approve": True,
    },
    {
        "email": "reviewer@pinnacleaccounting.com",
        "password": "Demo@123!",
        "first_name": "Marcus",
        "last_name": "Johnson",
        "role": UserRole.REVIEWER,
        "can_prepare": False,
        "can_approve": True,
    },
    {
        "email": "accountant@pinnacleaccounting.com",
        "password": "Demo@123!",
        "first_name": "Priya",
        "last_name": "Patel",
        "role": UserRole.ACCOUNTANT,
        "can_prepare": True,
        "can_approve": False,
    },
]

DEMO_CLIENTS = [
    {
        "name": "Apex Tech Solutions",
        "industry": "Technology",
        "platform": PlatformType.QBO,
        "accounts": [
            {"name": "Chase Business Checking ****4521", "type": AccountType.CHECKING, "balance": 142350.00},
            {"name": "Chase Business Savings ****8833", "type": AccountType.SAVINGS, "balance": 85000.00},
        ],
    },
    {
        "name": "Greenleaf Organic Market",
        "industry": "Retail",
        "platform": PlatformType.XERO,
        "accounts": [
            {"name": "Wells Fargo Checking ****2211", "type": AccountType.CHECKING, "balance": 28900.00},
        ],
    },
    {
        "name": "Meridian Legal Group",
        "industry": "Professional Services",
        "platform": PlatformType.QBO,
        "accounts": [
            {"name": "Bank of America Checking ****7710", "type": AccountType.CHECKING, "balance": 315000.00},
            {"name": "Citi Business Card ****0022", "type": AccountType.CREDIT_CARD, "balance": -18500.00},
        ],
    },
    {
        "name": "Blue Harbor Restaurant Group",
        "industry": "Hospitality",
        "platform": PlatformType.XERO,
        "accounts": [
            {"name": "TD Bank Checking ****5544", "type": AccountType.CHECKING, "balance": 45200.00},
        ],
    },
    {
        "name": "Summit Real Estate LLC",
        "industry": "Real Estate",
        "platform": PlatformType.QBO,
        "accounts": [
            {"name": "PNC Business Checking ****9987", "type": AccountType.CHECKING, "balance": 890000.00},
        ],
    },
]


# ── Transaction Templates ─────────────────────────────────────────────────────

VENDORS = [
    ("AWS", "Amazon Web Services", 3200.00, 50.0),
    ("Salesforce", "Salesforce Inc", 2500.00, 0.0),
    ("Office Depot", "Office Depot", 185.50, 10.0),
    ("WeWork", "WeWork NYC", 4500.00, 0.0),
    ("ADP", "ADP Payroll Services", 28000.00, 100.0),
    ("FedEx", "FedEx Shipping", 245.80, 20.0),
    ("Google Ads", "Google LLC Ads", 1850.00, 50.0),
    ("Adobe", "Adobe Systems", 599.00, 0.0),
    ("Zoom", "Zoom Video Communications", 149.90, 0.0),
    ("Stripe", "Stripe Payments", 0.0, 0.0),   # Revenue
    ("Square", "Square Inc", 0.0, 0.0),          # Revenue
    ("Intuit", "Intuit Inc QBO", 85.00, 0.0),
    ("AT&T", "AT&T Business", 320.00, 5.0),
    ("Verizon", "Verizon Wireless", 280.00, 5.0),
    ("UPS", "UPS Store", 156.40, 15.0),
]

REVENUE_ITEMS = [
    ("INV-2024-", "Client Invoice Payment", 5000, 50000),
    ("DEP-2024-", "Sales Deposit", 800, 8000),
    ("WIRE-IN-", "Wire Transfer Received", 10000, 150000),
]


def make_date(base_date: datetime, offset_days: int = 0, jitter: int = 2) -> datetime:
    jit = random.randint(-jitter, jitter)
    return base_date + timedelta(days=offset_days + jit)


def generate_transactions(client_id: str, firm_id: str, account_id: str,
                           period_start: datetime, num_transactions: int = 40):
    """Generate matched pairs of bank + GL transactions with realistic variety."""
    bank_txns = []
    gl_txns = []
    
    base = period_start

    for i in range(num_transactions):
        day_offset = random.randint(0, 28)
        ref_num = f"REF{random.randint(10000, 99999)}"
        
        # Mix of expense and revenue
        if random.random() < 0.3:
            # Revenue transaction
            inv_template = random.choice(REVENUE_ITEMS)
            amount = round(random.uniform(inv_template[2], inv_template[3]), 2)
            inv_num = f"{inv_template[0]}{1000 + i}"
            
            bank_date = make_date(base, day_offset, 1)
            gl_date = make_date(base, day_offset, 2)  # GL might be 1-2 days different
            
            bank_txn = {
                "id": str(uuid.uuid4()),
                "transaction_id": f"PLaid_{uuid.uuid4().hex[:12]}",
                "date": bank_date,
                "amount": Decimal(str(amount)),
                "description": f"{inv_template[0]} {inv_num}",
                "reference": inv_num,
            }
            gl_txn = {
                "id": str(uuid.uuid4()),
                "platform_txn_id": f"QBO_{inv_num}",
                "date": gl_date,
                "amount": Decimal(str(amount)),
                "description": f"Invoice Payment - {inv_template[1]}",
                "vendor": inv_template[1],
                "doc_number": inv_num,
                "reference": inv_num,
                "platform_type": "invoice",
            }
        else:
            # Expense transaction
            vendor = random.choice(VENDORS)
            variance = vendor[3]
            amount = -(round(random.uniform(
                vendor[2] * 0.8,
                vendor[2] * 1.2 if vendor[2] > 0 else 500.0
            ), 2))
            
            if amount == 0:
                amount = -round(random.uniform(100, 2000), 2)
            
            bank_date = make_date(base, day_offset, 1)
            # Sometimes GL is a few days off (timing difference)
            gl_offset = random.choice([0, 0, 0, 1, -1, 2, -2, 3])
            gl_date = bank_date + timedelta(days=gl_offset)
            
            # Sometimes add slight amount difference (bank fee deduction etc.)
            gl_amount = amount
            if random.random() < 0.1:
                gl_amount = Decimal(str(float(amount) + random.uniform(-1, 1)))
            
            bank_txn = {
                "id": str(uuid.uuid4()),
                "transaction_id": f"PLaid_{uuid.uuid4().hex[:12]}",
                "date": bank_date,
                "amount": Decimal(str(amount)),
                "description": f"POS DEBIT {vendor[0].upper()} {ref_num}",
                "reference": ref_num if random.random() > 0.5 else "",
            }
            gl_txn = {
                "id": str(uuid.uuid4()),
                "platform_txn_id": f"QBO_EXP_{ref_num}_{i}",
                "date": gl_date,
                "amount": gl_amount,
                "description": f"{vendor[1]} - Monthly Service",
                "vendor": vendor[1],
                "doc_number": f"BILL-{1000 + i}",
                "reference": ref_num,
                "platform_type": "bill",
            }
        
        bank_txns.append(bank_txn)
        gl_txns.append(gl_txn)
    
    return bank_txns, gl_txns


def seed_database():
    db = SessionLocal()
    
    try:
        print("Seeding ReconcileAI demo database...")
        
        # ── Firm ─────────────────────────────────────────────────────────────
        existing = db.query(Firm).filter(Firm.slug == DEMO_FIRM["slug"]).first()
        if existing:
            print(f"   ⚠️  Firm '{DEMO_FIRM['slug']}' already exists. Skipping seed.")
            print(f"\n✅ Login credentials:")
            print(f"   Email: admin@pinnacleaccounting.com")
            print(f"   Password: Demo@123!")
            return

        firm = Firm(
            name=DEMO_FIRM["name"],
            slug=DEMO_FIRM["slug"],
            primary_color=DEMO_FIRM["primary_color"],
            plan_tier="professional",
            is_active=True,
        )
        db.add(firm)
        db.flush()

        branding = FirmBranding(
            firm_id=firm.id,
            primary_color="#6366f1",
            secondary_color="#4f46e5",
            accent_color="#10b981",
            portal_title="Pinnacle Client Portal",
        )
        db.add(branding)
        print(f"   ✓ Created firm: {firm.name} (id: {firm.id})")
        
        # ── Users ─────────────────────────────────────────────────────────────
        users = []
        for u_data in DEMO_USERS:
            user = User(
                firm_id=firm.id,
                email=u_data["email"],
                hashed_password=get_password_hash(u_data["password"]),
                first_name=u_data["first_name"],
                last_name=u_data["last_name"],
                role=u_data["role"],
                can_prepare=u_data["can_prepare"],
                can_approve=u_data["can_approve"],
                is_active=True,
            )
            db.add(user)
            users.append(user)
        db.flush()
        print(f"   ✓ Created {len(users)} users")

        admin_user = users[0]
        reviewer_user = users[1]

        # ── Clients, Accounts & Transactions ──────────────────────────────────
        period_start = datetime(2024, 4, 1)
        period_end = datetime(2024, 4, 30)
        
        for client_idx, client_data in enumerate(DEMO_CLIENTS):
            client = Client(
                firm_id=firm.id,
                name=client_data["name"],
                industry=client_data["industry"],
                platform=client_data["platform"],
                auto_approve_threshold=Decimal("0.90"),
                date_tolerance_days=5,
                amount_tolerance_pct=Decimal("0.05"),
                amount_tolerance_absolute=Decimal("1.00"),
                reconciliation_status=ReconciliationStatus.PENDING,
            )
            db.add(client)
            db.flush()

            accounts = []
            for acct_data in client_data["accounts"]:
                acct = BankAccount(
                    client_id=client.id,
                    firm_id=str(firm.id),
                    name=acct_data["name"],
                    account_type=acct_data["type"],
                    currency="USD",
                    bank_balance=Decimal(str(acct_data["balance"])),
                    book_balance=Decimal(str(acct_data["balance"] * 0.98)),
                    last_synced_at=datetime.utcnow(),
                    is_active=True,
                )
                db.add(acct)
                accounts.append(acct)
            db.flush()

            # Generate transactions for first account of each client
            primary_account = accounts[0]
            num_txns = random.randint(30, 50)
            bank_data, gl_data = generate_transactions(
                str(client.id), str(firm.id), str(primary_account.id),
                period_start, num_txns
            )
            
            # Insert bank transactions
            bank_txn_objs = []
            for bd in bank_data:
                bt = BankTransaction(
                    id=bd["id"],
                    firm_id=str(firm.id),
                    client_id=str(client.id),
                    account_id=str(primary_account.id),
                    transaction_id=bd["transaction_id"],
                    transaction_date=bd["date"],
                    amount=bd["amount"],
                    currency="USD",
                    raw_description=bd["description"],
                    reference_number=bd.get("reference", ""),
                    status=TransactionStatus.UNMATCHED,
                )
                db.add(bt)
                bank_txn_objs.append(bt)

            # Insert GL transactions
            gl_txn_objs = []
            for gd in gl_data:
                gt = GLTransaction(
                    id=gd["id"],
                    firm_id=str(firm.id),
                    client_id=str(client.id),
                    platform_txn_id=gd["platform_txn_id"],
                    platform_type=gd["platform_type"],
                    txn_date=gd["date"],
                    amount=gd["amount"],
                    currency="USD",
                    description=gd["description"],
                    vendor_name=gd.get("vendor", ""),
                    doc_number=gd.get("doc_number", ""),
                    reference=gd.get("reference", ""),
                    status=TransactionStatus.UNMATCHED,
                )
                db.add(gt)
                gl_txn_objs.append(gt)
            
            db.flush()

            # For the FIRST client: create a completed reconciliation run with AI matches
            if client_idx == 0:
                run = ReconciliationRun(
                    firm_id=firm.id,
                    client_id=client.id,
                    account_id=primary_account.id,
                    period_start=period_start,
                    period_end=period_end,
                    status=ReconciliationStatus.IN_REVIEW,
                    started_at=datetime.utcnow() - timedelta(hours=2),
                    total_bank_txns=len(bank_txn_objs),
                    total_gl_txns=len(gl_txn_objs),
                )
                db.add(run)
                db.flush()

                # Create auto-matched pairs (first 70% of transactions)
                num_auto = int(len(bank_txn_objs) * 0.70)
                num_suggested = int(len(bank_txn_objs) * 0.15)
                auto_count = 0
                suggested_count = 0

                for i in range(min(num_auto, len(bank_txn_objs), len(gl_txn_objs))):
                    pair = MatchedPair(
                        firm_id=firm.id,
                        client_id=client.id,
                        run_id=run.id,
                        match_type=MatchType.FUZZY if i % 5 == 0 else MatchType.EXACT,
                        confidence_score=Decimal(str(round(random.uniform(0.92, 1.0), 4))),
                        auto_matched=True,
                    )
                    db.add(pair)
                    db.flush()
                    bank_txn_objs[i].status = TransactionStatus.MATCHED
                    bank_txn_objs[i].match_id = pair.id
                    bank_txn_objs[i].confidence_score = pair.confidence_score
                    gl_txn_objs[i].status = TransactionStatus.MATCHED
                    gl_txn_objs[i].match_id = pair.id
                    gl_txn_objs[i].confidence_score = pair.confidence_score
                    auto_count += 1

                # Suggested matches
                for i in range(num_auto, num_auto + num_suggested):
                    if i >= len(bank_txn_objs) or i >= len(gl_txn_objs):
                        break
                    pair = MatchedPair(
                        firm_id=firm.id,
                        client_id=client.id,
                        run_id=run.id,
                        match_type=MatchType.FUZZY,
                        confidence_score=Decimal(str(round(random.uniform(0.62, 0.89), 4))),
                        auto_matched=False,
                    )
                    db.add(pair)
                    db.flush()
                    bank_txn_objs[i].status = TransactionStatus.SUGGESTED
                    bank_txn_objs[i].match_id = pair.id
                    gl_txn_objs[i].status = TransactionStatus.SUGGESTED
                    gl_txn_objs[i].match_id = pair.id
                    suggested_count += 1

                # Exceptions (remaining unmatched)
                exc_start = num_auto + num_suggested
                exc_count = 0
                for i in range(exc_start, len(bank_txn_objs)):
                    exc = ExceptionItem(
                        firm_id=firm.id,
                        client_id=client.id,
                        run_id=run.id,
                        exception_type=ExceptionCategory.MISSING_GL,
                        bank_txn_id=bank_txn_objs[i].id,
                        description=f"Bank transaction of ${abs(float(bank_txn_objs[i].amount)):.2f} on {bank_txn_objs[i].transaction_date.strftime('%b %d')} has no matching GL entry",
                        severity=random.choice(["low", "medium", "medium", "high"]),
                        suggested_resolution="Review and post a journal entry or mark as bank error",
                    )
                    db.add(exc)
                    exc_count += 1
                    bank_txn_objs[i].status = TransactionStatus.EXCEPTION

                for i in range(exc_start, min(exc_start + 3, len(gl_txn_objs))):
                    exc = ExceptionItem(
                        firm_id=firm.id,
                        client_id=client.id,
                        run_id=run.id,
                        exception_type=ExceptionCategory.MISSING_BANK,
                        gl_txn_id=gl_txn_objs[i].id,
                        description=f"GL entry of ${abs(float(gl_txn_objs[i].amount)):.2f} from {gl_txn_objs[i].description or 'Unknown'} has no bank match",
                        severity="medium",
                        suggested_resolution="Check if payment is in transit or was applied to wrong period",
                    )
                    db.add(exc)
                    exc_count += 1

                run.auto_matched_count = auto_count
                run.suggested_count = suggested_count
                run.exception_count = exc_count
                run.completed_at = datetime.utcnow() - timedelta(hours=1)

                client.reconciliation_status = ReconciliationStatus.IN_REVIEW
                print(f"   ✓ Client '{client.name}': {auto_count} auto-matched, {suggested_count} suggested, {exc_count} exceptions")

            elif client_idx == 1:
                # Mark second client as completed
                client.reconciliation_status = ReconciliationStatus.COMPLETE
                client.last_reconciled_at = datetime.utcnow() - timedelta(days=3)
                print(f"   ✓ Client '{client.name}': marked as complete")
            else:
                print(f"   ✓ Client '{client.name}': pending")

        db.commit()
        
        print("\n✅ Demo database seeded successfully!")
        print("\n📋 Login Credentials:")
        print("   ┌─────────────────────────────────────────────────────────────┐")
        print(f"   │ Admin (Preparer + Approver)                                 │")
        print(f"   │   Email:    admin@pinnacleaccounting.com                    │")
        print(f"   │   Password: Demo@123!                                       │")
        print(f"   ├─────────────────────────────────────────────────────────────┤")
        print(f"   │ Reviewer (Approve only)                                     │")
        print(f"   │   Email:    reviewer@pinnacleaccounting.com                 │")
        print(f"   │   Password: Demo@123!                                       │")
        print(f"   ├─────────────────────────────────────────────────────────────┤")
        print(f"   │ Accountant (Prepare only)                                   │")
        print(f"   │   Email:    accountant@pinnacleaccounting.com               │")
        print(f"   │   Password: Demo@123!                                       │")
        print(f"   └─────────────────────────────────────────────────────────────┘")
        print(f"\n🌐 Start the app:")
        print(f"   Backend: uvicorn app.main:app --reload --port 8000")
        print(f"   Docs:    http://localhost:8000/docs")
        print(f"   Frontend: cd frontend && npm run dev")

    except Exception as e:
        db.rollback()
        print(f"Seed failed: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    seed_database()
