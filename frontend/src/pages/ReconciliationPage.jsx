import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  CheckCircle2, XCircle, RefreshCw, AlertTriangle, Loader2,
  ChevronRight, ArrowLeft, ArrowRight, Keyboard, Zap, Shield, FileCheck,
  TrendingUp, Clock, Brain, ChevronDown, ChevronUp, CheckCheck
} from 'lucide-react';
import { reconciliationApi, clientsApi } from '../services/api';
import FluxDashboard from '../components/reconciliation/FluxDashboard';
import toast from 'react-hot-toast';
import { FixedSizeList } from 'react-window';

// ── Confidence Badge ──────────────────────────────────────────────────────────
const ConfBadge = ({ score }) => {
  const pct = Math.round(score * 100);
  const color = score >= 0.9 ? 'var(--success)' : score >= 0.7 ? 'var(--warning)' : 'var(--error)';
  return (
    <span style={{
      padding: '2px 8px', borderRadius: '999px', fontSize: '0.72rem', fontWeight: 700,
      background: `${color}18`, color, border: `1px solid ${color}30`,
    }}>
      {pct}%
    </span>
  );
};

// ── Match Type Badge ──────────────────────────────────────────────────────────
const MatchTypeBadge = ({ type }) => {
  const map = {
    exact:     { label: 'EXACT',     color: 'var(--success)' },
    fuzzy:     { label: 'FUZZY',     color: 'var(--info)'    },
    composite: { label: 'COMPOSITE', color: 'var(--warning)'  },
    partial:   { label: 'PARTIAL',   color: 'var(--warning)'  },
    manual:    { label: 'MANUAL',    color: 'var(--primary)'  },
  };
  const { label, color } = map[type] || map.fuzzy;
  return (
    <span style={{
      padding: '1px 6px', borderRadius: '4px', fontSize: '0.65rem', fontWeight: 700,
      letterSpacing: '0.06em', background: `${color}18`, color, border: `1px solid ${color}30`,
    }}>
      {label}
    </span>
  );
};

// ── Transaction Mini ──────────────────────────────────────────────────────────
const TxnRow = ({ txn, side }) => {
  const amt = typeof txn.amount === 'number' ? txn.amount : parseFloat(txn.amount);
  const isPositive = amt >= 0;
  return (
    <div style={{
      padding: '0.5rem 0.75rem',
      background: 'var(--surface-2)',
      borderRadius: 'var(--radius)',
      border: '1px solid var(--border)',
      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
      marginBottom: '4px',
    }}>
      <div style={{ minWidth: 0 }}>
        <div style={{
          fontSize: '0.78rem', fontWeight: 500, color: 'var(--text-primary)',
          overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '260px',
        }}>
          {txn.description || txn.raw_description || '—'}
        </div>
        <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '2px' }}>
          {txn.date ? new Date(txn.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : '—'}
        </div>
      </div>
      <div style={{
        fontSize: '0.9rem', fontWeight: 700,
        color: isPositive ? 'var(--success)' : 'var(--text-primary)',
        flexShrink: 0, marginLeft: '0.75rem',
      }}>
        {isPositive ? '+' : ''}{new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(amt)}
      </div>
    </div>
  );
};

// ── Suggested Match Card ──────────────────────────────────────────────────────
const MatchCard = ({ match, onConfirm, onReject, decision }) => {
  const [expanded, setExpanded] = useState(false);
  const [swipeX, setSwipeX] = useState(0);
  const touchStartX = useRef(0);
  
  const isConfirmed = decision === 'confirm';
  const isRejected  = decision === 'reject';

  const handleTouchStart = (e) => {
    touchStartX.current = e.touches[0].clientX;
  };

  const handleTouchMove = (e) => {
    if (isConfirmed || isRejected) return;
    const diff = e.touches[0].clientX - touchStartX.current;
    // Limit swipe distance visually
    setSwipeX(Math.max(-150, Math.min(150, diff)));
  };

  const handleTouchEnd = () => {
    if (isConfirmed || isRejected) return;
    if (swipeX > 80) onConfirm(match.match_id);
    else if (swipeX < -80) onReject(match.match_id);
    setSwipeX(0);
  };

  return (
    <div 
      className={`match-card ${isConfirmed ? 'confirmed' : isRejected ? 'rejected' : ''}`}
      style={{ overflow: 'hidden', position: 'relative', padding: 0 }}
      onTouchStart={handleTouchStart}
      onTouchMove={handleTouchMove}
      onTouchEnd={handleTouchEnd}
    >
      {/* Swipe background indicators */}
      {swipeX > 0 && !isConfirmed && !isRejected && (
        <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: '100%', background: 'var(--success)', display: 'flex', alignItems: 'center', paddingLeft: '1.5rem', color: 'white', fontWeight: 700, borderRadius: 'var(--radius-md)' }}>
          <CheckCircle2 size={24} style={{ marginRight: '8px' }} /> Confirm
        </div>
      )}
      {swipeX < 0 && !isConfirmed && !isRejected && (
        <div style={{ position: 'absolute', right: 0, top: 0, bottom: 0, width: '100%', background: 'var(--error)', display: 'flex', alignItems: 'center', justifyContent: 'flex-end', paddingRight: '1.5rem', color: 'white', fontWeight: 700, borderRadius: 'var(--radius-md)' }}>
          Reject <XCircle size={24} style={{ marginLeft: '8px' }} />
        </div>
      )}

      <div style={{ 
        display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '0.75rem',
        transform: `translateX(${swipeX}px)`, transition: swipeX === 0 ? 'transform 0.2s ease' : 'none',
        background: 'var(--surface)', padding: '1rem', borderRadius: 'inherit', position: 'relative', zIndex: 1
      }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem', flexWrap: 'wrap' }}>
            <MatchTypeBadge type={match.match_type} />
            <ConfBadge score={match.confidence} />
            {match.notes && (
              <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>{match.notes}</span>
            )}
          </div>

          {/* Bank transactions */}
          <div style={{ marginTop: '0.5rem' }}>
            <div style={{ fontSize: '0.65rem', fontWeight: 600, color: 'var(--text-muted)', letterSpacing: '0.07em', textTransform: 'uppercase', marginBottom: '4px' }}>
              🏦 Bank
            </div>
            {match.bank_transactions?.map((t, i) => <TxnRow key={i} txn={t} side="bank" />)}
          </div>

          {/* GL transactions */}
          <div style={{ marginTop: '0.5rem' }}>
            <div style={{ fontSize: '0.65rem', fontWeight: 600, color: 'var(--text-muted)', letterSpacing: '0.07em', textTransform: 'uppercase', marginBottom: '4px' }}>
              📋 General Ledger
            </div>
            {match.gl_transactions?.map((t, i) => <TxnRow key={i} txn={t} side="gl" />)}
          </div>
        </div>

        {/* Action buttons */}
        {!isConfirmed && !isRejected && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', flexShrink: 0 }}>
            <button
              className="btn-success btn-sm"
              onClick={() => onConfirm(match.match_id)}
              title="Confirm match (Y)"
              style={{ display: 'flex', alignItems: 'center', gap: '4px' }}
            >
              <CheckCircle2 size={14} /> <kbd>Y</kbd>
            </button>
            <button
              className="btn-danger btn-sm"
              onClick={() => onReject(match.match_id)}
              title="Reject match (N)"
              style={{ display: 'flex', alignItems: 'center', gap: '4px' }}
            >
              <XCircle size={14} /> <kbd>N</kbd>
            </button>
          </div>
        )}

        {isConfirmed && (
          <span style={{ display: 'flex', alignItems: 'center', gap: '4px', color: 'var(--success)', fontWeight: 700, fontSize: '0.8rem', flexShrink: 0 }}>
            <CheckCircle2 size={16} /> Confirmed
          </span>
        )}
        {isRejected && (
          <span style={{ display: 'flex', alignItems: 'center', gap: '4px', color: 'var(--error)', fontWeight: 700, fontSize: '0.8rem', flexShrink: 0 }}>
            <XCircle size={16} /> Rejected
          </span>
        )}
      </div>
    </div>
  );
};

// ── Exception Card ────────────────────────────────────────────────────────────
const ExceptionCard = ({ exc, onResolve }) => {
  const [resolving, setResolving] = useState(false);
  const [notes, setNotes] = useState('');
  const [showForm, setShowForm] = useState(false);

  const catColors = {
    missing_gl_entry:   { color: 'var(--error)',   label: 'Missing GL Entry'   },
    missing_bank_entry: { color: 'var(--warning)', label: 'Missing Bank Entry' },
    amount_mismatch:    { color: 'var(--warning)', label: 'Amount Mismatch'    },
    duplicate:          { color: 'var(--error)',   label: 'Duplicate'          },
    timing_difference:  { color: 'var(--info)',    label: 'Timing Difference'  },
  };
  const cat = catColors[exc.type] || { color: 'var(--text-muted)', label: exc.type };

  const handleResolve = async (type) => {
    setResolving(true);
    try {
      await reconciliationApi.resolveException({ exception_id: exc.exception_id, resolution_type: type, notes });
      toast.success('Exception resolved');
      onResolve(exc.exception_id);
    } catch {
      toast.error('Failed to resolve exception');
    } finally {
      setResolving(false);
    }
  };

  if (exc.resolved) {
    return (
      <div className="card p-4" style={{ opacity: 0.5 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <CheckCircle2 size={16} color="var(--success)" />
          <span style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>{exc.description}</span>
          <span className="badge-success" style={{ marginLeft: 'auto' }}>Resolved</span>
        </div>
      </div>
    );
  }

  return (
    <div className="card p-4">
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '1rem', marginBottom: '0.75rem' }}>
        <div style={{ flex: 1 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.7rem', fontWeight: 700, letterSpacing: '0.07em', textTransform: 'uppercase', color: cat.color }}>
              {cat.label}
            </span>
            <span style={{
              fontSize: '0.68rem', fontWeight: 600, textTransform: 'uppercase',
              padding: '1px 6px', borderRadius: '4px',
              background: exc.severity === 'high' ? 'var(--error-bg)' : exc.severity === 'medium' ? 'var(--warning-bg)' : 'rgba(255,255,255,0.05)',
              color: exc.severity === 'high' ? 'var(--error)' : exc.severity === 'medium' ? 'var(--warning)' : 'var(--text-muted)',
            }}>
              {exc.severity}
            </span>
          </div>
          <p style={{ fontSize: '0.875rem', color: 'var(--text-primary)', lineHeight: 1.5 }}>{exc.description}</p>
          {exc.suggested_resolution && (
            <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '4px', fontStyle: 'italic' }}>
              💡 {exc.suggested_resolution}
            </p>
          )}

          {/* Linked txn */}
          {exc.bank_txn && (
            <div style={{ marginTop: '0.5rem' }}>
              <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginBottom: '3px', textTransform: 'uppercase', letterSpacing: '0.07em' }}>🏦 Bank</div>
              <TxnRow txn={exc.bank_txn} side="bank" />
            </div>
          )}
          {exc.gl_txn && (
            <div style={{ marginTop: '0.5rem' }}>
              <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginBottom: '3px', textTransform: 'uppercase', letterSpacing: '0.07em' }}>📋 GL</div>
              <TxnRow txn={exc.gl_txn} side="gl" />
            </div>
          )}
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexShrink: 0 }}>
          <button className="btn-secondary btn-sm" onClick={() => setShowForm(!showForm)}>
            {showForm ? 'Cancel' : 'Resolve'}
          </button>
        </div>
      </div>

      {showForm && (
        <div style={{
          padding: '0.875rem',
          background: 'var(--surface-2)',
          borderRadius: 'var(--radius)',
          border: '1px solid var(--border)',
        }}>
          <textarea
            className="input"
            style={{ marginBottom: '0.75rem', height: '72px', resize: 'vertical' }}
            placeholder="Resolution notes (optional)..."
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button className="btn-primary btn-sm" disabled={resolving} onClick={() => handleResolve('mark_reconciling')}>
              {resolving ? <Loader2 size={13} className="animate-spin" /> : <CheckCircle2 size={13} />}
              Mark Reconciling
            </button>
            <button className="btn-secondary btn-sm" disabled={resolving} onClick={() => handleResolve('create_je')}>
              Create JE
            </button>
            <button className="btn-ghost btn-sm" disabled={resolving} onClick={() => handleResolve('ignore')}>
              Ignore
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

// ── Balance Statement ─────────────────────────────────────────────────────────
const BalanceStatement = ({ statement }) => {
  if (!statement) return null;
  const diff = statement.difference || 0;
  const balanced = Math.abs(diff) < 0.01;
  const fmt = (n) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(n);

  return (
    <div className="card p-5">
      <h3 style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)', marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <Shield size={16} color="var(--primary)" /> Balance Reconciliation Statement
      </h3>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
        <div style={{ padding: '1rem', background: 'var(--surface-2)', borderRadius: 'var(--radius)', border: '1px solid var(--border)' }}>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: '0.5rem' }}>🏦 Bank Balance</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 800, color: 'var(--text-primary)' }}>{fmt(statement.bank_balance)}</div>
        </div>
        <div style={{ padding: '1rem', background: 'var(--surface-2)', borderRadius: 'var(--radius)', border: '1px solid var(--border)' }}>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: '0.5rem' }}>📋 Book Balance (GL)</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 800, color: 'var(--text-primary)' }}>{fmt(statement.book_balance)}</div>
        </div>
      </div>
      <div style={{
        padding: '0.875rem 1rem',
        borderRadius: 'var(--radius)',
        background: balanced ? 'var(--success-bg)' : 'var(--error-bg)',
        border: balanced ? '1px solid rgba(16,185,129,0.3)' : '1px solid rgba(244,63,94,0.3)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem' }}>
          {balanced
            ? <CheckCircle2 size={18} color="var(--success)" />
            : <AlertTriangle size={18} color="var(--error)" />
          }
          <span style={{ fontWeight: 700, color: balanced ? 'var(--success)' : 'var(--error)' }}>
            {balanced ? 'Balanced — Ready to Approve' : `Difference: ${fmt(Math.abs(diff))}`}
          </span>
        </div>
        {!balanced && (
          <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
            {statement.unmatched_bank} bank · {statement.unmatched_gl} GL unmatched
          </span>
        )}
      </div>
    </div>
  );
};

// ── Start Run Modal ───────────────────────────────────────────────────────────
const StartRunModal = ({ clients, onClose, onStarted }) => {
  const [clientId, setClientId] = useState(clients[0]?.id || '');
  const [periodStart, setPeriodStart] = useState('2024-04-01');
  const [periodEnd, setPeriodEnd] = useState('2024-04-30');
  const [loading, setLoading] = useState(false);

  const handleStart = async (e) => {
    e.preventDefault();
    if (!clientId) return toast.error('Select a client');
    setLoading(true);
    try {
      const res = await reconciliationApi.start({
        client_id: clientId,
        period_start: new Date(periodStart).toISOString(),
        period_end: new Date(periodEnd).toISOString(),
      });
      toast.success('Reconciliation started! AI is matching transactions...');
      onStarted(res.data.run_id);
      onClose();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to start reconciliation');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal">
        <div style={{ padding: '1.5rem' }}>
          <h2 style={{ fontWeight: 700, fontSize: '1.1rem', color: 'var(--text-primary)', marginBottom: '0.25rem' }}>
            Start AI Reconciliation
          </h2>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '1.5rem' }}>
            The AI engine will run Levels 1–3 matching automatically
          </p>
          <form onSubmit={handleStart} style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
            <div>
              <label className="label">Client *</label>
              <select className="select" value={clientId} onChange={(e) => setClientId(e.target.value)} required>
                <option value="">Select client...</option>
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
              <div>
                <label className="label">Period Start *</label>
                <input type="date" className="input" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} required />
              </div>
              <div>
                <label className="label">Period End *</label>
                <input type="date" className="input" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} required />
              </div>
            </div>
            <div style={{
              padding: '0.75rem 1rem',
              background: 'rgba(99,102,241,0.08)',
              border: '1px solid rgba(99,102,241,0.2)',
              borderRadius: 'var(--radius)',
              display: 'flex', alignItems: 'center', gap: '0.625rem',
            }}>
              <Brain size={16} color="var(--primary)" style={{ flexShrink: 0 }} />
              <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                AI will run <strong>Exact → Fuzzy → Composite</strong> matching and generate
                a ready-to-review package with confidence scores.
              </div>
            </div>
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <button type="button" onClick={onClose} className="btn-secondary" style={{ flex: 1 }}>Cancel</button>
              <button type="submit" className="btn-primary" style={{ flex: 1 }} disabled={loading}>
                {loading ? <Loader2 size={16} className="animate-spin" /> : <Zap size={16} />}
                {loading ? 'Starting...' : 'Run AI Matching'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

// ── Review Workflow ───────────────────────────────────────────────────────────
const ReviewWorkflow = ({ runId, onApproved }) => {
  const qc = useQueryClient();
  const [tab, setTab] = useState('suggested');
  const [decisions, setDecisions] = useState({});
  const [resolvedExcs, setResolvedExcs] = useState(new Set());
  const [approving, setApproving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [currentIdx, setCurrentIdx] = useState(0);

  const { data: pkg, isLoading, error } = useQuery({
    queryKey: ['recon-package', runId],
    queryFn: () => reconciliationApi.getPackage(runId).then((r) => r.data),
    refetchInterval: 5000,
    enabled: !!runId,
  });

  // Keyboard shortcuts
  const suggested = pkg?.suggested_matches || [];
  const handleDecision = useCallback((matchId, decision) => {
    setDecisions((prev) => ({ ...prev, [matchId]: decision }));
  }, []);

  useEffect(() => {
    const handler = (e) => {
      if (tab !== 'suggested' || suggested.length === 0) return;
      const current = suggested[currentIdx];
      if (!current) return;
      if (e.key === 'y' || e.key === 'Y') {
        handleDecision(current.match_id, 'confirm');
        setCurrentIdx((i) => Math.min(i + 1, suggested.length - 1));
      } else if (e.key === 'n' || e.key === 'N') {
        handleDecision(current.match_id, 'reject');
        setCurrentIdx((i) => Math.min(i + 1, suggested.length - 1));
      } else if (e.key === 'ArrowDown' || e.key === 'j') {
        setCurrentIdx((i) => Math.min(i + 1, suggested.length - 1));
      } else if (e.key === 'ArrowUp' || e.key === 'k') {
        setCurrentIdx((i) => Math.max(i - 1, 0));
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [tab, suggested, currentIdx, handleDecision]);

  const handleSubmitDecisions = async () => {
    const confirmations = Object.entries(decisions).map(([matchId, decision]) => ({
      match_id: matchId,
      confirmed: decision === 'confirm',
    }));
    if (confirmations.length === 0) return toast.error('No decisions to submit');
    setSubmitting(true);
    try {
      const res = await reconciliationApi.confirmMatches(confirmations);
      toast.success(`✅ ${res.data.confirmed} confirmed, ${res.data.rejected} rejected`);
      qc.invalidateQueries(['recon-package', runId]);
      setDecisions({});
    } catch {
      toast.error('Failed to submit decisions');
    } finally {
      setSubmitting(false);
    }
  };

  const handleApprove = async () => {
    setApproving(true);
    try {
      await reconciliationApi.approve(runId);
      toast.success('🎉 Reconciliation approved! Certificate generated.');
      onApproved?.();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Cannot approve yet');
    } finally {
      setApproving(false);
    }
  };

  if (isLoading) return (
    <div style={{ padding: '3rem', textAlign: 'center' }}>
      <Loader2 size={32} className="animate-spin" style={{ color: 'var(--primary)', margin: '0 auto 1rem', display: 'block' }} />
      <div style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>
        AI is processing transactions...
      </div>
    </div>
  );

  if (error) return (
    <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--error)' }}>
      Failed to load reconciliation package. Please try again.
    </div>
  );

  const autoMatched = pkg?.auto_matched || [];
  const exceptions = pkg?.exceptions || [];
  const unresolvedExc = exceptions.filter((e) => !e.resolved && !resolvedExcs.has(e.exception_id));
  const pendingDecisions = Object.keys(decisions).length;
  const canApprove = unresolvedExc.length === 0 && pkg?.can_approve;

  const tabs = [
    { id: 'suggested',  label: 'Suggested',   count: suggested.length,    icon: Zap          },
    { id: 'auto',       label: 'Auto-Matched', count: autoMatched.length,  icon: CheckCheck   },
    { id: 'exceptions', label: 'Exceptions',   count: unresolvedExc.length, icon: AlertTriangle },
    { id: 'balance',    label: 'Balance',      count: null,                icon: Shield       },
    { id: 'flux',       label: 'Flux Analysis', count: null,               icon: TrendingUp   },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Stats strip */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '0.75rem' }}>
        {[
          { label: 'Bank Txns',    value: pkg?.auto_matched?.length + suggested.length + exceptions.filter(e=>e.bank_txn).length || 0, color: 'var(--primary)' },
          { label: 'Auto-Matched', value: autoMatched.length, color: 'var(--success)' },
          { label: 'Need Review',  value: suggested.length,   color: 'var(--warning)' },
          { label: 'Exceptions',   value: unresolvedExc.length, color: 'var(--error)'   },
        ].map(({ label, value, color }) => (
          <div key={label} className="card p-4" style={{ textAlign: 'center' }}>
            <div style={{ fontSize: '1.5rem', fontWeight: 800, color }}>{value}</div>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</div>
          </div>
        ))}
      </div>

      {/* Keyboard shortcut hint (suggested tab) */}
      {tab === 'suggested' && suggested.length > 0 && (
        <div style={{
          padding: '0.625rem 1rem',
          background: 'rgba(99,102,241,0.08)',
          border: '1px solid rgba(99,102,241,0.2)',
          borderRadius: 'var(--radius)',
          display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap',
        }}>
          <Keyboard size={14} color="var(--primary)" />
          <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
            Keyboard shortcuts: <kbd>Y</kbd> Confirm · <kbd>N</kbd> Reject · <kbd>↑↓</kbd> Navigate
          </span>
          {currentIdx < suggested.length && (
            <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginLeft: 'auto' }}>
              {currentIdx + 1} / {suggested.length}
            </span>
          )}
        </div>
      )}

      {/* Tabs */}
      <div className="tab-bar">
        {tabs.map(({ id, label, count, icon: Icon }) => (
          <button key={id} className={`tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
            <Icon size={14} />
            {label}
            {count !== null && count > 0 && (
              <span style={{
                padding: '1px 7px', borderRadius: '999px', fontSize: '0.68rem', fontWeight: 700,
                background: tab === id ? 'var(--primary)' : 'var(--surface-3)',
                color: tab === id ? 'white' : 'var(--text-secondary)',
              }}>
                {count}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {tab === 'suggested' && (
        <div>
          {suggested.length === 0 ? (
            <div className="card" style={{ padding: '3rem', textAlign: 'center' }}>
              <CheckCircle2 size={40} color="var(--success)" style={{ margin: '0 auto 1rem', display: 'block' }} />
              <div style={{ color: 'var(--text-secondary)', fontWeight: 600 }}>All suggestions reviewed!</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {suggested.map((match, i) => (
                <div key={match.match_id}
                  style={{ outline: i === currentIdx ? '2px solid var(--primary)' : 'none', borderRadius: 'var(--radius-lg)' }}
                  onClick={() => setCurrentIdx(i)}
                >
                  <MatchCard
                    match={match}
                    decision={decisions[match.match_id]}
                    onConfirm={(id) => handleDecision(id, 'confirm')}
                    onReject={(id) => handleDecision(id, 'reject')}
                  />
                </div>
              ))}
            </div>
          )}

          {pendingDecisions > 0 && (
            <button
              className="btn-primary"
              style={{ width: '100%', marginTop: '1rem', justifyContent: 'center' }}
              onClick={handleSubmitDecisions}
              disabled={submitting}
            >
              {submitting ? <Loader2 size={16} className="animate-spin" /> : <CheckCheck size={16} />}
              Submit {pendingDecisions} Decision{pendingDecisions !== 1 ? 's' : ''}
            </button>
          )}
        </div>
      )}

      {tab === 'auto' && (
        <div>
          <div style={{ marginBottom: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <CheckCheck size={16} color="var(--success)" />
            <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
              These {autoMatched.length} matches were auto-confirmed (≥90% confidence). Spot-check if needed.
            </span>
          </div>
          <div style={{ height: '400px', width: '100%', marginTop: '1rem' }}>
            <FixedSizeList
              height={400}
              width="100%"
              itemCount={autoMatched.length}
              itemSize={140}
            >
              {({ index, style }) => {
                const match = autoMatched[index];
                return (
                  <div style={{ ...style, paddingBottom: '0.75rem' }}>
                    <MatchCard match={match} decision="confirm" onConfirm={() => {}} onReject={() => {}} />
                  </div>
                );
              }}
            </FixedSizeList>
          </div>
        </div>
      )}

      {tab === 'exceptions' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {exceptions.length === 0 ? (
            <div className="card" style={{ padding: '3rem', textAlign: 'center' }}>
              <CheckCircle2 size={40} color="var(--success)" style={{ margin: '0 auto 1rem', display: 'block' }} />
              <div style={{ color: 'var(--text-secondary)', fontWeight: 600 }}>No exceptions!</div>
            </div>
          ) : (
            exceptions.map((exc) => (
              <ExceptionCard
                key={exc.exception_id}
                exc={exc}
                onResolve={(id) => setResolvedExcs((prev) => new Set([...prev, id]))}
              />
            ))
          )}
        </div>
      )}

      {tab === 'balance' && <BalanceStatement statement={pkg?.balance_statement} />}

      {tab === 'flux' && pkg && (
        <FluxDashboard clientId={pkg.client_id} />
      )}

      {/* Approve Button */}
      <div style={{
        padding: '1.25rem',
        background: canApprove ? 'rgba(16,185,129,0.08)' : 'var(--surface-2)',
        border: `1px solid ${canApprove ? 'rgba(16,185,129,0.25)' : 'var(--border)'}`,
        borderRadius: 'var(--radius-lg)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '1rem',
      }}>
        <div>
          <div style={{ fontWeight: 700, fontSize: '0.95rem', color: canApprove ? 'var(--success)' : 'var(--text-secondary)', marginBottom: '2px' }}>
            {canApprove ? '✅ Ready for Final Approval' : '⏳ Complete all steps before approval'}
          </div>
          <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
            {unresolvedExc.length > 0
              ? `${unresolvedExc.length} exception${unresolvedExc.length !== 1 ? 's' : ''} must be resolved`
              : pkg?.requires_reviewer
                ? 'This user does not have approver role'
                : 'All conditions met — ready to sign off'}
          </div>
        </div>
        <button
          className="btn-success"
          disabled={!canApprove || approving}
          onClick={handleApprove}
        >
          {approving ? <Loader2 size={16} className="animate-spin" /> : <FileCheck size={16} />}
          {approving ? 'Approving...' : 'Approve & Generate Certificate'}
        </button>
      </div>
    </div>
  );
};

// ── Main Reconciliation Page ──────────────────────────────────────────────────
export default function ReconciliationPage() {
  const navigate = useNavigate();
  const [showStart, setShowStart] = useState(false);
  const [activeRunId, setActiveRunId] = useState(null);

  const { data: clients = [] } = useQuery({
    queryKey: ['clients-list'],
    queryFn: () => clientsApi.list().then((r) => r.data),
  });

  const { data: reconClients = [] } = useQuery({
    queryKey: ['recon-clients'],
    queryFn: () => reconciliationApi.getClients().then((r) => r.data),
    refetchInterval: activeRunId ? 5000 : 30000,
  });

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
            Reconciliations
          </h1>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            AI-powered matching across Levels 1–3
          </p>
        </div>
        <button className="btn-primary" onClick={() => setShowStart(true)}>
          <Zap size={16} /> New Reconciliation
        </button>
      </div>

      <div style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
        {/* Active review */}
        {activeRunId && (
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem' }}>
              <button
                className="btn-ghost btn-sm"
                onClick={() => setActiveRunId(null)}
                style={{ display: 'flex', alignItems: 'center', gap: '4px' }}
              >
                <ArrowLeft size={14} /> Back
              </button>
              <h2 style={{ fontWeight: 700, fontSize: '1rem', color: 'var(--text-primary)' }}>
                Review Package — Run {activeRunId.slice(0, 8)}…
              </h2>
              <span className="dot dot-success dot-pulse" />
            </div>
            <ReviewWorkflow runId={activeRunId} onApproved={() => setActiveRunId(null)} />
          </div>
        )}

        {/* Client reconciliation status table */}
        {!activeRunId && (
          <div>
            <h2 style={{ fontWeight: 700, fontSize: '1.05rem', color: 'var(--text-primary)', marginBottom: '1rem' }}>
              Client Status
            </h2>
            {reconClients.length === 0 ? (
              <div className="card" style={{ padding: '3rem', textAlign: 'center' }}>
                <RefreshCw size={40} color="var(--text-muted)" style={{ margin: '0 auto 1rem', display: 'block' }} />
                <h3 style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>No reconciliations yet</h3>
                <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginBottom: '1.5rem' }}>
                  Start your first AI reconciliation run
                </p>
                <button className="btn-primary" onClick={() => setShowStart(true)}>
                  <Zap size={16} /> Start Now
                </button>
              </div>
            ) : (
              <div className="table-wrapper">
                <table>
                  <thead>
                    <tr>
                      <th>Client</th>
                      <th>Status</th>
                      <th>Match Rate</th>
                      <th>Exceptions</th>
                      <th>Last Run</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {reconClients.map((client) => (
                      <tr key={client.client_id}>
                        <td style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{client.client_name}</td>
                        <td>
                          <span className={
                            client.status === 'complete' ? 'badge-success' :
                            client.status === 'in_review' ? 'badge-info' : 'badge-muted'
                          }>
                            {client.status ? client.status.replace('_', ' ') : 'Pending'}
                          </span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                            <div className="progress-bar" style={{ width: 80 }}>
                              <div className="progress-fill" style={{ width: `${client.match_rate}%` }} />
                            </div>
                            <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{client.match_rate}%</span>
                          </div>
                        </td>
                        <td>
                          {client.exception_count > 0 ? (
                            <span style={{ display: 'flex', alignItems: 'center', gap: '4px', color: 'var(--warning)', fontSize: '0.875rem' }}>
                              <AlertTriangle size={13} /> {client.exception_count}
                            </span>
                          ) : (
                            <span style={{ color: 'var(--success)', fontSize: '0.875rem' }}>✓ None</span>
                          )}
                        </td>
                        <td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                          {client.last_reconciled
                            ? new Date(client.last_reconciled).toLocaleDateString()
                            : '—'}
                        </td>
                        <td>
                          <button
                            className="btn-primary btn-sm"
                            onClick={() => setShowStart(true)}
                          >
                            Review <ArrowRight size={13} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {showStart && (
        <StartRunModal
          clients={clients}
          onClose={() => setShowStart(false)}
          onStarted={(runId) => { setActiveRunId(runId); setShowStart(false); }}
        />
      )}
    </div>
  );
}
