/**
 * ThemeContext — White-label CSS variable management.
 * The primary theming is now handled in AuthContext.updateBranding().
 * This context provides a helper for components that need dynamic theme access.
 */
import React, { createContext, useContext, useEffect, useState } from 'react';
import { brandingApi } from '../services/api';

const ThemeContext = createContext({
  primaryColor: '#6366f1',
  accentColor: '#10b981',
  firmName: 'ReconcileAI',
});

export function ThemeProvider({ children, firmSlug }) {
  const [theme, setTheme] = useState({
    primaryColor: '#6366f1',
    secondaryColor: '#4f46e5',
    accentColor: '#10b981',
    firmName: 'ReconcileAI',
  });

  useEffect(() => {
    if (firmSlug && firmSlug !== 'default') {
      brandingApi.getPublic(firmSlug)
        .then((res) => {
          const b = res.data;
          setTheme({
            primaryColor:   b.primary_color   || '#6366f1',
            secondaryColor: b.secondary_color || '#4f46e5',
            accentColor:    b.accent_color    || '#10b981',
            firmName:       b.firm_name       || 'ReconcileAI',
          });
          document.documentElement.style.setProperty('--primary',      b.primary_color   || '#6366f1');
          document.documentElement.style.setProperty('--primary-dark', b.secondary_color || '#4f46e5');
          document.documentElement.style.setProperty('--accent',       b.accent_color    || '#10b981');
        })
        .catch(() => {/* Use defaults */});
    }
  }, [firmSlug]);

  return (
    <ThemeContext.Provider value={theme}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

export default ThemeContext;
