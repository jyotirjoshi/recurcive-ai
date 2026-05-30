/**
 * Branded UI components that respect white-label theming via CSS variables.
 * These are thin wrappers around the design system classes.
 */
import React from 'react';

// ── BrandedCard ───────────────────────────────────────────────────────────────
export function BrandedCard({ children, className = '', onClick, hoverable = false, style = {} }) {
  return (
    <div
      className={`${hoverable ? 'card-hover' : 'card'} ${className}`}
      onClick={onClick}
      style={{ cursor: onClick ? 'pointer' : undefined, ...style }}
    >
      {children}
    </div>
  );
}

// ── BrandedBadge ──────────────────────────────────────────────────────────────
export function BrandedBadge({ children, status = 'muted' }) {
  const classMap = {
    success: 'badge-success',
    warning: 'badge-warning',
    error:   'badge-error',
    info:    'badge-info',
    muted:   'badge-muted',
    // Legacy aliases
    green:  'badge-success',
    yellow: 'badge-warning',
    red:    'badge-error',
    blue:   'badge-info',
    gray:   'badge-muted',
  };
  return <span className={classMap[status] || 'badge-muted'}>{children}</span>;
}

// ── BrandedButton ─────────────────────────────────────────────────────────────
export function BrandedButton({ children, variant = 'primary', size = '', className = '', ...props }) {
  const variantClass = {
    primary:   'btn-primary',
    secondary: 'btn-secondary',
    ghost:     'btn-ghost',
    success:   'btn-success',
    danger:    'btn-danger',
  }[variant] || 'btn-primary';

  const sizeClass = size === 'sm' ? 'btn-sm' : size === 'lg' ? 'btn-lg' : '';
  return (
    <button className={`${variantClass} ${sizeClass} ${className}`} {...props}>
      {children}
    </button>
  );
}

// ── ConfidenceMeter ───────────────────────────────────────────────────────────
export function ConfidenceMeter({ score, showLabel = true }) {
  const pct = Math.round((score || 0) * 100);
  const color =
    pct >= 90 ? 'var(--success)' :
    pct >= 70 ? 'var(--warning)' :
    'var(--error)';
  const label =
    pct >= 90 ? 'High Confidence' :
    pct >= 70 ? 'Medium Confidence' :
    'Low Confidence';

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
        {showLabel && (
          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{label}</span>
        )}
        <span style={{ fontSize: '0.82rem', fontWeight: 700, color, marginLeft: 'auto' }}>{pct}%</span>
      </div>
      <div className="progress-bar">
        <div className="progress-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
    </div>
  );
}

// ── StatusDot ─────────────────────────────────────────────────────────────────
export function StatusDot({ status, pulse = false }) {
  const dotClass = {
    complete:  'dot dot-success',
    in_review: 'dot dot-warning',
    pending:   'dot dot-muted',
    error:     'dot dot-error',
  }[status] || 'dot dot-muted';

  return <span className={`${dotClass} ${pulse ? 'dot-pulse' : ''}`} />;
}

// ── EmptyState ────────────────────────────────────────────────────────────────
export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="card" style={{ padding: '4rem 2rem', textAlign: 'center' }}>
      {Icon && <Icon size={48} color="var(--text-muted)" style={{ margin: '0 auto 1rem', display: 'block' }} />}
      <h3 style={{ fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '0.5rem', fontSize: '1rem' }}>
        {title}
      </h3>
      {description && (
        <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginBottom: action ? '1.5rem' : 0, maxWidth: '360px', margin: '0 auto' }}>
          {description}
        </p>
      )}
      {action && <div style={{ marginTop: '1.5rem' }}>{action}</div>}
    </div>
  );
}
