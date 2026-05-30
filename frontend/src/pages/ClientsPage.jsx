import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import {
  Users, Plus, Search, RefreshCw, Building2,
  ArrowRight, Loader2, CheckCircle2, AlertTriangle,
  ChevronDown, X, BarChart2
} from 'lucide-react';
import { clientsApi } from '../services/api';
import toast from 'react-hot-toast';

const PLATFORMS = [
  { value: 'qbo',  label: 'QuickBooks Online' },
  { value: 'xero', label: 'Xero' },
];

const INDUSTRIES = [
  'Technology', 'Retail', 'Professional Services', 'Hospitality',
  'Real Estate', 'Healthcare', 'Construction', 'Manufacturing',
  'Finance', 'Non-Profit', 'Other',
];

// ── Add Client Modal ──────────────────────────────────────────────────────────
const AddClientModal = ({ onClose, onSuccess }) => {
  const [form, setForm] = useState({
    name: '', industry: '', platform: 'qbo',
    auto_approve_threshold: 0.90,
  });
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await clientsApi.create(form);
      toast.success(`Client "${form.name}" created`);
      onSuccess();
      onClose();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create client');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal">
        <div style={{ padding: '1.5rem 1.5rem 0' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
            <div>
              <h2 style={{ fontWeight: 700, fontSize: '1.1rem', color: 'var(--text-primary)' }}>Add New Client</h2>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                Set up AI reconciliation for a new accounting client
              </p>
            </div>
            <button onClick={onClose} className="btn-ghost btn-sm" style={{ padding: '6px' }}>
              <X size={18} />
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} style={{ padding: '0 1.5rem 1.5rem', display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
          <div>
            <label className="label">Client / Business Name *</label>
            <input className="input" required placeholder="e.g. Apex Tech Solutions"
              value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
            <div>
              <label className="label">Accounting Platform *</label>
              <select className="select" value={form.platform}
                onChange={(e) => setForm({ ...form, platform: e.target.value })}>
                {PLATFORMS.map((p) => (
                  <option key={p.value} value={p.value}>{p.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Industry</label>
              <select className="select" value={form.industry}
                onChange={(e) => setForm({ ...form, industry: e.target.value })}>
                <option value="">Select industry</option>
                {INDUSTRIES.map((i) => <option key={i} value={i}>{i}</option>)}
              </select>
            </div>
          </div>

          <div>
            <label className="label">
              Auto-Approve Threshold — {Math.round(form.auto_approve_threshold * 100)}%
            </label>
            <input type="range" min={0.7} max={1.0} step={0.01}
              value={form.auto_approve_threshold}
              onChange={(e) => setForm({ ...form, auto_approve_threshold: parseFloat(e.target.value) })}
              style={{ width: '100%', accentColor: 'var(--primary)' }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '4px' }}>
              <span>70% (more suggestions)</span>
              <span>100% (fewer reviews)</span>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '0.5rem' }}>
            <button type="button" onClick={onClose} className="btn-secondary" style={{ flex: 1 }}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" style={{ flex: 1 }} disabled={loading}>
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
              {loading ? 'Creating...' : 'Add Client'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

// ── Client Row ────────────────────────────────────────────────────────────────
const ClientRow = ({ client }) => {
  const navigate = useNavigate();

  const statusMap = {
    pending:   { label: 'Pending',   class: 'badge-muted'   },
    in_review: { label: 'In Review', class: 'badge-info'    },
    complete:  { label: 'Complete',  class: 'badge-success' },
  };
  const st = statusMap[client.reconciliation_status] || statusMap.pending;
  const matchPct = 0;
  const fillColor = matchPct >= 90 ? 'var(--success)' : matchPct >= 60 ? 'var(--warning)' : 'var(--error)';

  return (
    <tr style={{ cursor: 'pointer' }} onClick={() => navigate(`/clients/${client.id}`)}>
      <td>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{
            width: 36, height: 36, borderRadius: '9px', flexShrink: 0,
            background: 'linear-gradient(135deg, var(--primary), var(--primary-dark))',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: '0.75rem', fontWeight: 700, color: 'white',
          }}>
            {client.name[0]}
          </div>
          <div>
            <div style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '0.875rem' }}>{client.name}</div>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{client.industry || 'No industry'}</div>
          </div>
        </div>
      </td>
      <td>
        <span style={{
          padding: '0.2rem 0.75rem', borderRadius: '999px', fontSize: '0.72rem', fontWeight: 600,
          background: client.platform === 'qbo' ? 'rgba(42,100,246,0.12)' : 'rgba(19,183,131,0.12)',
          color: client.platform === 'qbo' ? '#6493f9' : '#13b883',
          border: client.platform === 'qbo' ? '1px solid rgba(42,100,246,0.25)' : '1px solid rgba(19,183,131,0.25)',
        }}>
          {client.platform === 'qbo' ? 'QuickBooks' : 'Xero'}
        </span>
      </td>
      <td><span className={st.class}>{st.label}</span></td>
      <td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
        {client.bank_account_count} account{client.bank_account_count !== 1 ? 's' : ''}
      </td>
      <td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
        {client.last_reconciled_at
          ? new Date(client.last_reconciled_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
          : '—'}
      </td>
      <td>
        <button
          className="btn-ghost btn-sm"
          style={{ display: 'flex', alignItems: 'center', gap: '4px', color: 'var(--primary)' }}
          onClick={(e) => { e.stopPropagation(); navigate(`/reconcile`); }}
        >
          Open <ArrowRight size={13} />
        </button>
      </td>
    </tr>
  );
};

// ── Main ──────────────────────────────────────────────────────────────────────
export default function ClientsPage() {
  const qc = useQueryClient();
  const [showModal, setShowModal] = useState(false);
  const [search, setSearch] = useState('');

  const { data: clients = [], isLoading } = useQuery({
    queryKey: ['clients'],
    queryFn: () => clientsApi.list().then((r) => r.data),
  });

  const filtered = clients.filter((c) =>
    c.name?.toLowerCase().includes(search.toLowerCase()) ||
    c.industry?.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div style={{ height: '100%' }}>
      {/* Header */}
      <div style={{
        padding: '1.5rem 2rem',
        borderBottom: '1px solid var(--border)',
        background: 'var(--surface)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
      }}>
        <div>
          <h1 style={{ fontWeight: 800, fontSize: '1.35rem', color: 'var(--text-primary)', marginBottom: '2px' }}>
            Clients
          </h1>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            {clients.length} client{clients.length !== 1 ? 's' : ''} managed
          </p>
        </div>
        <button className="btn-primary" onClick={() => setShowModal(true)}>
          <Plus size={16} /> Add Client
        </button>
      </div>

      <div style={{ padding: '2rem' }}>
        {/* Search */}
        <div style={{ position: 'relative', maxWidth: '380px', marginBottom: '1.5rem' }}>
          <Search size={15} style={{ position: 'absolute', left: '0.875rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
          <input
            className="input"
            style={{ paddingLeft: '2.5rem' }}
            placeholder="Search clients..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {/* Table */}
        {isLoading ? (
          <div style={{ textAlign: 'center', padding: '4rem' }}>
            <Loader2 size={32} className="animate-spin" style={{ color: 'var(--primary)', margin: '0 auto' }} />
          </div>
        ) : filtered.length === 0 ? (
          <div className="card" style={{ padding: '4rem', textAlign: 'center' }}>
            <Building2 size={48} color="var(--text-muted)" style={{ margin: '0 auto 1rem' }} />
            <h3 style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
              {search ? 'No clients match your search' : 'No clients yet'}
            </h3>
            <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginBottom: '1.5rem' }}>
              {search ? 'Try a different search term' : 'Add your first client to start reconciling'}
            </p>
            {!search && (
              <button className="btn-primary" onClick={() => setShowModal(true)}>
                <Plus size={16} /> Add First Client
              </button>
            )}
          </div>
        ) : (
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Platform</th>
                  <th>Status</th>
                  <th>Accounts</th>
                  <th>Last Reconciled</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((client) => (
                  <ClientRow key={client.id} client={client} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showModal && (
        <AddClientModal
          onClose={() => setShowModal(false)}
          onSuccess={() => qc.invalidateQueries(['clients'])}
        />
      )}
    </div>
  );
}
