/**
 * FluxDashboard — Month-over-Month GL variance analysis.
 * Calls the real /api/v1/reconciliation/flux/{clientId} backend endpoint.
 */
import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { TrendingUp, TrendingDown, Loader2, BarChart2 } from 'lucide-react';
import { reconciliationApi } from '../../services/api';

export default function FluxDashboard({ clientId }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['flux', clientId],
    queryFn: () => reconciliationApi.getFlux(clientId).then((r) => r.data),
    enabled: !!clientId,
    staleTime: 5 * 60 * 1000,
  });

  if (!clientId) return null;

  if (isLoading) {
    return (
      <div className="card p-8" style={{ textAlign: 'center' }}>
        <Loader2 size={28} className="animate-spin" style={{ color: 'var(--primary)', margin: '0 auto 0.75rem', display: 'block' }} />
        <div style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>
          AI is analyzing Month-over-Month variances…
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="card p-6" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
        <BarChart2 size={32} style={{ margin: '0 auto 0.75rem', display: 'block', opacity: 0.4 }} />
        <div style={{ fontSize: '0.875rem' }}>Flux analysis unavailable — no GL data for this period.</div>
      </div>
    );
  }

  const { period, variances = [] } = data;

  if (variances.length === 0) {
    return (
      <div className="card p-6" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
        <BarChart2 size={32} style={{ margin: '0 auto 0.75rem', display: 'block', opacity: 0.4 }} />
        <div style={{ fontSize: '0.875rem' }}>No significant variances detected for {period}.</div>
      </div>
    );
  }

  const fmt = (n) =>
    new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(Math.abs(n));

  return (
    <div className="card" style={{ overflow: 'hidden' }}>
      {/* Header */}
      <div style={{
        padding: '1rem 1.25rem',
        borderBottom: '1px solid var(--border)',
        background: 'linear-gradient(135deg, rgba(99,102,241,0.08), rgba(16,185,129,0.04))',
        display: 'flex', alignItems: 'center', gap: '0.625rem',
      }}>
        <BarChart2 size={16} color="var(--primary)" />
        <div>
          <div style={{ fontWeight: 700, fontSize: '0.9rem', color: 'var(--text-primary)' }}>
            AI Flux Analysis
          </div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
            Month-over-Month variances · {period}
          </div>
        </div>
      </div>

      {/* Variance rows */}
      <div style={{ display: 'flex', flexDirection: 'column' }}>
        {variances.map((v, i) => {
          const isUp = v.variance_amount > 0;
          const pct = Math.abs(v.variance_pct || 0).toFixed(1);
          const color = isUp ? 'var(--error)' : 'var(--success)';

          return (
            <div
              key={v.account_id || i}
              style={{
                padding: '1rem 1.25rem',
                borderBottom: i < variances.length - 1 ? '1px solid var(--border)' : 'none',
              }}
            >
              {/* Account name + variance */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '0.875rem', color: 'var(--text-primary)' }}>
                    {v.account_name}
                  </div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                    GL: {v.account_id} · Prev: {fmt(v.previous_balance)} → Curr: {fmt(v.current_balance)}
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '4px', color, fontWeight: 700, fontSize: '0.875rem', flexShrink: 0, marginLeft: '1rem' }}>
                  {isUp
                    ? <TrendingUp size={15} />
                    : <TrendingDown size={15} />
                  }
                  {isUp ? '+' : '-'}{fmt(v.variance_amount)} ({pct}%)
                </div>
              </div>

              {/* AI explanation */}
              <div style={{
                padding: '0.625rem 0.875rem',
                background: 'rgba(99,102,241,0.06)',
                border: '1px solid rgba(99,102,241,0.15)',
                borderRadius: 'var(--radius)',
                display: 'flex', gap: '0.5rem', alignItems: 'flex-start',
              }}>
                <span style={{ fontSize: '0.8rem', flexShrink: 0 }}>💡</span>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', lineHeight: 1.55, margin: 0 }}>
                  {v.explanation}
                </p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
