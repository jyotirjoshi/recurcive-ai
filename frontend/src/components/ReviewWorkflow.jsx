import React, { useState, useEffect, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import { useQuery, useMutation } from '@tanstack/react-query';
import { Check, X, AlertTriangle, ChevronRight, Loader2, FileCheck } from 'lucide-react';
import toast from 'react-hot-toast';
import { reconciliationApi } from '../services/api';
import MatchConfirmation from './MatchConfirmation';
import ExceptionList from './ExceptionList';

const ReviewWorkflow = () => {
  const { runId } = useParams();
  const [activeTab, setActiveTab] = useState('suggested'); // suggested, auto, exceptions
  const [selectedMatches, setSelectedMatches] = useState(new Set());
  const [keyboardMode, setKeyboardMode] = useState(true);

  const { data: pkg, isLoading, refetch } = useQuery({
    queryKey: ['reconciliation-package', runId],
    queryFn: () => reconciliationApi.getPackage(runId).then(r => r.data),
    refetchInterval: 5000 // Poll while pending
  });

  const confirmMutation = useMutation({
    mutationFn: reconciliationApi.confirmMatches,
    onSuccess: () => {
      toast.success('Matches updated');
      refetch();
      setSelectedMatches(new Set());
    }
  });

  const approveMutation = useMutation({
    mutationFn: () => reconciliationApi.approveRun(runId),
    onSuccess: () => {
      toast.success('Reconciliation approved!');
      refetch();
    }
  });

  // Keyboard shortcuts: Y = confirm, N = reject, J = next, K = previous
  const handleKeyDown = useCallback((e) => {
    if (!keyboardMode || activeTab !== 'suggested') return;

    const suggestions = pkg?.suggested_matches || [];
    if (suggestions.length === 0) return;

    if (e.key.toLowerCase() === 'y') {
      handleBulkConfirm(true);
    } else if (e.key.toLowerCase() === 'n') {
      handleBulkConfirm(false);
    } else if (e.key.toLowerCase() === 'a') {
      // Select all visible
      const allIds = new Set(suggestions.map(s => s.match_id));
      setSelectedMatches(allIds);
    }
  }, [keyboardMode, activeTab, pkg, selectedMatches]);

  useEffect(() => {
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleKeyDown]);

  const handleBulkConfirm = (confirmed) => {
    const matches = Array.from(selectedMatches).map(id => ({
      match_id: id,
      confirmed
    }));
    confirmMutation.mutate({ confirmations: matches });
  };

  const toggleSelection = (matchId) => {
    const next = new Set(selectedMatches);
    if (next.has(matchId)) {
      next.delete(matchId);
    } else {
      next.add(matchId);
    }
    setSelectedMatches(next);
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-96">
        <Loader2 className="w-8 h-8 animate-spin text-blue-600" />
      </div>
    );
  }

  if (!pkg) return <div>Package not found</div>;

  const { auto_matched, suggested_matches, exceptions, balance_statement, can_approve } = pkg;
  const allResolved = exceptions.length === 0 || exceptions.every(e => e.resolved);

  return (
    <div className="max-w-7xl mx-auto p-6">
      {/* Header */}
      <div className="mb-8">
        <div className="flex justify-between items-start">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">
              {pkg.client_name} — Review Package
            </h1>
            <p className="text-gray-500 mt-1">
              {new Date(pkg.period_start).toLocaleDateString()} → {new Date(pkg.period_end).toLocaleDateString()}
            </p>
          </div>
          <div className="flex gap-3">
            {can_approve && allResolved && (
              <button
                onClick={() => approveMutation.mutate()}
                disabled={approveMutation.isLoading}
                className="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50"
              >
                <FileCheck className="w-4 h-4" />
                Approve Reconciliation
              </button>
            )}
          </div>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-4 gap-4 mt-6">
          <StatCard 
            label="Auto-Matched" 
            value={auto_matched.length} 
            color="green"
            icon={<Check className="w-4 h-4" />}
          />
          <StatCard 
            label="Suggested" 
            value={suggested_matches.length} 
            color="blue"
            icon={<ChevronRight className="w-4 h-4" />}
          />
          <StatCard 
            label="Exceptions" 
            value={exceptions.length} 
            color="amber"
            icon={<AlertTriangle className="w-4 h-4" />}
          />
          <StatCard 
            label="Balance Diff" 
            value={`$${balance_statement.difference.toFixed(2)}`} 
            color={balance_statement.difference === 0 ? "green" : "red"}
            icon={<span className="text-xs">$</span>}
          />
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b border-gray-200 mb-6">
        <nav className="flex gap-8">
          {[
            { id: 'suggested', label: `Suggested Matches (${suggested_matches.length})`, badge: suggested_matches.length },
            { id: 'auto', label: `Auto-Matched (${auto_matched.length})`, badge: auto_matched.length },
            { id: 'exceptions', label: `Exceptions (${exceptions.length})`, badge: exceptions.length },
          ].map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`pb-4 px-1 font-medium text-sm border-b-2 transition-colors ${
                activeTab === tab.id 
                  ? 'border-blue-600 text-blue-600' 
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {/* Content */}
      {activeTab === 'suggested' && (
        <div>
          <div className="flex justify-between items-center mb-4">
            <div className="flex items-center gap-4">
              <span className="text-sm text-gray-500">
                {selectedMatches.size} selected
              </span>
              {selectedMatches.size > 0 && (
                <div className="flex gap-2">
                  <button
                    onClick={() => handleBulkConfirm(true)}
                    className="px-3 py-1.5 text-sm bg-green-600 text-white rounded hover:bg-green-700"
                  >
                    Confirm (Y)
                  </button>
                  <button
                    onClick={() => handleBulkConfirm(false)}
                    className="px-3 py-1.5 text-sm bg-red-600 text-white rounded hover:bg-red-700"
                  >
                    Reject (N)
                  </button>
                </div>
              )}
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-400">Keyboard shortcuts enabled</span>
              <kbd className="px-2 py-1 text-xs bg-gray-100 rounded">Y</kbd>
              <kbd className="px-2 py-1 text-xs bg-gray-100 rounded">N</kbd>
              <kbd className="px-2 py-1 text-xs bg-gray-100 rounded">A</kbd>
            </div>
          </div>

          <div className="space-y-3">
            {suggested_matches.map((match) => (
              <MatchConfirmation
                key={match.match_id}
                match={match}
                selected={selectedMatches.has(match.match_id)}
                onToggle={() => toggleSelection(match.match_id)}
              />
            ))}
            {suggested_matches.length === 0 && (
              <div className="text-center py-12 text-gray-400">
                No suggested matches awaiting review
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'auto' && (
        <div className="space-y-2">
          {auto_matched.map((match) => (
            <div key={match.match_id} className="p-4 bg-green-50 border border-green-200 rounded-lg">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <Check className="w-5 h-5 text-green-600" />
                  <span className="font-medium text-green-900">
                    {match.match_type.toUpperCase()} Match
                  </span>
                  <span className="text-sm text-green-700">
                    Confidence: {(match.confidence * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="text-sm text-gray-600">
                  {match.bank_transactions[0]?.description}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {activeTab === 'exceptions' && (
        <ExceptionList 
          exceptions={exceptions} 
          runId={runId}
          onResolved={refetch}
        />
      )}
    </div>
  );
};

const StatCard = ({ label, value, color, icon }) => {
  const colors = {
    green: 'bg-green-50 text-green-700 border-green-200',
    blue: 'bg-blue-50 text-blue-700 border-blue-200',
    amber: 'bg-amber-50 text-amber-700 border-amber-200',
    red: 'bg-red-50 text-red-700 border-red-200'
  };

  return (
    <div className={`p-4 rounded-lg border ${colors[color]}`}>
      <div className="flex items-center gap-2 mb-2">
        {icon}
        <span className="text-sm font-medium">{label}</span>
      </div>
      <div className="text-2xl font-bold">{value}</div>
    </div>
  );
};

export default ReviewWorkflow;
