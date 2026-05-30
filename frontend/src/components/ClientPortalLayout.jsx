import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useBranding } from '../hooks/useBranding';
import { LogOut, Brain } from 'lucide-react';

export default function ClientPortalLayout({ children }) {
  const { user, logout } = useAuth();
  const { branding } = useBranding();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const primaryColor = branding?.primary_color || 'var(--primary)';

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg)', display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <header style={{
        background: primaryColor,
        boxShadow: '0 2px 8px rgba(0,0,0,0.3)',
        position: 'sticky', top: 0, zIndex: 50,
      }}>
        <div style={{
          maxWidth: '800px', margin: '0 auto',
          padding: '0 1.5rem', height: '60px',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            {branding?.logo_url ? (
              <img src={branding.logo_url} alt="Logo" style={{ height: 32, objectFit: 'contain', background: 'white', padding: '4px', borderRadius: '6px' }} />
            ) : (
              <div style={{ width: 32, height: 32, borderRadius: '8px', background: 'rgba(255,255,255,0.2)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <Brain size={18} color="white" />
              </div>
            )}
            <span style={{ color: 'white', fontWeight: 600, fontSize: '1rem' }}>
              {branding?.portal_title || 'Client Portal'}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            <span style={{ color: 'rgba(255,255,255,0.85)', fontSize: '0.875rem' }}>
              Welcome, {user?.first_name}
            </span>
            <button
              onClick={handleLogout}
              style={{
                display: 'flex', alignItems: 'center', gap: '0.375rem',
                color: 'rgba(255,255,255,0.8)', background: 'none', border: 'none',
                cursor: 'pointer', fontSize: '0.875rem', fontWeight: 500,
              }}
            >
              <LogOut size={15} /> Sign out
            </button>
          </div>
        </div>
      </header>

      {/* Content */}
      <main style={{ flex: 1, maxWidth: '800px', width: '100%', margin: '0 auto', padding: '2rem 1.5rem' }}>
        {children}
      </main>
    </div>
  );
}
