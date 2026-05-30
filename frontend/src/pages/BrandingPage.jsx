import React, { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Palette, Save, Loader2, CheckCircle2, RefreshCw, Eye } from 'lucide-react';
import { brandingApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import toast from 'react-hot-toast';

const COLOR_PRESETS = [
  { name: 'Indigo',  primary: '#6366f1', secondary: '#4f46e5', accent: '#10b981' },
  { name: 'Blue',    primary: '#3b82f6', secondary: '#2563eb', accent: '#f59e0b' },
  { name: 'Purple',  primary: '#a855f7', secondary: '#9333ea', accent: '#10b981' },
  { name: 'Teal',    primary: '#14b8a6', secondary: '#0d9488', accent: '#f59e0b' },
  { name: 'Rose',    primary: '#f43f5e', secondary: '#e11d48', accent: '#10b981' },
  { name: 'Amber',   primary: '#f59e0b', secondary: '#d97706', accent: '#6366f1' },
];

export default function BrandingPage() {
  const qc = useQueryClient();
  const { updateBranding } = useAuth();

  const { data: branding, isLoading } = useQuery({
    queryKey: ['branding'],
    queryFn: () => brandingApi.get().then((r) => r.data),
  });

  const [form, setForm] = useState({
    firm_name: '',
    primary_color: '#6366f1',
    secondary_color: '#4f46e5',
    accent_color: '#10b981',
    logo_url: '',
    portal_title: '',
    email_from_name: '',
  });

  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (branding) {
      setForm({
        firm_name: branding.firm_name || '',
        primary_color: branding.primary_color || '#6366f1',
        secondary_color: branding.secondary_color || '#4f46e5',
        accent_color: branding.accent_color || '#10b981',
        logo_url: branding.logo_url || '',
        portal_title: branding.portal_title || '',
        email_from_name: branding.email_from_name || '',
      });
    }
  }, [branding]);

  // Live preview: update CSS variables as user changes colors
  useEffect(() => {
    document.documentElement.style.setProperty('--primary', form.primary_color);
    document.documentElement.style.setProperty('--primary-dark', form.secondary_color);
    document.documentElement.style.setProperty('--accent', form.accent_color);
  }, [form.primary_color, form.secondary_color, form.accent_color]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await brandingApi.update(form);
      updateBranding(form);
      qc.invalidateQueries(['branding']);
      toast.success('Branding updated successfully');
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch {
      toast.error('Failed to save branding');
    } finally {
      setSaving(false);
    }
  };

  const applyPreset = (preset) => {
    setForm((f) => ({
      ...f,
      primary_color: preset.primary,
      secondary_color: preset.secondary,
      accent_color: preset.accent,
    }));
  };

  if (isLoading) return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%' }}>
      <Loader2 size={32} className="animate-spin" style={{ color: 'var(--primary)' }} />
    </div>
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
            White-Label Branding
          </h1>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Customize your firm's appearance across all portals
          </p>
        </div>
        <button className="btn-primary" onClick={handleSave} disabled={saving}>
          {saved ? <CheckCircle2 size={16} /> : saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
          {saved ? 'Saved!' : saving ? 'Saving...' : 'Save Changes'}
        </button>
      </div>

      <div style={{ padding: '2rem', display: 'grid', gridTemplateColumns: '1fr 360px', gap: '2rem', maxWidth: '1200px' }}>
        {/* Left — Settings */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          {/* Firm Info */}
          <div className="card p-5">
            <h2 style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)', marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Palette size={16} color="var(--primary)" /> Firm Identity
            </h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div>
                <label className="label">Firm Name</label>
                <input className="input" value={form.firm_name}
                  onChange={(e) => setForm({ ...form, firm_name: e.target.value })}
                  placeholder="Pinnacle Accounting Partners" />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                <div>
                  <label className="label">Portal Title</label>
                  <input className="input" value={form.portal_title}
                    onChange={(e) => setForm({ ...form, portal_title: e.target.value })}
                    placeholder="Client Portal" />
                </div>
                <div>
                  <label className="label">Email From Name</label>
                  <input className="input" value={form.email_from_name}
                    onChange={(e) => setForm({ ...form, email_from_name: e.target.value })}
                    placeholder="Pinnacle Accounting" />
                </div>
              </div>
              <div>
                <label className="label">Logo URL (optional)</label>
                <input className="input" value={form.logo_url}
                  onChange={(e) => setForm({ ...form, logo_url: e.target.value })}
                  placeholder="https://yourfirm.com/logo.png" />
              </div>
            </div>
          </div>

          {/* Color Presets */}
          <div className="card p-5">
            <h2 style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)', marginBottom: '0.5rem' }}>
              Color Presets
            </h2>
            <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: '1rem' }}>
              Click a preset to apply instantly — changes preview live
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '0.75rem' }}>
              {COLOR_PRESETS.map((preset) => (
                <button
                  key={preset.name}
                  onClick={() => applyPreset(preset)}
                  style={{
                    padding: '0.75rem',
                    borderRadius: 'var(--radius)',
                    border: `2px solid ${form.primary_color === preset.primary ? preset.primary : 'var(--border)'}`,
                    background: 'var(--surface-2)',
                    cursor: 'pointer',
                    transition: 'all 0.2s',
                    display: 'flex', alignItems: 'center', gap: '0.5rem',
                  }}
                >
                  <div style={{ display: 'flex', gap: '3px' }}>
                    <div style={{ width: 16, height: 16, borderRadius: '4px', background: preset.primary }} />
                    <div style={{ width: 16, height: 16, borderRadius: '4px', background: preset.secondary }} />
                    <div style={{ width: 16, height: 16, borderRadius: '4px', background: preset.accent }} />
                  </div>
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-primary)', fontWeight: 500 }}>{preset.name}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Custom Colors */}
          <div className="card p-5">
            <h2 style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)', marginBottom: '1.25rem' }}>
              Custom Colors
            </h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1rem' }}>
              {[
                { key: 'primary_color',   label: 'Primary',   hint: 'Buttons, links, nav active' },
                { key: 'secondary_color', label: 'Secondary', hint: 'Gradients, hover states'     },
                { key: 'accent_color',    label: 'Accent',    hint: 'Success, highlights'         },
              ].map(({ key, label, hint }) => (
                <div key={key}>
                  <label className="label">{label}</label>
                  <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                    <div style={{ position: 'relative' }}>
                      <input
                        type="color"
                        value={form[key]}
                        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                        style={{
                          width: 44, height: 44, padding: 0, border: 'none',
                          borderRadius: '8px', cursor: 'pointer', background: 'none',
                        }}
                      />
                    </div>
                    <input
                      className="input"
                      style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: '0.82rem' }}
                      value={form[key]}
                      onChange={(e) => {
                        if (/^#[0-9A-Fa-f]{0,6}$/.test(e.target.value)) {
                          setForm({ ...form, [key]: e.target.value });
                        }
                      }}
                      placeholder="#6366f1"
                    />
                  </div>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '4px' }}>{hint}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right — Live Preview */}
        <div>
          <div className="card" style={{ position: 'sticky', top: '1.5rem', overflow: 'hidden' }}>
            <div style={{
              padding: '0.75rem 1rem',
              background: 'var(--surface-2)',
              borderBottom: '1px solid var(--border)',
              display: 'flex', alignItems: 'center', gap: '0.5rem',
            }}>
              <Eye size={14} color="var(--primary)" />
              <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-secondary)' }}>Live Preview</span>
            </div>

            <div style={{ padding: '1.25rem' }}>
              {/* Mini sidebar preview */}
              <div style={{ background: 'var(--surface)', borderRadius: 'var(--radius)', border: '1px solid var(--border)', overflow: 'hidden', marginBottom: '1rem' }}>
                <div style={{ padding: '0.875rem 1rem', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: '0.625rem' }}>
                  <div style={{ width: 24, height: 24, borderRadius: '6px', background: `linear-gradient(135deg, ${form.primary_color}, ${form.secondary_color})`, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <span style={{ color: 'white', fontSize: '0.6rem', fontWeight: 800 }}>R</span>
                  </div>
                  <span style={{ fontWeight: 700, fontSize: '0.8rem', color: 'var(--text-primary)' }}>
                    {form.firm_name || 'Your Firm Name'}
                  </span>
                </div>
                {['Dashboard', 'Clients', 'Reconciliations'].map((item, i) => (
                  <div key={item} style={{
                    padding: '0.6rem 1rem',
                    display: 'flex', alignItems: 'center', gap: '0.5rem',
                    background: i === 0 ? `${form.primary_color}18` : 'transparent',
                    borderLeft: i === 0 ? `3px solid ${form.primary_color}` : '3px solid transparent',
                  }}>
                    <div style={{ width: 14, height: 14, borderRadius: '3px', background: i === 0 ? form.primary_color : 'var(--text-muted)', opacity: i === 0 ? 1 : 0.4 }} />
                    <span style={{ fontSize: '0.78rem', fontWeight: i === 0 ? 600 : 400, color: i === 0 ? form.primary_color : 'var(--text-muted)' }}>
                      {item}
                    </span>
                  </div>
                ))}
              </div>

              {/* Button previews */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                <button style={{ padding: '0.5rem 1rem', borderRadius: 'var(--radius)', border: 'none', cursor: 'pointer', background: `linear-gradient(135deg, ${form.primary_color}, ${form.secondary_color})`, color: 'white', fontWeight: 600, fontSize: '0.8rem' }}>
                  Primary Button
                </button>
                <button style={{ padding: '0.5rem 1rem', borderRadius: 'var(--radius)', border: `1px solid var(--border)`, cursor: 'pointer', background: 'var(--surface-2)', color: 'var(--text-primary)', fontWeight: 600, fontSize: '0.8rem' }}>
                  Secondary Button
                </button>
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  <span style={{ padding: '3px 10px', borderRadius: '999px', background: `${form.accent_color}18`, color: form.accent_color, fontSize: '0.72rem', fontWeight: 600, border: `1px solid ${form.accent_color}30` }}>
                    Complete
                  </span>
                  <span style={{ padding: '3px 10px', borderRadius: '999px', background: `${form.primary_color}18`, color: form.primary_color, fontSize: '0.72rem', fontWeight: 600, border: `1px solid ${form.primary_color}30` }}>
                    In Review
                  </span>
                </div>
              </div>

              {/* Plan info */}
              <div style={{ marginTop: '1rem', padding: '0.75rem', background: 'var(--surface-2)', borderRadius: 'var(--radius)', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginBottom: '2px' }}>Plan</div>
                <div style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '0.85rem', textTransform: 'capitalize' }}>
                  {branding?.plan_tier || 'Starter'} ·{' '}
                  <span style={{ color: form.accent_color }}>Active</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
