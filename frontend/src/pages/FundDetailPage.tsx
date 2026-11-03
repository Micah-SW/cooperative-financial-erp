import React, { useEffect, useState, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { fundsApi } from '../api';
import { FundResponse } from '../types';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
} from '../components/ui';
import { ArrowLeft, PiggyBank, ShieldCheck } from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const FundDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [fund, setFund] = useState<FundResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadFund = useCallback(async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await fundsApi.getFund(id);
      setFund(res);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadFund();
  }, [loadFund]);

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading fund ledger..." />;
  }

  if (error || !fund) {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => navigate('/funds')} className="gap-2">
          <ArrowLeft className="h-4 w-4" /> Back to Funds
        </Button>
        <Alert variant="error">{error || 'Fund not found.'}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Button
          variant="outline"
          size="sm"
          onClick={() => navigate('/funds')}
          className="gap-1.5"
        >
          <ArrowLeft className="h-4 w-4" /> Back
        </Button>
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-gray-900">
              {fund.name}
            </h1>
            <Badge status={fund.is_active ? 'ACTIVE' : 'LOCKED'} />
          </div>
          <p className="text-xs text-gray-500 mt-0.5">
            Category: {fund.fund_type} • Ring-Fenced Statutory Fund
          </p>
        </div>
      </div>

      {/* Balance Card */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card className="border-l-4 border-l-emerald-600 bg-white">
          <CardContent className="p-6">
            <div className="flex items-center justify-between text-xs font-semibold text-gray-500 uppercase tracking-wider">
              <span>Verified General Ledger Balance</span>
              <PiggyBank className="h-5 w-5 text-emerald-600" />
            </div>
            <div className="text-3xl font-extrabold font-mono text-emerald-800 mt-2">
              <MoneyDisplay amount={fund.current_balance} />
            </div>
            <p className="text-xs text-emerald-600 mt-2 flex items-center gap-1 font-medium">
              <ShieldCheck className="h-4 w-4" /> Protected Under Cooperative Proclamation 985/2016
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Designated Statutory Purpose</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-gray-700 leading-relaxed">
            <p>{fund.description}</p>
            <div className="mt-4 pt-4 border-t border-gray-100 text-[11px] text-gray-400 font-mono">
              Created: {new Date(fund.created_at).toLocaleDateString()}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
