# ReconcileAI — Automated Bank Reconciliation Pre-Processor

## Overview

Production-ready codebase for an AI-powered automated bank reconciliation pre-processor targeting bookkeeping and accounting firms managing 15–50 clients. This system implements the full technical architecture described in the Deep Product Research Report, including:

- **Multi-tenant SaaS** with strict tenant isolation
- **4-Level AI Matching Engine** (Exact → Fuzzy → Composite → AI Enrichment)
- **Hybrid Bank Feed Architecture** (Plaid for QBO, native Xero BankFeeds API)
- **White-Label Client Portal** with custom branding
- **SOX-Compliant Audit Trails** with immutable logging
- **Review & Approval Workflow** with keyboard shortcuts (Y/N/A)

## Quick Start

```bash
# 1. Clone and configure
cd reconciliation-system
cp .env.example .env
# Edit .env with your Plaid, QBO, Xero credentials

# 2. Start infrastructure
docker-compose up -d db redis

# 3. Start backend (with hot reload)
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 4. Start frontend (in another terminal)
cd frontend
npm install
npm run dev
```

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        React Frontend                        │
│  (White-Label / Review Workflow / Exception Management)     │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Backend                         │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ Auth & RBAC │  │ Matching API │  │ White-Label Config  │ │
│  └─────────────┘  └──────────────┘  └─────────────────────┘ │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ Audit Trail │  │ Plaid/QBO/   │  │ Exception Mgmt      │ │
│  │ (SOX)       │  │ Xero Services│  │ & JE Suggestions    │ │
│  └─────────────┘  └──────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
        ┌─────────┐   ┌──────────┐   ┌──────────┐
        │ PostgreSQL│   │  Redis   │   │  Plaid   │
        │ (Multi- │   │ (Queue/  │   │  (Bank   │
        │  tenant) │   │  Cache)  │   │  Feeds)  │
        └─────────┘   └──────────┘   └──────────┘
                                              │
                                       ┌──────┴──────┐
                                       ▼             ▼
                                  ┌────────┐   ┌────────┐
                                  │  QBO   │   │  Xero  │
                                  │ (GL)   │   │ (GL +  │
                                  │        │   │ Bank)  │
                                  └────────┘   └────────┘
```

## Core Components

### 1. AI Matching Engine (`app/services/matching_engine.py`)

The heart of the system. Implements hierarchical matching:

**Level 1 — Exact Matching**
- Matches on transaction reference + amount + date (±0 days)
- Typically captures 40–60% of transactions
- Confidence: 100%

**Level 2 — Fuzzy Matching**
- Amount tolerance (±5% or ±$1)
- Date window (±5 days)
- Description similarity (Levenshtein + token sort ratio)
- Counterparty/vendor matching
- Confidence: 60–99%

**Level 3 — Composite Matching**
- One-to-Many: One bank deposit = multiple GL invoices
- Many-to-One: Multiple bank charges = one GL expense
- Partial payments with fee deductions
- Greedy subset-sum algorithm for combination discovery

**Level 4 — AI Entity Extraction** *(Architecture ready)*
- GPT-4 parsing of unstructured bank descriptions
- Extracts merchant names, invoice numbers, reference codes
- Feeds enriched data back into Level 2/3 matching

### 2. Integration Layer

**Plaid Service** (`app/services/plaid_service.py`)
- Bank feed ingestion for QBO clients (since QBO has no bank feed API)
- Real-time webhook processing
- Token exchange and balance retrieval
- Cost: ~$0.10–$0.30/account/month

**QBO Service** (`app/services/qbo_service.py`)
- Hybrid approach: Plaid for bank data, QBO API for GL transactions
- OAuth 2.0 with automatic token refresh
- Fetches Purchases, Deposits, Journal Entries
- Handles QBO's lack of reconciliation API by maintaining status internally

**Xero Service** (`app/services/xero_service.py`)
- Native BankTransactions API for bank feeds
- Accounting API for GL transactions (Invoices, Bills, Spend)
- OAuth 2.0 with tenant ID routing

### 3. Data Model

Multi-tenant PostgreSQL schema with:

- **Firm** — Tenant root with white-label settings
- **Client** — Accounting client with platform connection (QBO/Xero)
- **BankTransaction** — Normalized bank feed data
- **GLTransaction** — General ledger transactions
- **MatchedPair** — Reversible match records with confidence scores
- **ReconciliationRun** — Per-period reconciliation session
- **ExceptionItem** — Categorized unmatched items with resolution workflow
- **AuditLog** — Immutable SOX-compliant action logging

### 4. Security & Compliance

- **Segregation of Duties**: Preparer (can match) vs. Reviewer (can approve)
- **Immutable Audit Trail**: Every match, correction, and approval logged with timestamp, user ID, IP address, before/after values
- **AES-256 Encryption** at rest, TLS 1.3 in transit
- **OAuth 2.0 with PKCE** for platform integrations
- **Rate limiting** per tenant

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/reconciliation/start` | Begin reconciliation run |
| GET | `/api/v1/reconciliation/package/{run_id}` | Get Ready-to-Review package |
| POST | `/api/v1/reconciliation/confirm-matches` | Bulk confirm/reject (Y/N) |
| POST | `/api/v1/reconciliation/approve/{run_id}` | Final approval + certificate |
| POST | `/api/v1/reconciliation/resolve-exception` | Resolve exception item |
| GET | `/api/v1/reconciliation/dashboard` | Firm dashboard summary |
| GET | `/api/v1/reconciliation/clients` | Client reconciliation cards |

## Frontend Workflow

The React frontend implements the accountant-centric review paradigm:

1. **Multi-Client Dashboard** — At-a-glance status of all clients
2. **Review Package** — Three-tab interface:
   - **Suggested Matches**: Pre-selected matches awaiting Y/N confirmation with keyboard shortcuts
   - **Auto-Matched**: Green indicators for 90%+ confidence items (spot-check only)
   - **Exceptions**: Categorized unmatched items with one-click resolution actions
3. **Balance Reconciliation Statement** — Two-sided layout showing bank vs. book balance
4. **Approval & Certificate** — Digital sign-off with generated PDF certificate

## Development Roadmap

This codebase represents the **V3 Enterprise Platform**:

✅ Core matching engine (Levels 1–3)
✅ Plaid + QBO + Xero integration architecture with Writeback
✅ Multi-tenant database schema with Parent/Child Hierarchy (Partitioning & Indexing)
✅ Review workflow API with SOX-compliant audit trails
✅ White-label Client Portal via subdomains (`portal.*`)
✅ Frontend review interface with `react-window` virtualization
✅ Level 4 AI Entity Extraction using Local Llama 3 (Ollama) & Feedback Loop
✅ ML Anomaly Detection (IsolationForest)
✅ ML Exception Resolution Prediction (RandomForest)
✅ Practice Management Integrations (Karbon, Canopy, Slack webhooks)
✅ Resilient API routing with circuit breakers (`tenacity`)
✅ Full AWS EC2 Deployment Architecture (Docker + NVIDIA GPU Passthrough)

## Environment Variables

```env
# Database
DATABASE_URL=postgresql://reconcile:reconcile@localhost:5432/reconcileai
REDIS_URL=redis://localhost:6379/0

# Security
SECRET_KEY=your-super-secret-key
ENCRYPTION_KEY=your-32-byte-encryption-key

# Plaid
PLAID_CLIENT_ID=your-plaid-client-id
PLAID_SECRET=your-plaid-secret
PLAID_ENV=sandbox

# QuickBooks
QBO_CLIENT_ID=your-qbo-client-id
QBO_CLIENT_SECRET=your-qbo-secret
QBO_ENV=sandbox

# Xero
XERO_CLIENT_ID=your-xero-client-id
XERO_CLIENT_SECRET=your-xero-secret

# AI Models (Using local Ollama instead of external APIs for privacy & cost)
OLLAMA_BASE_URL=http://ollama:11434/v1
AI_MODEL_NAME=llama3
```

## License

Proprietary — Built for internal deployment by accounting firms.
