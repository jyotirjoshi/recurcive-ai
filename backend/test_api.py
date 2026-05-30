"""
ReconcileAI — Final API Test
Tests all endpoints without triggering background SQLite writes.
Run with: python test_api.py
"""
import httpx, uuid, sys

BASE = 'http://localhost:8005'
ok = err = 0

def chk(label, r, key=None):
    global ok, err
    good = r.status_code < 300
    if good: ok += 1
    else: err += 1
    body = {}
    try: body = r.json()
    except: pass
    val = body.get(key, '') if key and isinstance(body, dict) else ''
    sym = 'OK  ' if good else 'FAIL'
    print(f'  {sym} [{r.status_code}] {label}' + (f'  {key}={val}' if val else ''))
    if not good:
        print(f'       {str(body)[:120]}')
    return body

print('=' * 55)
print('ReconcileAI API Test Suite')
print('=' * 55)

# ── Auth ──────────────────────────────────────────────────────────────────────
r = httpx.post(f'{BASE}/api/v1/auth/login',
               json={'email': 'admin@pinnacleaccounting.com', 'password': 'Demo@123!'},
               timeout=6)
d = chk('POST /auth/login', r, 'role')
H = {'Authorization': f'Bearer {d["access_token"]}'}

# ── System ────────────────────────────────────────────────────────────────────
chk('GET  /health',                              httpx.get(f'{BASE}/health', timeout=5))
chk('GET  /auth/me',                             httpx.get(f'{BASE}/api/v1/auth/me', headers=H, timeout=5), 'email')

# ── Dashboard & Clients ───────────────────────────────────────────────────────
chk('GET  /reconciliation/dashboard',            httpx.get(f'{BASE}/api/v1/reconciliation/dashboard', headers=H, timeout=5), 'total_clients')
clients = httpx.get(f'{BASE}/api/v1/clients', headers=H, timeout=5).json()
chk('GET  /clients',                             httpx.get(f'{BASE}/api/v1/clients', headers=H, timeout=5))
chk('GET  /reconciliation/clients',              httpx.get(f'{BASE}/api/v1/reconciliation/clients', headers=H, timeout=5))

# ── Branding ──────────────────────────────────────────────────────────────────
chk('GET  /branding',                            httpx.get(f'{BASE}/api/v1/branding', headers=H, timeout=5), 'primary_color')
chk('GET  /branding/public/pinnacle-accounting', httpx.get(f'{BASE}/api/v1/branding/public/pinnacle-accounting', timeout=5), 'firm_name')
chk('PUT  /branding',                            httpx.put(f'{BASE}/api/v1/branding', json={'primary_color': '#6366f1', 'portal_title': 'Test Portal'}, headers=H, timeout=5))

# ── Writeback ─────────────────────────────────────────────────────────────────
chk('GET  /journal-entries/templates',           httpx.get(f'{BASE}/api/v1/journal-entries/templates', headers=H, timeout=5))

# ── Audit Log ─────────────────────────────────────────────────────────────────
chk('GET  /reconciliation/audit-log',            httpx.get(f'{BASE}/api/v1/reconciliation/audit-log', headers=H, timeout=5))

# ── Client-specific ───────────────────────────────────────────────────────────
cid = clients[0]['id'] if clients else None
if cid:
    chk('GET  /clients/{id}',                    httpx.get(f'{BASE}/api/v1/clients/{cid}', headers=H, timeout=5), 'name')
    chk('GET  /clients/{id}/accounts',           httpx.get(f'{BASE}/api/v1/clients/{cid}/accounts', headers=H, timeout=5))
    chk('GET  /clients/{id}/transactions',       httpx.get(f'{BASE}/api/v1/clients/{cid}/transactions', headers=H, timeout=5))
    chk('GET  /reconciliation/flux/{id}',        httpx.get(f'{BASE}/api/v1/reconciliation/flux/{cid}', headers=H, timeout=5), 'period')
    chk('POST /reconciliation/enrich/{id}',      httpx.post(f'{BASE}/api/v1/reconciliation/enrich/{cid}', headers=H, timeout=5))

# ── Existing run ──────────────────────────────────────────────────────────────
recon_clients = httpx.get(f'{BASE}/api/v1/reconciliation/clients', headers=H, timeout=5).json()
in_review = [c for c in recon_clients if c.get('status') == 'in_review']
if in_review:
    # Get run ID from the reconciliation runs for this client
    r2 = httpx.get(f'{BASE}/api/v1/reconciliation/clients', headers=H, timeout=5)
    # Use the first client that has a run
    pass

# ── Mutations ─────────────────────────────────────────────────────────────────
slug = f'test-{uuid.uuid4().hex[:6]}'
chk('POST /auth/register',                       httpx.post(f'{BASE}/api/v1/auth/register', json={
    'firm_name': 'Test Firm', 'firm_slug': slug,
    'email': f'{slug}@test.com', 'password': 'Test@123!',
    'first_name': 'Test', 'last_name': 'User'
}, timeout=6), 'role')

chk('POST /clients',                             httpx.post(f'{BASE}/api/v1/clients', json={
    'name': 'New Test Client', 'platform': 'qbo',
    'auto_approve_threshold': 0.90
}, headers=H, timeout=5))

# ── Docs endpoint ─────────────────────────────────────────────────────────────
chk('GET  /docs',                                httpx.get(f'{BASE}/docs', timeout=5))

print()
print('=' * 55)
print(f'Results: {ok} passed, {err} failed')
print('=' * 55)
sys.exit(0 if err == 0 else 1)
