import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, MessageSquare, Loader2, Paperclip } from 'lucide-react';
import { portalApi } from '../../services/api';
import toast from 'react-hot-toast';

export default function QueryResolver() {
  const qc = useQueryClient();
  const [responses, setResponses] = useState({});

  const { data: queries = [], isLoading } = useQuery({
    queryKey: ['portal-queries'],
    queryFn: () => portalApi.getQueries().then((r) => r.data),
  });

  const respondMutation = useMutation({
    mutationFn: ({ id, text }) => portalApi.respondQuery({ exception_id: id, response_text: text }),
    onSuccess: (_, { id }) => {
      toast.success('Response sent to your accountant');
      setResponses((prev) => { const n = { ...prev }; delete n[id]; return n; });
      qc.invalidateQueries(['portal-queries']);
    },
    onError: () => toast.error('Failed to send response. Please try again.'),
  });

  if (isLoading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '4rem' }}>
        <Loader2 size={32} className="animate-spin" style={{ color: 'var(--primary)' }} />
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div>
        <h2 style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '0.25rem' }}>
          Action Required
        </h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>
          Your accountant needs clarification on the following transactions.
        </p>
      </div>

      {queries.length === 0 ? (
        <div className="card p-8" style={{ textAlign: 'center' }}>
          <CheckCircle2 size={40} color="var(--success)" style={{ margin: '0 auto 1rem', display: 'block' }} />
          <h3 style={{ fontWeight: 600, color: 'var(--text-primary)', marginBottom: '0.25rem' }}>All caught up!</h3>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>
            No pending queries from your accountant.
          </p>
        </div>
      ) : (
        queries.map((query) => (
          <div key={query.id} className="card" style={{ overflow: 'hidden' }}>
            {/* Query header */}
            <div style={{
              padding: '1rem 1.25rem',
              borderBottom: '1px solid var(--border)',
              background: 'var(--surface-2)',
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.375rem' }}>
                <span style={{
                  padding: '2px 8px', borderRadius: '999px', fontSize: '0.7rem', fontWeight: 700,
                  background: query.severity === 'high' ? 'var(--error-bg)' : 'var(--warning-bg)',
                  color: query.severity === 'high' ? 'var(--error)' : 'var(--warning)',
                  textTransform: 'uppercase', letterSpacing: '0.06em',
                }}>
                  Needs Clarification
                </span>
              </div>
              <p style={{ color: 'var(--text-primary)', fontWeight: 500, fontSize: '0.9rem' }}>
                {query.description}
              </p>
            </div>

            {/* Response area */}
            <div style={{ padding: '1.25rem' }}>
              <label className="label">Your Response / Explanation</label>
              <textarea
                className="input"
                style={{ height: '80px', resize: 'vertical', marginBottom: '0.875rem' }}
                placeholder="e.g. This was a lunch meeting with the marketing team…"
                value={responses[query.id] || ''}
                onChange={(e) => setResponses((prev) => ({ ...prev, [query.id]: e.target.value }))}
              />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <button
                  type="button"
                  className="btn-ghost btn-sm"
                  style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', color: 'var(--text-muted)' }}
                >
                  <Paperclip size={14} /> Attach Receipt (Optional)
                </button>
                <button
                  className="btn-primary btn-sm"
                  disabled={respondMutation.isLoading || !responses[query.id]?.trim()}
                  onClick={() => respondMutation.mutate({ id: query.id, text: responses[query.id] })}
                >
                  {respondMutation.isLoading
                    ? <><Loader2 size={13} className="animate-spin" /> Sending…</>
                    : <><MessageSquare size={13} /> Send to Accountant</>
                  }
                </button>
              </div>
            </div>
          </div>
        ))
      )}
    </div>
  );
}
