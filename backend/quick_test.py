"""Quick endpoint test — writes results to results.txt"""
import httpx, uuid, sys

BASE = 'http://localhost:8005'
lines = []

def chk(label, fn):
    try:
        r = fn()
        ok = r.status_code < 300
        body = {}
        try: body = r.json()
        except: pass
        lines.append(f'{"OK  " if ok else "FAIL"} [{r.status_code}] {label}')
        if not ok:
            lines.append(f'     {str(body)[:100]}')
        return body
    except httpx.TimeoutException:
        lines.append(f'TIMEOUT {label}')
        return {}
    except Exception as e:
        lines.append(f'ERROR   {label}: {str(e)[:80]}')
        return {}

# Login
r = httpx.post(f'{BASE}/api/v1/auth/login',
    json={'email':'admin@pinnacleaccounting.com','password':'Demo@123!'}, timeout=6)
d = r.json()
H = {'Authorization': f'Bearer {d["access_token"]}'}
lines.append(f'OK   [200] POST /auth/login  role={d.get("role")}')

# Get clients
clients = httpx.get(f'{BASE}/api/v1/clients', headers=H, timeout=5).json()
cid = clients[0]['id'] if clients else None

# All endpoints
chk('GET  /health',                lambda: httpx.get(f'{BASE}/health', timeout=4))
chk('GET  /auth/me',               lambda: httpx.get(f'{BASE}/api/v1/auth/me', headers=H, timeout=4))
chk('GET  /dashboard',             lambda: httpx.get(f'{BASE}/api/v1/reconciliation/dashboard', headers=H, timeout=4))
chk('GET  /clients',               lambda: httpx.get(f'{BASE}/api/v1/clients', headers=H, timeout=4))
chk('GET  /recon/clients',         lambda: httpx.get(f'{BASE}/api/v1/reconciliation/clients', headers=H, timeout=4))
chk('GET  /branding',              lambda: httpx.get(f'{BASE}/api/v1/branding', headers=H, timeout=4))
chk('GET  /branding/public',       lambda: httpx.get(f'{BASE}/api/v1/branding/public/pinnacle-accounting', timeout=4))
chk('PUT  /branding',              lambda: httpx.put(f'{BASE}/api/v1/branding', json={'primary_color':'#6366f1'}, headers=H, timeout=4))
chk('GET  /je/templates',          lambda: httpx.get(f'{BASE}/api/v1/journal-entries/templates', headers=H, timeout=4))
chk('GET  /audit-log',             lambda: httpx.get(f'{BASE}/api/v1/reconciliation/audit-log', headers=H, timeout=4))

if cid:
    chk('GET  /clients/id',        lambda: httpx.get(f'{BASE}/api/v1/clients/{cid}', headers=H, timeout=4))
    chk('GET  /accounts',          lambda: httpx.get(f'{BASE}/api/v1/clients/{cid}/accounts', headers=H, timeout=4))
    chk('GET  /transactions',      lambda: httpx.get(f'{BASE}/api/v1/clients/{cid}/transactions', headers=H, timeout=4))
    chk('GET  /flux',              lambda: httpx.get(f'{BASE}/api/v1/reconciliation/flux/{cid}', headers=H, timeout=4))
    chk('POST /enrich',            lambda: httpx.post(f'{BASE}/api/v1/reconciliation/enrich/{cid}', headers=H, timeout=4))

slug = f'firm-{uuid.uuid4().hex[:6]}'
chk('POST /register',              lambda: httpx.post(f'{BASE}/api/v1/auth/register', json={
    'firm_name':'Test','firm_slug':slug,'email':f'{slug}@t.com',
    'password':'Test@123!','first_name':'T','last_name':'U'}, timeout=6))
chk('POST /clients',               lambda: httpx.post(f'{BASE}/api/v1/clients',
    json={'name':'Test Client','platform':'qbo'}, headers=H, timeout=4))
chk('GET  /docs',                  lambda: httpx.get(f'{BASE}/docs', timeout=4))

# Summary
ok  = sum(1 for l in lines if l.startswith('OK'))
fail = sum(1 for l in lines if l.startswith('FAIL') or l.startswith('TIMEOUT') or l.startswith('ERROR'))

lines.append('')
lines.append('=' * 50)
lines.append(f'TOTAL: {ok} passed, {fail} failed')
lines.append('=' * 50)

# Write to file (avoids Git Bash stdout hang)
with open('results.txt', 'w') as f:
    f.write('\n'.join(lines))

sys.exit(0 if fail == 0 else 1)
