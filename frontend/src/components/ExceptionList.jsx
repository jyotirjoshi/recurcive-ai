import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { AlertTriangle, Check, MessageSquare, FileText, Plus } from 'lucide-react';
import toast from 'react-hot-toast';
import { reconciliationApi } from '../services/api';

const ExceptionList = ({ exceptions, runId, onResolved }) => {
  const [resolvingId, setResolvingId] = useState(null);
  const [resolutionNotes, setResolutionNotes] = useState('');

  const resolveMutation = useMutation({
    mutationFn: reconciliationApi.resolveException,
    onSuccess: () => {
      toast.success('Exception resolved');
      setResolvingId(null);
      setResolutionNotes('');
      onResolved();
    }
  });

  const getExceptionIcon = (type) => {
    switch (type) {
      case 'missing_gl_entry': return <Plus className="w-4 h-4 text-red-500" />;
      case 'missing_bank_entry': return <FileText className="w-4 h-4 text-amber-500" />;
      case 'amount_mismatch': return <AlertTriangle className="w-4 h-4 text-orange-500" />;
      case 'duplicate': return <FileText className="w-4 h-4 text-purple-500" />;
      default: return <AlertTriangle className="w-4 h-4 text-gray-500" />;
    }
  };

  const getResolutionSuggestion = (exc) => {
    switch (exc.type) {
      case 'missing_gl_entry':
        return 'Create journal entry for bank fee/charge not yet recorded';
      case 'missing_bank_entry':
        return 'Outstanding check or deposit in transit - verify with client';
      case 'amount_mismatch':
        return 'Check for foreign exchange rounding, partial payment, or bank fee deduction';
      default:
        return exc.suggested_resolution || 'Review transaction details with client';
    }
  };

  return (
    <div className="space-y-4">
      {exceptions.map((exc) => (
        <div key={exc.exception_id} className="bg-white border border-gray-200 rounded-lg p-5">
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-3 flex-1">
              {getExceptionIcon(exc.type)}
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="font-medium text-gray-900">
                    {exc.type.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                  </span>
                  <span className={`text-xs px-2 py-0.5 rounded-full ${
                    exc.severity === 'high' ? 'bg-red-100 text-red-700' :
                    exc.severity === 'medium' ? 'bg-amber-100 text-amber-700' :
                    'bg-gray-100 text-gray-700'
                  }`}>
                    {exc.severity}
                  </span>
                </div>

                <p className="text-sm text-gray-600 mb-3">{exc.description}</p>

                {/* Transaction Details */}
                <div className="grid grid-cols-2 gap-4 mb-4">
                  {exc.bank_txn && (
                    <div className="bg-gray-50 p-3 rounded">
                      <div className="text-xs text-gray-500 mb-1">Bank Transaction</div>
                      <div className="text-sm font-medium">${exc.bank_txn.amount.toFixed(2)}</div>
                      <div className="text-xs text-gray-600">{exc.bank_txn.description}</div>
                      <div className="text-xs text-gray-400">{new Date(exc.bank_txn.date).toLocaleDateString()}</div>
                    </div>
                  )}
                  {exc.gl_txn && (
                    <div className="bg-gray-50 p-3 rounded">
                      <div className="text-xs text-gray-500 mb-1">GL Transaction</div>
                      <div className="text-sm font-medium">${exc.gl_txn.amount.toFixed(2)}</div>
                      <div className="text-xs text-gray-600">{exc.gl_txn.description}</div>
                      <div className="text-xs text-gray-400">{new Date(exc.gl_txn.date).toLocaleDateString()}</div>
                    </div>
                  )}
                </div>

                {/* Suggested Resolution */}
                <div className="bg-blue-50 border border-blue-100 rounded p-3 mb-3">
                  <div className="text-xs font-medium text-blue-800 mb-1">Suggested Resolution</div>
                  <div className="text-sm text-blue-700">{getResolutionSuggestion(exc)}</div>
                </div>

                {/* Resolution Actions */}
                {resolvingId === exc.exception_id ? (
                  <div className="space-y-3">
                    <textarea
                      value={resolutionNotes}
                      onChange={(e) => setResolutionNotes(e.target.value)}
                      placeholder="Add resolution notes..."
                      className="w-full p-2 border border-gray-300 rounded text-sm"
                      rows={2}
                    />
                    <div className="flex gap-2">
                      <button
                        onClick={() => resolveMutation.mutate({
                          exception_id: exc.exception_id,
                          resolution_type: 'mark_reconciling',
                          notes: resolutionNotes
                        })}
                        className="px-3 py-1.5 text-sm bg-blue-600 text-white rounded hover:bg-blue-700"
                      >
                        Mark as Reconciling Item
                      </button>
                      <button
                        onClick={() => resolveMutation.mutate({
                          exception_id: exc.exception_id,
                          resolution_type: 'create_je',
                          notes: resolutionNotes
                        })}
                        className="px-3 py-1.5 text-sm bg-green-600 text-white rounded hover:bg-green-700"
                      >
                        Create Journal Entry
                      </button>
                      <button
                        onClick={() => setResolvingId(null)}
                        className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-800"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex gap-2">
                    <button
                      onClick={() => setResolvingId(exc.exception_id)}
                      className="flex items-center gap-2 px-3 py-1.5 text-sm bg-blue-50 text-blue-700 rounded hover:bg-blue-100"
                    >
                      <Check className="w-4 h-4" />
                      Resolve
                    </button>
                    <button
                      className="flex items-center gap-2 px-3 py-1.5 text-sm bg-gray-50 text-gray-700 rounded hover:bg-gray-100"
                    >
                      <MessageSquare className="w-4 h-4" />
                      Ask Client
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      ))}

      {exceptions.length === 0 && (
        <div className="text-center py-12 text-gray-400">
          No exceptions — all transactions reconciled!
        </div>
      )}
    </div>
  );
};

export default ExceptionList;
