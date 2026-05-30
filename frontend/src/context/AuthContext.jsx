/**
 * Auth Context — JWT token management, user state, login/logout.
 */
import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { authApi } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Restore session from localStorage on mount
  useEffect(() => {
    const token = localStorage.getItem('access_token');
    const savedUser = localStorage.getItem('user');
    if (token && savedUser) {
      try {
        setUser(JSON.parse(savedUser));
      } catch {
        localStorage.removeItem('user');
      }
    }
    setLoading(false);
  }, []);

  const login = useCallback(async (email, password) => {
    setError(null);
    try {
      const res = await authApi.login(email, password);
      const { access_token, ...userData } = res.data;
      localStorage.setItem('access_token', access_token);
      localStorage.setItem('user', JSON.stringify(userData));
      setUser(userData);
      return { success: true };
    } catch (err) {
      const message = err.response?.data?.detail || 'Login failed. Check your credentials.';
      setError(message);
      return { success: false, error: message };
    }
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('user');
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const res = await authApi.me();
      const updated = { ...user, ...res.data };
      localStorage.setItem('user', JSON.stringify(updated));
      setUser(updated);
    } catch {
      logout();
    }
  }, [user, logout]);

  const updateBranding = useCallback((colors) => {
    // Apply CSS variables dynamically for white-label theming
    if (colors.primary_color) {
      document.documentElement.style.setProperty('--primary', colors.primary_color);
    }
    if (colors.secondary_color) {
      document.documentElement.style.setProperty('--primary-dark', colors.secondary_color);
    }
    if (colors.accent_color) {
      document.documentElement.style.setProperty('--accent', colors.accent_color);
    }
  }, []);

  const value = {
    user,
    loading,
    error,
    isAuthenticated: !!user,
    canPrepare: user?.can_prepare || false,
    canApprove: user?.can_approve || false,
    isAdmin: user?.role === 'firm_admin',
    login,
    logout,
    refreshUser,
    updateBranding,
    setError,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}

export default AuthContext;
