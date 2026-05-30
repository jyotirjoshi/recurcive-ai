import React, { useState } from 'react';
import { useTheme } from '../context/ThemeContext';
import { Palette, Upload, Eye, Save } from 'lucide-react';

const WhiteLabelConfigurator = () => {
  const { theme, setTheme } = useTheme();
  const [previewMode, setPreviewMode] = useState(false);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState('colors');

  const tabs = [
    { id: 'colors', label: 'Colors & Branding', icon: <Palette className="w-4 h-4" /> },
    { id: 'logo', label: 'Logo & Assets', icon: <Upload className="w-4 h-4" /> },
    { id: 'portal', label: 'Client Portal', icon: <Eye className="w-4 h-4" /> },
    { id: 'email', label: 'Email Templates', icon: <Eye className="w-4 h-4" /> },
  ];

  const colorPresets = [
    { name: 'Blue (Default)', primary: '#2563eb', secondary: '#1e40af', accent: '#10b981' },
    { name: 'Emerald', primary: '#059669', secondary: '#047857', accent: '#0ea5e9' },
    { name: 'Violet', primary: '#7c3aed', secondary: '#6d28d9', accent: '#f59e0b' },
    { name: 'Rose', primary: '#e11d48', secondary: '#be123c', accent: '#8b5cf6' },
    { name: 'Slate', primary: '#475569', secondary: '#334155', accent: '#f97316' },
  ];

  const handleColorChange = (field, value) => {
    setTheme({ [field]: value });
  };

  const handlePresetSelect = (preset) => {
    setTheme({
      primaryColor: preset.primary,
      secondaryColor: preset.secondary,
      accentColor: preset.accent,
    });
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await fetch('/api/v1/branding', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('access_token')}`,
        },
        body: JSON.stringify({
          primary_color:   theme.primaryColor,
          secondary_color: theme.secondaryColor,
          accent_color:    theme.accentColor,
          logo_url:        theme.logoUrl,
          portal_title:    theme.portalTitle,
        }),
      });
    } catch (err) {
      console.error('Save failed:', err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-6">
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">White-Label Branding</h1>
          <p className="text-gray-500 mt-1">Customize how ReconcileAI appears to your team and clients</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => setPreviewMode(!previewMode)}
            className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            <Eye className="w-4 h-4" />
            {previewMode ? 'Edit Mode' : 'Preview'}
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Saving...' : 'Save Changes'}
          </button>
        </div>
      </div>

      {previewMode && (
        <div className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-lg flex items-center gap-3">
          <Eye className="w-5 h-5 text-amber-600" />
          <span className="text-amber-800">
            Preview Mode: Changes are not saved until you click "Save Changes"
          </span>
        </div>
      )}

      <div className="flex gap-8">
        <div className="w-64 flex-shrink-0">
          <nav className="space-y-1">
            {tabs.map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg text-left transition-colors ${
                  activeTab === tab.id
                    ? 'bg-blue-50 text-blue-700 font-medium'
                    : 'text-gray-600 hover:bg-gray-50'
                }`}
              >
                {tab.icon}
                {tab.label}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex-1">
          {activeTab === 'colors' && (
            <div className="space-y-6">
              <div className="bg-white border border-gray-200 rounded-lg p-6">
                <h3 className="font-semibold text-gray-900 mb-4">Quick Presets</h3>
                <div className="flex gap-3">
                  {colorPresets.map(preset => (
                    <button
                      key={preset.name}
                      onClick={() => handlePresetSelect(preset)}
                      className="flex flex-col items-center gap-2 p-3 border border-gray-200 rounded-lg hover:border-gray-300 transition-colors"
                    >
                      <div className="flex gap-1">
                        <div className="w-6 h-6 rounded-full" style={{ background: preset.primary }} />
                        <div className="w-6 h-6 rounded-full" style={{ background: preset.secondary }} />
                        <div className="w-6 h-6 rounded-full" style={{ background: preset.accent }} />
                      </div>
                      <span className="text-xs text-gray-600">{preset.name}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="bg-white border border-gray-200 rounded-lg p-6">
                <h3 className="font-semibold text-gray-900 mb-4">Custom Colors</h3>
                <div className="grid grid-cols-2 gap-6">
                  <ColorInput
                    label="Primary Color"
                    value={theme.primaryColor}
                    onChange={(v) => handleColorChange('primaryColor', v)}
                    description="Buttons, links, active states"
                  />
                  <ColorInput
                    label="Secondary Color"
                    value={theme.secondaryColor}
                    onChange={(v) => handleColorChange('secondaryColor', v)}
                    description="Hover states, secondary buttons"
                  />
                  <ColorInput
                    label="Accent Color"
                    value={theme.accentColor}
                    onChange={(v) => handleColorChange('accentColor', v)}
                    description="Success states, badges, highlights"
                  />
                  <ColorInput
                    label="Background Color"
                    value={theme.backgroundColor}
                    onChange={(v) => handleColorChange('backgroundColor', v)}
                    description="Page background"
                  />
                  <ColorInput
                    label="Surface Color"
                    value={theme.surfaceColor}
                    onChange={(v) => handleColorChange('surfaceColor', v)}
                    description="Cards, modals, panels"
                  />
                  <ColorInput
                    label="Error Color"
                    value={theme.errorColor}
                    onChange={(v) => handleColorChange('errorColor', v)}
                    description="Error messages, rejected matches"
                  />
                </div>
              </div>

              <div className="bg-white border border-gray-200 rounded-lg p-6">
                <h3 className="font-semibold text-gray-900 mb-4">Typography</h3>
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Font Family
                    </label>
                    <select
                      value={theme.fontFamily}
                      onChange={(e) => handleColorChange('fontFamily', e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg"
                    >
                      <option value="Inter, system-ui, sans-serif">Inter (Modern)</option>
                      <option value="'SF Pro Display', system-ui, sans-serif">SF Pro (Apple)</option>
                      <option value="'Segoe UI', system-ui, sans-serif">Segoe UI (Microsoft)</option>
                      <option value="Georgia, serif">Georgia (Serif)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Border Radius
                    </label>
                    <select
                      value={theme.borderRadius}
                      onChange={(e) => handleColorChange('borderRadius', e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg"
                    >
                      <option value="0px">Sharp (0px)</option>
                      <option value="0.25rem">Small (4px)</option>
                      <option value="0.5rem">Medium (8px)</option>
                      <option value="0.75rem">Large (12px)</option>
                      <option value="1rem">Extra Large (16px)</option>
                    </select>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'logo' && (
            <div className="space-y-6">
              <div className="bg-white border border-gray-200 rounded-lg p-6">
                <h3 className="font-semibold text-gray-900 mb-4">Logo Upload</h3>
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-12 text-center hover:border-gray-400 transition-colors cursor-pointer">
                  <Upload className="w-12 h-12 text-gray-400 mx-auto mb-4" />
                  <p className="text-gray-600 font-medium">Drop your logo here</p>
                  <p className="text-gray-400 text-sm mt-1">PNG, SVG, or JPG. Max 2MB.</p>
                  <p className="text-gray-400 text-sm">Recommended: 200x60px</p>
                </div>

                {theme.logoUrl && (
                  <div className="mt-4 p-4 bg-gray-50 rounded-lg">
                    <p className="text-sm text-gray-600 mb-2">Current Logo:</p>
                    <img src={theme.logoUrl} alt="Firm logo" className="h-12" />
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === 'portal' && (
            <div className="space-y-6">
              <div className="bg-white border border-gray-200 rounded-lg p-6">
                <h3 className="font-semibold text-gray-900 mb-4">Client Portal Settings</h3>
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Portal Title
                    </label>
                    <input
                      type="text"
                      value={theme.portalTitle}
                      onChange={(e) => handleColorChange('portalTitle', e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg"
                      placeholder="Client Portal"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Custom Domain
                    </label>
                    <input
                      type="text"
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg"
                      placeholder="portal.yourfirm.com"
                    />
                    <p className="text-xs text-gray-500 mt-1">
                      Requires DNS CNAME record pointing to our servers
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'email' && (
            <div className="space-y-6">
              <div className="bg-white border border-gray-200 rounded-lg p-6">
                <h3 className="font-semibold text-gray-900 mb-4">Email Template</h3>
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      From Name
                    </label>
                    <input
                      type="text"
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg"
                      placeholder="Your Firm Name"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Email Header HTML
                    </label>
                    <textarea
                      rows={4}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg font-mono text-sm"
                      placeholder="<div style='text-align: center; padding: 20px;'>...</div>"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Email Footer HTML
                    </label>
                    <textarea
                      rows={4}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg font-mono text-sm"
                      placeholder="<div style='text-align: center; padding: 20px; color: #666;'>...</div>"
                    />
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="mt-8 bg-white border border-gray-200 rounded-lg p-6">
        <h3 className="font-semibold text-gray-900 mb-4">Live Preview</h3>
        <div 
          className="p-6 rounded-lg"
          style={{ background: theme.backgroundColor }}
        >
          <div 
            className="p-4 rounded-lg shadow-sm mb-4"
            style={{ background: theme.surfaceColor, borderRadius: theme.borderRadius }}
          >
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                {theme.logoUrl ? (
                  <img src={theme.logoUrl} alt="Logo" className="h-8" />
                ) : (
                  <div 
                    className="w-8 h-8 rounded"
                    style={{ background: theme.primaryColor }}
                  />
                )}
                <span style={{ color: theme.textPrimary, fontFamily: theme.fontFamily }}>
                  {theme.firmName}
                </span>
              </div>
              <button 
                className="px-4 py-2 text-white rounded"
                style={{ background: theme.primaryColor, borderRadius: theme.borderRadius }}
              >
                Primary Button
              </button>
            </div>
            <div className="flex gap-3">
              <span 
                className="px-3 py-1 rounded text-sm"
                style={{ background: `${theme.successColor}20`, color: theme.successColor }}
              >
                Matched
              </span>
              <span 
                className="px-3 py-1 rounded text-sm"
                style={{ background: `${theme.warningColor}20`, color: theme.warningColor }}
              >
                Suggested
              </span>
              <span 
                className="px-3 py-1 rounded text-sm"
                style={{ background: `${theme.errorColor}20`, color: theme.errorColor }}
              >
                Exception
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const ColorInput = ({ label, value, onChange, description }) => (
  <div>
    <label className="block text-sm font-medium text-gray-700 mb-1">{label}</label>
    <div className="flex items-center gap-3">
      <input
        type="color"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-10 h-10 rounded cursor-pointer border-0 p-0"
      />
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm font-mono uppercase"
      />
    </div>
    <p className="text-xs text-gray-500 mt-1">{description}</p>
  </div>
);

export default WhiteLabelConfigurator;
