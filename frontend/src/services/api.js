/**
 * ReconcileAI API Client
 * Axios-based client with JWT auth interceptors, error handling, and all endpoints.
 */
import axios from 'axios';

const BASE_URL = import.meta.env.VITE_API_URL || '';

// ── Axios Instance ────────────────────────────────────────────────────────────
const api = axios.create({
  baseURL: BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

// Request interceptor: attach JWT token
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response interceptor: handle 401 globally
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('access_token');
      localStorage.removeItem('user');
      if (!window.location.pathname.includes('/login')) {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

// ── Auth API ──────────────────────────────────────────────────────────────────
export const authApi = {
  login:      (email, password) => api.post('/api/v1/auth/login', { email, password }),
  register:   (data)            => api.post('/api/v1/auth/register', data),
  me:         ()                => api.get('/api/v1/auth/me'),
  createUser: (data)            => api.post('/api/v1/auth/create-user', data),
};

// ── Client API ────────────────────────────────────────────────────────────────
export const clientsApi = {
  list:                  ()                              => api.get('/api/v1/clients'),
  get:                   (clientId)                      => api.get(`/api/v1/clients/${clientId}`),
  create:                (data)                          => api.post('/api/v1/clients', data),
  update:                (clientId, data)                => api.put(`/api/v1/clients/${clientId}`, data),
  getAccounts:           (clientId)                      => api.get(`/api/v1/clients/${clientId}/accounts`),
  createAccount:         (clientId, data)                => api.post(`/api/v1/clients/${clientId}/accounts`, data),
  getTransactions:       (clientId, params = {})         => api.get(`/api/v1/clients/${clientId}/transactions`, { params }),
  importBankTransactions:(clientId, accountId, txns)     => api.post(`/api/v1/clients/${clientId}/accounts/${accountId}/bank-transactions`, txns),
  importGLTransactions:  (clientId, txns)                => api.post(`/api/v1/clients/${clientId}/gl-transactions`, txns),
};

// ── Reconciliation API ────────────────────────────────────────────────────────
export const reconciliationApi = {
  /** Start a new reconciliation run */
  start:           (data)          => api.post('/api/v1/reconciliation/start', data),

  /** Poll run status while pending */
  getStatus:       (runId)         => api.get(`/api/v1/reconciliation/status/${runId}`),

  /** Get the full review package */
  getPackage:      (runId)         => api.get(`/api/v1/reconciliation/package/${runId}`),

  /** Bulk confirm/reject suggested matches */
  confirmMatches:  (confirmations) => api.post('/api/v1/reconciliation/confirm-matches', { confirmations }),

  /** Final approval by reviewer */
  approve:         (runId)         => api.post(`/api/v1/reconciliation/approve/${runId}`),
  approveRun:      (runId)         => api.post(`/api/v1/reconciliation/approve/${runId}`), // alias

  /** Resolve an exception item */
  resolveException:(data)          => api.post('/api/v1/reconciliation/resolve-exception', data),

  /** Firm dashboard summary */
  getDashboard:    ()              => api.get('/api/v1/reconciliation/dashboard'),

  /** All client reconciliation cards */
  getClients:      ()              => api.get('/api/v1/reconciliation/clients'),

  /** Month-over-Month flux analysis for a client */
  getFlux:         (clientId, year, month) => {
    const params = {};
    if (year)  params.year  = year;
    if (month) params.month = month;
    return api.get(`/api/v1/reconciliation/flux/${clientId}`, { params });
  },

  /** Trigger AI enrichment for a client's unmatched transactions */
  enrich:          (clientId)      => api.post(`/api/v1/reconciliation/enrich/${clientId}`),

  /** SOX audit log */
  getAuditLog:     (params = {})   => api.get('/api/v1/reconciliation/audit-log', { params }),
};

// ── Writeback / Journal Entries API ──────────────────────────────────────────
export const writebackApi = {
  createJournalEntry: (data)  => api.post('/api/v1/journal-entries', data),
  getTemplates:       ()      => api.get('/api/v1/journal-entries/templates'),
};

// ── Branding API ──────────────────────────────────────────────────────────────
export const brandingApi = {
  get:       ()      => api.get('/api/v1/branding'),
  update:    (data)  => api.put('/api/v1/branding', data),
  getPublic: (slug)  => api.get(`/api/v1/branding/public/${slug}`),
};

// ── Client Portal API ─────────────────────────────────────────────────────────
export const portalApi = {
  getQueries:    ()     => api.get('/portal/queries'),
  respondQuery:  (data) => api.post('/portal/queries/respond', data),
};

// ── System API ────────────────────────────────────────────────────────────────
export const systemApi = {
  health: () => api.get('/health'),
};

export default api;
