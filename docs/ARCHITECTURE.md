# Technical Architecture Document

## 1. Multi-Tenancy Strategy

**Approach**: Shared database, shared schema with `firm_id` tenant isolation.

**Rationale**: 
- Accounting firms have 15–50 clients each; data volume per firm is moderate
- Simpler operational overhead than schema-per-tenant or database-per-tenant
- All queries filtered by `firm_id` with mandatory index usage

**Isolation Guarantees**:
- Every table has `firm_id` column with foreign key to `firms`
- API layer extracts firm context from authenticated user JWT
- Row-level security policies in PostgreSQL (recommended for production)
- Tenant-scoped API rate limiting

## 2. Bank Feed Ingestion Architecture

### QBO Clients (The Hard Path)

Since Intuit provides **no reconciliation endpoint and no bank feed API**, we implement the **Hybrid Model**:

```
Plaid API → Bank Transactions → Our Database
QBO API → GL Transactions (Purchases, Deposits, JEs) → Our Database
Matching Engine → Reconciliation Status → Our Database (system of record)
```

**Why not RPA?**
- RPA (browser automation) is fragile and breaks on UI changes
- Plaid is purpose-built, reliable, and scalable
- Cost is negligible: ~$9–27/month for 30-client firm with 3 accounts each

### Xero Clients (The Easy Path)

Xero provides native BankFeeds API and BankTransactions endpoint:

```
Xero API → Bank Transactions + GL Transactions → Our Database
Matching Engine → Reconciliation Status → Write back to Xero via API
```

## 3. AI Matching Engine Deep Dive

### Confidence Scoring Algorithm

```
Confidence = Σ (factor_score × weight)

Weights:
- Amount: 35%
- Date: 25%
- Description: 20%
- Reference: 15%
- Counterparty: 5%

Auto-approve threshold: 90% (configurable per client)
Suggest threshold: 60%
Exception threshold: <60%
```

### Composite Matching (Level 3)

Uses a greedy subset-sum algorithm optimized for accounting patterns:

1. **One-to-Many**: Single bank deposit of $5,000 matches GL invoices of $3,000 + $2,000
2. **Many-to-One**: Three bank charges of $50, $75, $25 match GL expense of $150
3. **Partial Payments**: Invoice £3,500; customer pays £3,485.50 with £14.50 fee deducted

Algorithm constraints:
- Maximum 5 GL items per composite match (performance)
- Amount tolerance: ±$1 or ±5%
- Date window: ±5 days
- Confidence decay based on item count and date spread

### Continuous Learning

Feedback loop architecture:
- Accountant confirmations/corrections recorded in `match_feedback` table
- Weekly batch retraining of client-specific models
- Pattern detection for recurring transactions (rent, payroll, subscriptions)
- 18-month rolling historical window for training data

## 4. Security Architecture

### Data Encryption
- **At Rest**: AES-256 for sensitive fields (Plaid tokens, QBO tokens)
- **In Transit**: TLS 1.3 mandatory
- **Token Storage**: Bank credentials never stored raw; Plaid access tokens encrypted

### Authentication & Authorization
- JWT-based auth with 30-minute expiry
- Role-based access control: Firm Admin, Accountant (Preparer), Reviewer, Read-Only
- **Segregation of Duties**: Same user cannot prepare and approve reconciliation
- MFA support via TOTP

### Audit Trail (SOX Section 404)
Every action produces an immutable `AuditLog` record:
- Timestamp (UTC)
- User ID and Firm ID
- Action type (match_confirmed, exception_resolved, reconciliation_approved)
- Entity type and ID
- Before/after values (JSONB)
- IP address and User Agent
- **Logs cannot be deleted or modified** — append-only table

## 5. White-Label Architecture

### Database-Driven Theming

`FirmBranding` table stores per-firm:
- Primary, secondary, accent colors
- Logo URL, favicon URL
- Custom CSS injection
- Email header/footer HTML
- Portal subdomain

### Frontend Implementation
- React context provider loads branding config on app init
- Tailwind CSS classes dynamically generated from color values
- Custom domain routing via reverse proxy (nginx/CloudFront)
- Email templates server-side rendered with firm branding

### Client Portal
- Branded iOS/Android app architecture (React Native wrapper)
- Client uploads receipts, answers queries, views status
- Appears as firm's own technology to end clients

## 6. Scalability & Performance

### Database
- PostgreSQL with read replicas for reporting queries
- Partitioning strategy: `bank_transactions` and `gl_transactions` partitioned by `client_id` and `transaction_date`
- Index strategy: Covering indexes on `(client_id, status, amount)` and `(client_id, transaction_date)`

### Caching
- Redis for:
  - OAuth token caching (reduces refresh calls)
  - Reconciliation package caching (5-minute TTL)
  - Rate limit counters

### Async Processing
- Celery workers for:
  - Bank feed sync (Plaid API calls)
  - Matching engine execution (CPU-intensive)
  - PDF certificate generation
  - Email notifications

### Infrastructure
- Docker containers on AWS ECS or Google Cloud Run
- Auto-scaling based on reconciliation queue depth
- CDN for white-label assets (logos, CSS)

## 7. Disaster Recovery

- **RPO**: < 1 hour (automated continuous backups to S3)
- **RTO**: < 4 hours (multi-AZ deployment, automated failover)
- **Backup retention**: 30 days for operational data, 7 years for audit logs (compliance)
- **Point-in-time recovery**: Enabled via PostgreSQL WAL archiving
