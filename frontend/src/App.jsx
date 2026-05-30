import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'react-hot-toast';
import { AuthProvider, useAuth } from './context/AuthContext';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import Dashboard from './pages/Dashboard';
import ClientsPage from './pages/ClientsPage';
import ReconciliationPage from './pages/ReconciliationPage';
import BrandingPage from './pages/BrandingPage';
import ClientPortalLayout from './components/ClientPortalLayout';
import QueryResolver from './pages/client/QueryResolver';
import './styles/index.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

// ── Protected Route ───────────────────────────────────────────────────────────
function ProtectedRoute({ children }) {
  const { isAuthenticated, loading, user } = useAuth();

  if (loading) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', background: 'var(--bg)',
      }}>
        <div className="spinner" style={{ width: 32, height: 32 }} />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  // If user is a CLIENT, redirect them away from the firm dashboard to the portal
  if (user?.role === 'client') {
    return <Navigate to="/portal" replace />;
  }

  return <Layout>{children}</Layout>;
}

// ── Client Protected Route ────────────────────────────────────────────────────
function ClientProtectedRoute({ children }) {
  const { isAuthenticated, loading, user } = useAuth();

  if (loading) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', background: 'var(--bg)',
      }}>
        <div className="spinner" style={{ width: 32, height: 32 }} />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (user?.role !== 'client') {
    return <Navigate to="/" replace />;
  }

  return <ClientPortalLayout>{children}</ClientPortalLayout>;
}

// ── App Routes ────────────────────────────────────────────────────────────────
function AppRoutes() {
  const { isAuthenticated, user } = useAuth();
  
  // Subdomain routing for the client portal
  const isPortalSubdomain = window.location.hostname.startsWith('portal.');

  if (isPortalSubdomain) {
    return (
      <Routes>
        <Route
          path="/login"
          element={isAuthenticated ? <Navigate to="/" replace /> : <LoginPage isPortal={true} />}
        />
        <Route path="/" element={
          <ClientProtectedRoute>
            <QueryResolver />
          </ClientProtectedRoute>
        } />
        {/* All other routes fallback to portal home */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      {/* Auth */}
      <Route
        path="/login"
        element={isAuthenticated ? <Navigate to="/" replace /> : <LoginPage />}
      />

      {/* Protected */}
      <Route path="/" element={
        <ProtectedRoute>
          <Dashboard />
        </ProtectedRoute>
      } />

      <Route path="/clients" element={
        <ProtectedRoute>
          <ClientsPage />
        </ProtectedRoute>
      } />

      <Route path="/clients/:clientId" element={
        <ProtectedRoute>
          <ClientsPage />
        </ProtectedRoute>
      } />

      <Route path="/reconcile" element={
        <ProtectedRoute>
          <ReconciliationPage />
        </ProtectedRoute>
      } />

      <Route path="/review/:runId" element={
        <ProtectedRoute>
          <ReconciliationPage />
        </ProtectedRoute>
      } />

      <Route path="/branding" element={
        <ProtectedRoute>
          <BrandingPage />
        </ProtectedRoute>
      } />

      {/* Legacy Client Portal Route */}
      <Route path="/portal" element={
        <ClientProtectedRoute>
          <QueryResolver />
        </ClientProtectedRoute>
      } />

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

// ── Root ──────────────────────────────────────────────────────────────────────
export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
        <Toaster
          position="top-right"
          toastOptions={{
            style: {
              background: 'var(--surface-3)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border)',
              borderRadius: '10px',
              fontSize: '0.875rem',
            },
            success: {
              iconTheme: { primary: '#10b981', secondary: 'white' },
            },
            error: {
              iconTheme: { primary: '#f43f5e', secondary: 'white' },
            },
          }}
        />
      </AuthProvider>
    </QueryClientProvider>
  );
}
