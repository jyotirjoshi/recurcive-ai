import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  Users, Clock, CheckCircle2, TrendingUp, ArrowRight,
  Loader2, AlertTriangle, RefreshCw, Zap, BarChart2,
  ChevronRight, Calendar, Activity
} from 'lucide-react';
import { reconciliationApi } from '../services/api';

// ── Stat Card ─────────────────────────────────────────────────────────────────
const StatCard = ({ icon: Icon, label, value, sub, color, trend }) => (
  <div className="stat-card" style={{ cursor: 'default' }}>
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
      <div style={{
        width: 40, height: 40, borderRadius: '10px', flexShrink: 0,
        background: `${color}18`,
        border: `1px solid ${color}30`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <Icon size={18} color={color} />
      </div>
      {trend !== undefined && (
        <span style={{
          fontSize: '0.72rem', fontWeight: 600, color: trend >= 0 ? 'var(--success)' : 'var(--error)',
          background: trend >= 0 ? 'var(--success-bg)' : 'var(--error-bg)',
          padding: '2px 8px', borderRadius: '999px',
        }}>
          {trend >= 0 ? '↑' : '↓'} {Math.abs(trend)}%
        </span>
      )}
    </div>
    <div>
      <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', fontWeight: 500, marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
        {label}
      </div>
      <div style={{ fontSize: '2rem', fontWeight: 800, color: 'var(--text-primary)', lineHeight: 1 }}>
        {value}
      </div>
      {sub && (
        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '4px' }}>
          {sub}
        </div>
      )}
    </div>
  </div>
);

// ── Client Card ───────────────────────────────────────────────────────────────
const ClientCard = ({ client }) => {
  const navigate = useNavigate();

  const statusMap = {
    pending:   { label: 'Pending',   class: 'badge-muted'   },
    in_review: { label: 'In Review', class: 'badge-info'    },
    complete:  { label: 'Complete',  class: 'badge-success' },
  };
  const st = statusMap[client.status] || statusMap.pending;

  const matchPct = client.match_rate || 0;
  const fillColor = matchPct >= 90 ? 'var(--success)' : matchPct >= 70 ? 'var(--warning)' : 'var(--error)';

  return (
    <div className="card-hover p-5" onClick={() => navigate(`/reconcile`)}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.875rem' }}>
        <div>
          <h3 style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)', marginBottom: '2px' }}>
            {client.client_name}
          </h3>
          <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
            {client.account_names?.slice(0, 1).join(', ') || 'No accounts'}
          </p>
        </div>
        <span className={st.class}>{st.label}</span>
      </div>

      {/* Match Rate Progress */}
      <div style={{ marginBottom: '0.875rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Match Rate
          </span>
          <span style={{ fontSize: '0.82rem', fontWeight: 700, color: fillColor }}>
            {matchPct.toFixed(1)}%
          </span>
        </div>
        <div className="progress-bar">
          <div className="progress-fill" style={{ width: `${matchPct}%`, background: fillColor }} />
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', gap: '1rem' }}>
          {client.exception_count > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
              <AlertTriangle size={13} color="var(--warning)" />
              <span style={{ fontSize: '0.78rem', color: 'var(--warning)', fontWeight: 600 }}>
                {client.exception_count} exceptions
              </span>
            </div>
          )}
          {client.last_reconciled && (
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
              <Calendar size={11} />
              {new Date(client.last_reconciled).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
            </div>
          )}
        </div>
        <ChevronRight size={16} color="var(--text-muted)" />
      </div>
    </div>
  );
};

// ── Skeleton ──────────────────────────────────────────────────────────────────
const SkeletonCard = () => (
  <div className="card p-5" style={{ display: 'flex', flexDirection: 'column', gap: '0.875rem' }}>
    <div className="skeleton" style={{ height: 40, width: '60%' }} />
    <div className="skeleton" style={{ height: 20, width: '40%' }} />
    <div className="skeleton" style={{ height: 6, borderRadius: '999px' }} />
  </div>
);

// ── Main Dashboard ────────────────────────────────────────────────────────────
export default function Dashboard() {
  const { data: summary, isLoading: summaryLoading, refetch: refetchSummary } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => reconciliationApi.getDashboard().then((r) => r.data),
    refetchInterval: 30000,
  });

  const { data: clients, isLoading: clientsLoading, refetch: refetchClients } = useQuery({
    queryKey: ['reconciliation-clients'],
    queryFn: () => reconciliationApi.getClients().then((r) => r.data),
    refetchInterval: 30000,
  });

  const handleRefresh = () => {
    refetchSummary();
    refetchClients();
  };

  const today = new Date().toLocaleDateString('en-US', {
    weekday: 'long', month: 'long', day: 'numeric', year: 'numeric',
  });

  return (
    <div style={{ height: '100%' }}>
      {/* Page Header */}
      <div style={{
        padding: '1.5rem 2rem',
        borderBottom: '1px solid var(--border)',
        background: 'var(--surface)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
      }}>
        <div>
          <h1 style={{ fontWeight: 800, fontSize: '1.35rem', color: 'var(--text-primary)', marginBottom: '2px' }}>
            Dashboard
          </h1>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{today}</p>
        </div>
        <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
          <button
            onClick={handleRefresh}
            className="btn-secondary btn-sm"
            title="Refresh dashboard"
          >
            <RefreshCw size={14} />
            Refresh
          </button>
          <Link to="/reconcile" className="btn-primary btn-sm">
            <Zap size={14} />
            New Reconciliation
          </Link>
        </div>
      </div>

      <div style={{ padding: '2rem', display: 'flex', flexDirection: 'column', gap: '2rem' }}>
        {/* Stats Row */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '1rem' }}>
          {summaryLoading ? (
            [...Array(4)].map((_, i) => <SkeletonCard key={i} />)
          ) : (
            <>
              <StatCard
                icon={Users}
                label="Total Clients"
                value={summary?.total_clients ?? 0}
                sub="Active accounts"
                color="var(--primary)"
                trend={12}
              />
              <StatCard
                icon={Clock}
                label="In Review"
                value={summary?.in_review_count ?? 0}
                sub="Awaiting confirmation"
                color="var(--warning)"
              />
              <StatCard
                icon={CheckCircle2}
                label="Completed Today"
                value={summary?.completed_today ?? 0}
                sub="Fully reconciled"
                color="var(--success)"
                trend={5}
              />
              <StatCard
                icon={TrendingUp}
                label="Hours Saved"
                value={`${summary?.hours_saved_this_month ?? 0}h`}
                sub="This month via AI"
                color="var(--accent)"
                trend={18}
              />
            </>
          )}
        </div>

        {/* Exceptions Alert */}
        {!summaryLoading && summary?.total_exceptions > 0 && (
          <div style={{
            background: 'var(--warning-bg)',
            border: '1px solid rgba(245,158,11,0.3)',
            borderRadius: 'var(--radius-lg)',
            padding: '1rem 1.25rem',
            display: 'flex', alignItems: 'center', gap: '0.75rem',
          }}>
            <AlertTriangle size={18} color="var(--warning)" style={{ flexShrink: 0 }} />
            <div style={{ flex: 1 }}>
              <span style={{ fontWeight: 600, color: 'var(--warning)' }}>
                {summary.total_exceptions} unresolved exception{summary.total_exceptions !== 1 ? 's' : ''}
              </span>
              <span style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', marginLeft: '0.5rem' }}>
                require attention across your clients.
              </span>
            </div>
            <Link to="/reconcile" style={{ color: 'var(--warning)', fontSize: '0.8rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
              Review <ArrowRight size={14} />
            </Link>
          </div>
        )}

        {/* Client Grid */}
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h2 style={{ fontWeight: 700, fontSize: '1.05rem', color: 'var(--text-primary)' }}>
              Client Reconciliations
            </h2>
            <Link to="/clients" style={{ fontSize: '0.8rem', color: 'var(--primary)', display: 'flex', alignItems: 'center', gap: '4px', fontWeight: 500 }}>
              View All <ArrowRight size={13} />
            </Link>
          </div>

          {clientsLoading ? (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1rem' }}>
              {[...Array(6)].map((_, i) => <SkeletonCard key={i} />)}
            </div>
          ) : clients?.length === 0 ? (
            <div className="card" style={{ padding: '3rem', textAlign: 'center' }}>
              <Users size={40} color="var(--text-muted)" style={{ margin: '0 auto 1rem' }} />
              <h3 style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>No clients yet</h3>
              <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginBottom: '1.5rem' }}>
                Add your first client to get started with AI reconciliation
              </p>
              <Link to="/clients" className="btn-primary">
                <Users size={16} /> Add Client
              </Link>
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: '1rem' }}>
              {clients?.map((client) => (
                <ClientCard key={client.client_id} client={client} />
              ))}
            </div>
          )}
        </div>

        {/* Quick Actions */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '1rem' }}>
          <div className="card p-5" style={{
            background: 'linear-gradient(135deg, rgba(99,102,241,0.1), rgba(79,70,229,0.05))',
            borderColor: 'rgba(99,102,241,0.25)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.875rem' }}>
              <div style={{ width: 36, height: 36, borderRadius: '9px', background: 'rgba(99,102,241,0.15)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <RefreshCw size={16} color="var(--primary)" />
              </div>
              <div>
                <h3 style={{ fontWeight: 700, fontSize: '0.9rem', color: 'var(--text-primary)' }}>Start Reconciliation</h3>
                <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Run AI matching for any client</p>
              </div>
            </div>
            <Link to="/reconcile" className="btn-primary btn-sm" style={{ width: '100%', justifyContent: 'center' }}>
              Start Now <ArrowRight size={14} />
            </Link>
          </div>

          <div className="card p-5" style={{
            background: 'linear-gradient(135deg, rgba(16,185,129,0.08), rgba(5,150,105,0.04))',
            borderColor: 'rgba(16,185,129,0.2)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.875rem' }}>
              <div style={{ width: 36, height: 36, borderRadius: '9px', background: 'rgba(16,185,129,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <Activity size={16} color="var(--accent)" />
              </div>
              <div>
                <h3 style={{ fontWeight: 700, fontSize: '0.9rem', color: 'var(--text-primary)' }}>AI Matching Stats</h3>
                <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  {summary?.hours_saved_this_month || 0}h saved · 95%+ accuracy
                </p>
              </div>
            </div>
            <Link to="/clients" className="btn-secondary btn-sm" style={{ width: '100%', justifyContent: 'center' }}>
              View Clients <ArrowRight size={14} />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
