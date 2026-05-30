import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useKeepAlive } from '../hooks/useKeepAlive';
import {
  Brain, LayoutDashboard, Users, RefreshCw,
  Palette, LogOut, Settings, ChevronRight,
  Bell, Shield
} from 'lucide-react';

const NAV_ITEMS = [
  { to: '/',           icon: LayoutDashboard, label: 'Dashboard',       end: true },
  { to: '/clients',    icon: Users,           label: 'Clients'                     },
  { to: '/reconcile',  icon: RefreshCw,       label: 'Reconciliations'             },
  { to: '/branding',   icon: Palette,         label: 'Branding'                    },
];

export default function Layout({ children }) {
  const { user, logout, canApprove } = useAuth();
  const navigate = useNavigate();

  // Ping backend every 14 min to keep Render free tier awake
  useKeepAlive(true);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const initials = user
    ? `${user.first_name?.[0] ?? ''}${user.last_name?.[0] ?? ''}`.toUpperCase()
    : '??';

  return (
    <div style={{ display: 'flex', minHeight: '100vh', background: 'var(--bg)' }}>
      {/* ── Sidebar ─────────────────────────────────────────────────────────── */}
      <aside className="sidebar">
        {/* Brand */}
        <div style={{ padding: '0 1.25rem 1.5rem', borderBottom: '1px solid var(--border)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem' }}>
            <div style={{
              width: 36, height: 36, borderRadius: '9px', flexShrink: 0,
              background: 'linear-gradient(135deg, var(--primary), var(--primary-dark))',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              boxShadow: '0 0 12px var(--primary-glow)',
            }}>
              <Brain size={18} color="white" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)', lineHeight: 1 }}>
                ReconcileAI
              </div>
              <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', letterSpacing: '0.08em', marginTop: '2px' }}>
                {user?.firm_name || 'Accounting Firm'}
              </div>
            </div>
          </div>
        </div>

        {/* Navigation */}
        <nav style={{ flex: 1, padding: '1rem 0', display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <div style={{ padding: '0 1rem 0.5rem', fontSize: '0.65rem', fontWeight: 600, color: 'var(--text-muted)', letterSpacing: '0.1em', textTransform: 'uppercase' }}>
            Menu
          </div>
          {NAV_ITEMS.map(({ to, icon: Icon, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Icon size={16} />
              {label}
            </NavLink>
          ))}

          <div style={{ margin: '0.5rem 1rem', borderTop: '1px solid var(--border)' }} />

          <div style={{ padding: '0 1rem 0.5rem', fontSize: '0.65rem', fontWeight: 600, color: 'var(--text-muted)', letterSpacing: '0.1em', textTransform: 'uppercase' }}>
            Account
          </div>

          {canApprove && (
            <div style={{
              margin: '0 0.75rem 0.5rem',
              padding: '0.625rem 0.875rem',
              background: 'rgba(16,185,129,0.08)',
              border: '1px solid rgba(16,185,129,0.2)',
              borderRadius: 'var(--radius)',
              display: 'flex', alignItems: 'center', gap: '0.5rem',
            }}>
              <Shield size={13} color="var(--success)" />
              <span style={{ fontSize: '0.75rem', color: 'var(--success)', fontWeight: 600 }}>Approver Role</span>
            </div>
          )}

          <button
            onClick={handleLogout}
            className="nav-link"
            style={{ border: 'none', background: 'none', cursor: 'pointer', textAlign: 'left', width: '100%' }}
          >
            <LogOut size={16} />
            Sign Out
          </button>
        </nav>

        {/* User Avatar */}
        <div style={{
          margin: '0 0.75rem',
          padding: '0.875rem',
          background: 'var(--surface-2)',
          borderRadius: 'var(--radius)',
          border: '1px solid var(--border)',
          display: 'flex', alignItems: 'center', gap: '0.625rem',
        }}>
          <div style={{
            width: 32, height: 32, borderRadius: '8px', flexShrink: 0,
            background: 'linear-gradient(135deg, var(--primary), var(--primary-dark))',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: '0.75rem', fontWeight: 700, color: 'white',
          }}>
            {initials}
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {user?.first_name} {user?.last_name}
            </div>
            <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {user?.role?.replace('_', ' ')}
            </div>
          </div>
        </div>
      </aside>

      {/* ── Main Content ─────────────────────────────────────────────────────── */}
      <main style={{ flex: 1, overflow: 'auto', display: 'flex', flexDirection: 'column' }}>
        {children}
      </main>
    </div>
  );
}
