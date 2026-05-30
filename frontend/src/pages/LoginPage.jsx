import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Brain, Zap, ShieldCheck, TrendingUp, ArrowRight,
  Eye, EyeOff, Loader2, CheckCircle2
} from 'lucide-react';

const FEATURES = [
  { icon: Brain, label: 'AI Matching Engine', desc: '4-level hierarchical matching with 95%+ accuracy' },
  { icon: Zap,   label: 'Lightning Fast',     desc: 'Process 1000+ transactions in under 60 seconds' },
  { icon: ShieldCheck, label: 'SOX Compliant', desc: 'Immutable audit trail, segregation of duties' },
  { icon: TrendingUp,  label: 'Save 80% Time', desc: 'Average 12h saved per client per month' },
];

export default function LoginPage() {
  const navigate = useNavigate();
  const { login, isAuthenticated, loading, error, setError } = useAuth();

  const [email, setEmail] = useState('admin@pinnacleaccounting.com');
  const [password, setPassword] = useState('Demo@123!');
  const [showPwd, setShowPwd] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    if (isAuthenticated && !loading) navigate('/');
  }, [isAuthenticated, loading, navigate]);

  useEffect(() => {
    setError(null);
  }, [email, password]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    const result = await login(email, password);
    if (result.success) {
      setSuccess(true);
      setTimeout(() => navigate('/'), 600);
    }
    setSubmitting(false);
  };

  return (
    <div className="min-h-screen bg-mesh flex">
      {/* Left — Branding Panel */}
      <div className="hidden lg:flex w-[52%] flex-col justify-between p-12 relative overflow-hidden"
           style={{ background: 'linear-gradient(135deg, #0a0a14 0%, #13132b 60%, #1a1a3d 100%)' }}>
        {/* Glow orbs */}
        <div style={{
          position: 'absolute', top: '-80px', left: '-80px',
          width: '400px', height: '400px',
          background: 'radial-gradient(circle, rgba(99,102,241,0.15) 0%, transparent 70%)',
          borderRadius: '50%', pointerEvents: 'none',
        }} />
        <div style={{
          position: 'absolute', bottom: '10%', right: '-60px',
          width: '350px', height: '350px',
          background: 'radial-gradient(circle, rgba(16,185,129,0.1) 0%, transparent 70%)',
          borderRadius: '50%', pointerEvents: 'none',
        }} />

        {/* Logo */}
        <div className="flex items-center gap-3 relative z-10">
          <div style={{
            width: 40, height: 40, borderRadius: '10px',
            background: 'linear-gradient(135deg, #6366f1, #4f46e5)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <Brain size={22} color="white" />
          </div>
          <div>
            <div style={{ fontSize: '1.1rem', fontWeight: 700, color: '#f0f0ff' }}>ReconcileAI</div>
            <div style={{ fontSize: '0.72rem', color: '#8888b8', letterSpacing: '0.06em' }}>ACCOUNTING INTELLIGENCE</div>
          </div>
        </div>

        {/* Headline */}
        <div className="relative z-10">
          <h1 style={{ fontSize: '2.75rem', fontWeight: 800, lineHeight: 1.15, color: '#f0f0ff', marginBottom: '1.25rem' }}>
            Reconciliation,{' '}
            <span className="text-gradient">Reimagined</span>
            {' '}with AI
          </h1>
          <p style={{ fontSize: '1.05rem', color: '#8888b8', lineHeight: 1.7, maxWidth: '420px' }}>
            The only reconciliation platform built for accounting firms managing 15–50 clients.
            AI-powered, SOX-compliant, white-labeled.
          </p>

          <div className="mt-10 flex flex-col gap-4">
            {FEATURES.map(({ icon: Icon, label, desc }) => (
              <div key={label} className="flex items-start gap-3">
                <div style={{
                  width: 36, height: 36, borderRadius: '8px', flexShrink: 0,
                  background: 'rgba(99,102,241,0.12)',
                  border: '1px solid rgba(99,102,241,0.25)',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>
                  <Icon size={16} color="#6366f1" />
                </div>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '0.875rem', color: '#f0f0ff' }}>{label}</div>
                  <div style={{ fontSize: '0.78rem', color: '#8888b8' }}>{desc}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Footer stats */}
        <div className="relative z-10 flex gap-8">
          {[['95%+', 'Match Rate'], ['80%', 'Time Saved'], ['SOX', 'Compliant']].map(([val, lbl]) => (
            <div key={lbl}>
              <div style={{ fontSize: '1.5rem', fontWeight: 800, color: '#6366f1' }}>{val}</div>
              <div style={{ fontSize: '0.72rem', color: '#8888b8', textTransform: 'uppercase', letterSpacing: '0.08em' }}>{lbl}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Right — Login Form */}
      <div className="flex-1 flex items-center justify-center p-6 lg:p-12"
           style={{ background: 'var(--bg)' }}>
        <div style={{ width: '100%', maxWidth: '420px' }}>
          {/* Mobile logo */}
          <div className="flex items-center gap-3 mb-10 lg:hidden">
            <div style={{
              width: 36, height: 36, borderRadius: '8px',
              background: 'linear-gradient(135deg, #6366f1, #4f46e5)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <Brain size={18} color="white" />
            </div>
            <span style={{ fontWeight: 700, fontSize: '1.1rem', color: '#f0f0ff' }}>ReconcileAI</span>
          </div>

          <div style={{ marginBottom: '2rem' }}>
            <h2 style={{ fontSize: '1.75rem', fontWeight: 700, color: '#f0f0ff', marginBottom: '0.5rem' }}>
              Welcome back
            </h2>
            <p style={{ color: '#8888b8', fontSize: '0.9rem' }}>
              Sign in to your accounting dashboard
            </p>
          </div>

          {/* Demo hint */}
          <div style={{
            background: 'rgba(99,102,241,0.1)',
            border: '1px solid rgba(99,102,241,0.25)',
            borderRadius: '10px',
            padding: '0.875rem 1rem',
            marginBottom: '1.5rem',
            display: 'flex', alignItems: 'flex-start', gap: '0.75rem',
          }}>
            <Zap size={16} color="#6366f1" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <div style={{ fontSize: '0.78rem', fontWeight: 600, color: '#a5b4fc', marginBottom: '0.2rem' }}>
                DEMO CREDENTIALS PRE-FILLED
              </div>
              <div style={{ fontSize: '0.78rem', color: '#8888b8' }}>
                admin@pinnacleaccounting.com / Demo@123!
              </div>
            </div>
          </div>

          {/* Error */}
          {error && (
            <div style={{
              background: 'var(--error-bg)',
              border: '1px solid rgba(244,63,94,0.3)',
              borderRadius: '10px',
              padding: '0.75rem 1rem',
              marginBottom: '1.25rem',
              color: 'var(--error)',
              fontSize: '0.875rem',
            }}>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            {/* Email */}
            <div>
              <label className="label" htmlFor="email">Email Address</label>
              <input
                id="email"
                type="email"
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@yourfirm.com"
                required
                autoComplete="email"
              />
            </div>

            {/* Password */}
            <div>
              <label className="label" htmlFor="password">Password</label>
              <div style={{ position: 'relative' }}>
                <input
                  id="password"
                  type={showPwd ? 'text' : 'password'}
                  className="input"
                  style={{ paddingRight: '3rem' }}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPwd(!showPwd)}
                  style={{
                    position: 'absolute', right: '0.75rem', top: '50%',
                    transform: 'translateY(-50%)', background: 'none', border: 'none',
                    cursor: 'pointer', color: 'var(--text-muted)', padding: '4px',
                  }}
                >
                  {showPwd ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              className="btn-primary btn-lg"
              disabled={submitting || success}
              style={{ width: '100%', marginTop: '0.5rem' }}
            >
              {success ? (
                <><CheckCircle2 size={18} /> Signing in...</>
              ) : submitting ? (
                <><Loader2 size={18} className="animate-spin" /> Authenticating...</>
              ) : (
                <>Sign In <ArrowRight size={18} /></>
              )}
            </button>
          </form>

          <div style={{ marginTop: '2rem', textAlign: 'center', color: '#55558a', fontSize: '0.78rem' }}>
            Need an account?{' '}
            <a href="#" style={{ color: '#6366f1', fontWeight: 500 }}
               onClick={(e) => { e.preventDefault(); navigate('/register'); }}>
              Register your firm
            </a>
          </div>

          <div style={{ marginTop: '2.5rem', paddingTop: '1.5rem', borderTop: '1px solid var(--border)', textAlign: 'center' }}>
            <div style={{ fontSize: '0.72rem', color: '#55558a' }}>
              🔒 SOX-compliant · AES-256 encrypted · TLS 1.3
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
