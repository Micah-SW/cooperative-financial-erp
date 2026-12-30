import { useLanguage } from '../context/LanguageContext';
import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { fundsApi } from '../api';
import { FundResponse, FundTransferCreate } from '../types';
import {
  Button,
  Card,
  Badge,
  Modal,
  KpiCard,
  FormField,
  MoneyInput,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
} from '../components/ui';
import { PiggyBank, ArrowRightLeft, ShieldCheck, Lock, ArrowRight } from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const FundsPage: React.FC = () => {
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canTransfer = user?.role === 'ADMIN' || user?.role === 'TREASURER';

  const [funds, setFunds] = useState<FundResponse[]>([]);

  const kpis = React.useMemo(() => {
    const operatingFund = funds.find(
      (f) => f.fund_type === 'OPERATING' || f.name.toLowerCase().includes('operating'),
    );
    const projectFund = funds.find(
      (f) => f.fund_type === 'PROJECT' || f.name.toLowerCase().includes('mall'),
    );
    const rentalFund = funds.find(
      (f) => f.fund_type === 'RENTAL_INCOME' || f.name.toLowerCase().includes('rental'),
    );
    const totalBalance = funds.reduce((acc, curr) => acc + (parseFloat(curr.current_balance) || 0), 0);

    return {
      totalCapital: totalBalance.toFixed(2),
      operatingBal: operatingFund?.current_balance || '0.00',
      projectBal: projectFund?.current_balance || '0.00',
      rentalBal: rentalFund?.current_balance || '0.00',
    };
  }, [funds]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Transfer Modal State
  const [isTransferModalOpen, setIsTransferModalOpen] = useState(false);
  const [transferSubmitting, setTransferSubmitting] = useState(false);
  const [transferError, setTransferError] = useState<string | null>(null);
  const [transferSuccess, setTransferSuccess] = useState<string | null>(null);
  const [transferData, setTransferData] = useState<FundTransferCreate>({
    source_fund_id: '',
    destination_fund_id: '',
    amount: '',
    description: '',
  });

  const loadFunds = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fundsApi.listFunds();
      setFunds(res);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadFunds();
  }, [loadFunds]);

  const handleTransferSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (transferData.source_fund_id === transferData.destination_fund_id) {
      setTransferError('Source and destination funds must be distinct.');
      return;
    }
    setTransferSubmitting(true);
    setTransferError(null);
    setTransferSuccess(null);
    try {
      await fundsApi.transferFunds(transferData);
      setTransferSuccess('Inter-fund allocation transfer successfully recorded and posted to GL.');
      setTimeout(() => {
        setIsTransferModalOpen(false);
        setTransferSuccess(null);
        setTransferData((prev) => ({ ...prev, amount: '', description: '' }));
      }, 1500);
      loadFunds();
    } catch (err: unknown) {
      setTransferError(getErrorMessage(err));
    } finally {
      setTransferSubmitting(false);
    }
  };

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading statutory restricted fund balances..." />;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <PiggyBank className="h-6 w-6 text-emerald-600" />
            {language === 'am' ? 'ፈንዶችና መጠባበቂያዎች' : 'Funds and reserves'}
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            {language === 'am'
              ? 'የፈንድ ቀሪ ሂሳብና ዝውውርን ይመልከቱ።'
              : 'Check balances and review transfers between funds.'}
          </p>
        </div>

        {canTransfer && (
          <Button variant="primary" onClick={() => setIsTransferModalOpen(true)} className="gap-2">
            <ArrowRightLeft className="h-4 w-4" />
            Inter-Fund Transfer
          </Button>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Institutional KPI Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Total Ring-Fenced Capital"
          value={`ETB ${parseFloat(kpis.totalCapital).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={PiggyBank}
          variant="default"
          subtitle="All restricted & common funds"
        />
        <KpiCard
          title="Operating Fund Liquidity"
          value={`ETB ${parseFloat(kpis.operatingBal).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={PiggyBank}
          variant="primary"
          subtitle="Unrestricted operational float"
        />
        <KpiCard
          title="Restricted Project Fund"
          value={`ETB ${parseFloat(kpis.projectBal).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={ShieldCheck}
          variant="default"
          subtitle="Mall construction milestone pool"
        />
        <KpiCard
          title="Rental Surplus & Escrow"
          value={`ETB ${parseFloat(kpis.rentalBal).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={Lock}
          variant="success"
          subtitle="UBR-3 segregated union reserve"
        />
      </div>

      {/* Ring-Fencing Compliance Callout */}
      <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl flex items-start gap-3 text-xs text-emerald-950">
        <Lock className="h-5 w-5 text-emerald-700 shrink-0 mt-0.5" />
        <div>
          <p className="font-bold text-sm text-emerald-900">Fund Segregation & Ring-Fencing Mandate:</p>
          <p className="mt-0.5 leading-relaxed">
            Funds deposited for capital development (Mall Construction) or statutory emergency reserves
            are protected from unapproved operational commingling. All transfers between restricted pools
            require board-authorized justification and symmetrical General Ledger postings.
          </p>
        </div>
      </div>

      {/* Funds Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {funds.map((fund) => (
          <Card
            key={fund.id}
            className="hover:border-emerald-500 transition-colors flex flex-col justify-between"
          >
            <div>
              <div className="p-5 border-b border-gray-100 flex items-start justify-between">
                <div>
                  <h3 className="font-bold text-base text-gray-900">{fund.name}</h3>
                  <Badge variant="neutral" className="mt-1 text-[10px]">
                    {fund.fund_type}
                  </Badge>
                </div>
                <ShieldCheck className="h-5 w-5 text-emerald-600 shrink-0" />
              </div>

              <div className="p-5 space-y-4">
                <div>
                  <span className="text-xs uppercase font-semibold text-gray-400 tracking-wider block">
                    Current Verified Balance
                  </span>
                  <div className="text-2xl font-bold font-mono text-gray-900 mt-1">
                    <MoneyDisplay amount={fund.current_balance} />
                  </div>
                </div>

                <p className="text-xs text-gray-600 leading-relaxed">
                  {fund.description || 'Statutory designated cooperative fund pool.'}
                </p>
              </div>
            </div>

            <div className="p-4 bg-gray-50/75 border-t border-gray-100 flex items-center justify-between text-xs">
              <span className="text-gray-500 font-mono text-[11px]">
                Status: {fund.is_active ? 'ACTIVE' : 'LOCKED'}
              </span>
              <Button
                size="sm"
                variant="outline"
                className="gap-1 text-xs py-1"
                onClick={() => navigate(`/funds/${fund.id}`)}
              >
                Fund Details <ArrowRight className="h-3 w-3" />
              </Button>
            </div>
          </Card>
        ))}
      </div>

      {/* Interfund Transfer Modal */}
      <Modal
        isOpen={isTransferModalOpen}
        onClose={() => setIsTransferModalOpen(false)}
        title="Inter-Fund Allocation Transfer"
        maxWidth="md"
      >
        {transferError && (
          <Alert variant="error" className="mb-4">
            {transferError}
          </Alert>
        )}
        {transferSuccess && (
          <Alert variant="success" className="mb-4">
            {transferSuccess}
          </Alert>
        )}

        <form onSubmit={handleTransferSubmit} className="space-y-4">
          <FormField label="Source Fund (Debit / Outflow)" required>
            <select
              value={transferData.source_fund_id}
              onChange={(e) =>
                setTransferData({
                  ...transferData,
                  source_fund_id: e.target.value,
                  destination_fund_id: '',
                })
              }
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              required
            >
              <option value="">Select source</option>
              {funds.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} (Bal: {f.current_balance} ETB)
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Destination Fund (Credit / Inflow)" required>
            <select
              value={transferData.destination_fund_id}
              onChange={(e) => setTransferData({ ...transferData, destination_fund_id: e.target.value })}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              required
            >
              <option value="">Select destination</option>
              {funds
                .filter((f) => f.id !== transferData.source_fund_id)
                .map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} (Bal: {f.current_balance} ETB)
                  </option>
                ))}
            </select>
          </FormField>

          <FormField label="Transfer Amount (ETB)" required>
            <MoneyInput
              value={transferData.amount}
              onChange={(val) => setTransferData({ ...transferData, amount: val })}
              placeholder="0.00"
              required
            />
          </FormField>

          <FormField label="Documented Business Justification" required>
            <textarea
              rows={2}
              required
              value={transferData.description}
              onChange={(e) => setTransferData({ ...transferData, description: e.target.value })}
              placeholder="e.g. Authorized board resolution transfer from general operating to mall construction phase 1"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setIsTransferModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={transferSubmitting}>
              Execute Transfer
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
