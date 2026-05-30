# API Specification

## Authentication

All endpoints require a Bearer token in the Authorization header:

```
Authorization: Bearer <jwt_token>
```

Tokens are obtained via `/api/v1/auth/login` (not included in MVP but standard implementation).

## Response Format

All responses use JSON with consistent envelope:

```json
{
  "data": { ... },
  "meta": {
    "timestamp": "2026-05-29T11:13:00Z",
    "request_id": "uuid"
  }
}
```

Errors use RFC 7807 Problem Details:

```json
{
  "type": "https://api.reconcile.ai/errors/validation",
  "title": "Validation Error",
  "status": 400,
  "detail": "Period end must be after period start"
}
```

## Endpoints

### POST /api/v1/reconciliation/start

Initiates a new reconciliation run.

**Request Body:**
```json
{
  "client_id": "550e8400-e29b-41d4-a716-446655440000",
  "account_ids": ["550e8400-e29b-41d4-a716-446655440001"],
  "period_start": "2026-04-01T00:00:00Z",
  "period_end": "2026-04-30T23:59:59Z"
}
```

**Response:**
```json
{
  "run_id": "550e8400-e29b-41d4-a716-446655440002",
  "client_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "total_bank_txns": 0,
  "total_gl_txns": 0,
  "auto_matched_count": 0,
  "suggested_count": 0,
  "exception_count": 0,
  "started_at": "2026-05-29T11:13:00Z"
}
```

**Status Flow:**
- `pending` → Background sync in progress
- `in_review` → Matching complete, ready for accountant review
- `complete` → Approved by reviewer

### GET /api/v1/reconciliation/package/{run_id}

Retrieves the complete Ready-to-Review package.

**Response Structure:**
```json
{
  "run_id": "...",
  "client_id": "...",
  "client_name": "Acme Corp",
  "period_start": "2026-04-01T00:00:00Z",
  "period_end": "2026-04-30T23:59:59Z",
  "auto_matched": [
    {
      "match_id": "...",
      "match_type": "exact",
      "confidence": 1.0,
      "bank_transactions": [
        {
          "id": "...",
          "date": "2026-04-15T00:00:00Z",
          "amount": 1500.00,
          "description": "AMZN*AWS"
        }
      ],
      "gl_transactions": [
        {
          "id": "...",
          "date": "2026-04-15T00:00:00Z",
          "amount": 1500.00,
          "description": "Amazon Web Services"
        }
      ],
      "notes": ""
    }
  ],
  "suggested_matches": [
    {
      "match_id": "...",
      "match_type": "fuzzy",
      "confidence": 0.87,
      "bank_transactions": [...],
      "gl_transactions": [...],
      "notes": "Amount matches within tolerance, date differs by 2 days"
    }
  ],
  "exceptions": [
    {
      "exception_id": "...",
      "type": "missing_gl_entry",
      "severity": "medium",
      "description": "Bank transaction of $25.00 on 2026-04-20 has no matching GL entry",
      "suggested_resolution": "Create journal entry for bank fee/charge not yet recorded",
      "bank_txn": { ... },
      "gl_txn": null,
      "resolved": false
    }
  ],
  "balance_statement": {
    "bank_balance": 45230.50,
    "book_balance": 45205.50,
    "difference": 25.00,
    "unmatched_bank": 1,
    "unmatched_gl": 0
  },
  "can_approve": true,
  "requires_reviewer": false
}
```

### POST /api/v1/reconciliation/confirm-matches

Bulk confirm or reject suggested matches.

**Request Body:**
```json
{
  "confirmations": [
    {
      "match_id": "550e8400-e29b-41d4-a716-446655440003",
      "confirmed": true,
      "notes": "Confirmed — client payment"
    },
    {
      "match_id": "550e8400-e29b-41d4-a716-446655440004",
      "confirmed": false,
      "notes": "Not a match — different vendor"
    }
  ]
}
```

**Response:**
```json
{
  "confirmed": 1,
  "rejected": 1,
  "errors": []
}
```

**Keyboard Shortcuts:**
- `Y` — Confirm selected match
- `N` — Reject selected match
- `A` — Select all visible matches

### POST /api/v1/reconciliation/approve/{run_id}

Final approval of reconciliation. Requires `can_approve` role.

**Validation:**
- All exceptions must be resolved
- User must have Reviewer role
- Creates immutable audit log entry
- Generates PDF certificate

**Response:**
```json
{
  "status": "approved",
  "certificate_url": "/certificates/550e8400-e29b-41d4-a716-446655440002.pdf"
}
```

### POST /api/v1/reconciliation/resolve-exception

Resolve an exception item.

**Request Body:**
```json
{
  "exception_id": "550e8400-e29b-41d4-a716-446655440005",
  "resolution_type": "create_je",
  "notes": "Bank fee for wire transfer",
  "journal_entry_data": {
    "debit_account": "Bank Service Charges",
    "credit_account": "Operating Account",
    "amount": 25.00
  }
}
```

**Resolution Types:**
- `create_je` — Create journal entry (posts to QBO/Xero)
- `mark_reconciling` — Mark as outstanding check/deposit in transit
- `contact_client` — Flag for client query
- `ignore` — Dismiss with note

### GET /api/v1/reconciliation/dashboard

Firm-level dashboard metrics.

**Response:**
```json
{
  "firm_id": "550e8400-e29b-41d4-a716-446655440010",
  "total_clients": 30,
  "pending_reconciliations": 3,
  "in_review_count": 5,
  "completed_today": 12,
  "total_exceptions": 8,
  "hours_saved_this_month": 142.5
}
```

### GET /api/v1/reconciliation/clients

List clients with reconciliation status cards.

**Response:**
```json
[
  {
    "client_id": "...",
    "client_name": "Acme Corp",
    "status": "in_review",
    "last_reconciled": "2026-04-30T16:00:00Z",
    "exception_count": 2,
    "match_rate": 94.5,
    "account_names": ["Operating", "Payroll", "Credit Card"]
  }
]
```

## Webhooks

### Plaid Webhooks

Endpoint: `POST /api/v1/webhooks/plaid`

Events:
- `TRANSACTIONS.INITIAL_UPDATE` — New transactions available, trigger sync
- `TRANSACTIONS.DEFAULT_UPDATE` — Incremental updates

### QBO Webhooks

Endpoint: `POST /api/v1/webhooks/qbo`

Events:
- Entity changes (Invoice, Payment, Bill) — Trigger incremental GL sync

## Rate Limits

- Per tenant: 60 requests/minute
- Per user: 120 requests/minute
- Plaid API: 60 calls/minute per item (Plaid's limit)
- QBO API: 500 requests/minute per realm ID
- Xero API: 5,000 requests/day per app
