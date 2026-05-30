import React from 'react';
import { Check, X, ChevronRight, Hash, Calendar, DollarSign } from 'lucide-react';

const MatchConfirmation = ({ match, selected, onToggle }) => {
  const bank = match.bank_transactions[0];
  const gl = match.gl_transactions[0];

  const confidenceColor = match.confidence >= 0.85 ? 'text-green-600' : 
                         match.confidence >= 0.70 ? 'text-amber-600' : 'text-orange-600';

  return (
    <div 
      onClick={onToggle}
      className={`p-4 rounded-lg border-2 cursor-pointer transition-all ${
        selected 
          ? 'border-blue-500 bg-blue-50 shadow-sm' 
          : 'border-gray-200 hover:border-gray-300 bg-white'
      }`}
    >
      <div className="flex items-start justify-between">
        <div className="flex items-start gap-4 flex-1">
          {/* Checkbox */}
          <div className={`w-5 h-5 rounded border-2 flex items-center justify-center mt-1 ${
            selected ? 'bg-blue-500 border-blue-500' : 'border-gray-300'
          }`}>
            {selected && <Check className="w-3.5 h-3.5 text-white" />}
          </div>

          {/* Match Details */}
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-2">
              <span className={`text-xs font-semibold px-2 py-1 rounded ${
                match.match_type === 'exact' ? 'bg-green-100 text-green-700' :
                match.match_type === 'fuzzy' ? 'bg-blue-100 text-blue-700' :
                'bg-purple-100 text-purple-700'
              }`}>
                {match.match_type.toUpperCase()}
              </span>
              <span className={`text-sm font-medium ${confidenceColor}`}>
                {(match.confidence * 100).toFixed(1)}% confidence
              </span>
              {match.is_composite && (
                <span className="text-xs bg-purple-100 text-purple-700 px-2 py-1 rounded">
                  Composite
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 gap-6">
              {/* Bank Side */}
              <div className="space-y-2">
                <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  Bank
                </div>
                <div className="flex items-center gap-2 text-sm">
                  <Calendar className="w-4 h-4 text-gray-400" />
                  {new Date(bank.date).toLocaleDateString()}
                </div>
                <div className="flex items-center gap-2 text-sm font-medium">
                  <DollarSign className="w-4 h-4 text-gray-400" />
                  ${bank.amount.toFixed(2)}
                </div>
                <div className="text-sm text-gray-700">
                  {bank.description}
                </div>
              </div>

              {/* Arrow */}
              <div className="flex items-center justify-center">
                <ChevronRight className="w-5 h-5 text-gray-400" />
              </div>

              {/* GL Side */}
              <div className="space-y-2">
                <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
                  General Ledger
                </div>
                <div className="flex items-center gap-2 text-sm">
                  <Calendar className="w-4 h-4 text-gray-400" />
                  {new Date(gl.date).toLocaleDateString()}
                </div>
                <div className="flex items-center gap-2 text-sm font-medium">
                  <DollarSign className="w-4 h-4 text-gray-400" />
                  ${gl.amount.toFixed(2)}
                </div>
                <div className="text-sm text-gray-700">
                  {gl.description}
                </div>
              </div>
            </div>

            {match.notes && (
              <div className="mt-3 text-xs text-gray-500 bg-gray-50 p-2 rounded">
                {match.notes}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default MatchConfirmation;
