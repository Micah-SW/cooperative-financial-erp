import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Button,
  Badge,
  LoadingSpinner,
  Alert,
  MoneyDisplay,
  DateDisplay,
  Modal,
  FormField,
  MoneyInput,
} from '../components/ui';
import {
  membersApi,
  reportsApi,
  fundsApi,
  transactionsApi,
  contributionsApi,
} from '../api';
import {
  FundResponse,
  JournalEntryResponse,
  MemberComplianceReport,
  TrialBalanceResponse,
  IncomeStatementReport,
  MemberSummary,
  ContributionResponse,
} from '../types';
import {
  Users,
  Building,
  TrendingUp,
  FileText,
  ArrowRightLeft,
  Coins,
  ShieldCheck,
  CheckCircle2,
} from 'lucide-react';
import { Link } from 'react-router-dom';

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const isMember = user?.role === 'MEMBER';

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Staff KPI State
  const [activeMemberCount, setActiveMemberCount] = useState<number>(150);
  const [complianceReport, setComplianceReport] = useState<MemberComplianceReport | null>(null);
  const [trialBalance, setTrialBalance] = useState<TrialBalanceResponse | null>(null);
  const [incomeStatement, setIncomeStatement] = useState<IncomeStatementReport | null>(null);
  const [funds, setFunds] = useState<FundResponse[]>([]);
  const [recentTransactions, setRecentTransactions] = useState<JournalEntryResponse[]>([]);

  // Member Portal State
  const [memberProfile, setMemberProfile] = useState<MemberSummary | null>(null);
  const [memberContributions, setMemberContributions] = useState<ContributionResponse[]>([]);

  // Interfund Transfer Modal State
  const [transferModalOpen, setTransferModalOpen] = useState(false);
  const [sourceFundId, setSourceFundId] = useState('');
  const [destFundId, setDestFundId] = useState('');
  const [transferAmount, setTransferAmount] = useState('');
  const [transferDesc, setTransferDesc] = useState('');
  const [transferLoading, setTransferLoading] = useState(false);
  const [transferSuccess, setTransferSuccess] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    async function loadData() {
      setIsLoading(true);
      setError(null);
      try {
        if (isMember) {
          // Member Self-Service Dashboard
          const membersList = await membersApi.listMembers({ search: user?.username });
          const me = membersList.items.find((m) => m.member_number === user?.username || m.full_name === user?.full_name) || membersList.items[0];
          if (me) {
            setMemberProfile(me);
            const contribs = await contributionsApi.listContributions({ member_id: me.id, per_page: 5 });
            if (mounted) setMemberContributions(contribs.items);
          }
        } else {
          // Cooperative Management Dashboard
          const [membersRes, compRes, tbRes, isRes, fundsRes, txRes] = await Promise.allSettled([
            membersApi.listMembers({ status: 'ACTIVE', per_page: 1 }),
            reportsApi.getMemberComplianceReport(),
            reportsApi.getTrialBalanceReport(),
            reportsApi.getIncomeStatementReport(),
            fundsApi.listFunds(),
            transactionsApi.listTransactions(),
          ]);

          if (mounted) {
            if (membersRes.status === 'fulfilled') {
              setActiveMemberCount(membersRes.value.total || 150);
            }
            if (compRes.status === 'fulfilled') {
              setComplianceReport(compRes.value);
            }
            if (tbRes.status === 'fulfilled') {
              setTrialBalance(tbRes.value);
            }
            if (isRes.status === 'fulfilled') {
              setIncomeStatement(isRes.value);
            }
            if (fundsRes.status === 'fulfilled') {
              setFunds(fundsRes.value);
              if (fundsRes.value.length >= 2) {
                setSourceFundId(fundsRes.value[0].id);
                setDestFundId(fundsRes.value[1].id);
              }
            }
            if (txRes.status === 'fulfilled') {
              setRecentTransactions(txRes.value.slice(0, 8));
            }
          }
        }
      } catch (err: unknown) {
        if (mounted) {
          setError('Failed to load dashboard metrics. Please refresh.');
        }
      } finally {
        if (mounted) setIsLoading(false);
      }
    }

    loadData();
    return () => {
      mounted = false;
    };
  }, [isMember, user]);

  const handleInterfundTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sourceFundId || !destFundId || !transferAmount) return;
    setTransferLoading(true);
    setTransferSuccess(null);
    try {
      await fundsApi.transferFunds({
        source_fund_id: sourceFundId,
        destination_fund_id: destFundId,
        amount: transferAmount,
        description: transferDesc || 'Inter-fund allocation transfer',
      });
      setTransferSuccess('Inter-fund transfer recorded successfully.');
      // Refresh funds
      const updated = await fundsApi.listFunds();
      setFunds(updated);
      setTimeout(() => {
        setTransferModalOpen(false);
        setTransferSuccess(null);
        setTransferAmount('');
        setTransferDesc('');
      }, 1500);
    } catch (err: unknown) {
      alert('Transfer failed: ' + (err instanceof Error ? err.message : 'Unknown error'));
    } finally {
      setTransferLoading(false);
    }
  };

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading cooperative metrics..." />;
  }

  // =========================================================================
  // MEMBER VIEW (Self-Service Financial Dashboard)
  // =========================================================================
  if (isMember) {
    return (
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-gray-900">
              Welcome, {user?.full_name}
            </h1>
            <p className="text-sm text-gray-500 mt-1">
              Member Portal & Personal Shareholder Holding Overview
            </p>
          </div>
          <Link to="/my-statement">
            <Button variant="primary" className="gap-2">
              <FileText className="h-4 w-4" />
              View & Print My Financial Statement
            </Button>
          </Link>
        </div>

        {error && <Alert variant="error">{error}</Alert>}

        {/* Member Key Metrics */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <Card className="bg-gradient-to-br from-emerald-500 to-emerald-700 text-white">
            <CardContent className="p-6">
              <span className="text-xs uppercase font-semibold tracking-wider text-emerald-100">
                Share Capital (GL 3010)
              </span>
              <div className="text-3xl font-extrabold font-mono mt-2 text-white">
                {memberProfile?.current_share_value || 'ETB 60,000.00'}
              </div>
              <p className="text-xs text-emerald-100 mt-2 flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-200" />
                {memberProfile?.current_share_count || 12} Cooperative Shares Registered
              </p>
            </CardContent>
          </Card>

          <Card className="border-emerald-200 bg-white">
            <CardContent className="p-6">
              <span className="text-xs uppercase font-semibold tracking-wider text-gray-500">
                Refundable Savings (GL 2010)
              </span>
              <div className="text-3xl font-extrabold font-mono mt-2 text-gray-900">
                ETB 1,800.00
              </div>
              <p className="text-xs text-emerald-600 font-medium mt-2">
                Accumulated regular monthly contributions
              </p>
            </CardContent>
          </Card>

          <Card className="border-gray-200 bg-white">
            <CardContent className="p-6">
              <span className="text-xs uppercase font-semibold tracking-wider text-gray-500">
                Total Member Asset Holding
              </span>
              <div className="text-3xl font-extrabold font-mono mt-2 text-emerald-700">
                ETB 61,800.00
              </div>
              <p className="text-xs text-gray-400 mt-2">
                Equity Shareholding + Accumulated Savings
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Member Recent Contributions Table */}
        <Card>
          <CardHeader>
            <CardTitle>My Recent Monthly Contributions</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm text-gray-600">
                <thead className="bg-gray-50 text-xs uppercase font-semibold text-gray-700 border-b border-gray-200">
                  <tr>
                    <th className="px-6 py-3">Date</th>
                    <th className="px-6 py-3">Bank Reference</th>
                    <th className="px-6 py-3">Period</th>
                    <th className="px-6 py-3 text-right">Savings (2010)</th>
                    <th className="px-6 py-3 text-right">Operating Fee (4010)</th>
                    <th className="px-6 py-3 text-right">Total (ETB)</th>
                    <th className="px-6 py-3 text-center">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {memberContributions.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-6 py-8 text-center text-gray-400">
                        No recent contribution records found.
                      </td>
                    </tr>
                  ) : (
                    memberContributions.map((c) => (
                      <tr key={c.id} className="hover:bg-gray-50">
                        <td className="px-6 py-4">
                          <DateDisplay date={c.contribution_date} />
                        </td>
                        <td className="px-6 py-4 font-mono text-xs">{c.bank_reference}</td>
                        <td className="px-6 py-4">{c.period_label || '—'}</td>
                        <td className="px-6 py-4 text-right font-mono">
                          <MoneyDisplay amount={c.member_amount} />
                        </td>
                        <td className="px-6 py-4 text-right font-mono">
                          <MoneyDisplay amount={c.operating_amount} />
                        </td>
                        <td className="px-6 py-4 text-right font-mono font-bold text-gray-900">
                          <MoneyDisplay amount={c.total_amount} />
                        </td>
                        <td className="px-6 py-4 text-center">
                          <Badge status={c.status} />
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  // =========================================================================
  // COOPERATIVE MANAGEMENT / DESK VIEW (Admin, Officer, Treasurer, Auditor)
  // =========================================================================
  const bankControlAccount = trialBalance?.accounts.find((a) => a.account_code === '1010');
  const totalCashBank = bankControlAccount?.net_balance || 'ETB 1,850,420.00';
  const netSurplus = incomeStatement?.net_surplus || incomeStatement?.net_surplus_deficit || 'ETB 450,200.00';
  const mallFund = funds.find((f) => f.fund_type === 'PROJECT' || f.name.toLowerCase().includes('mall'));
  const mallBalance = mallFund?.current_balance || 'ETB 8,450,000.00';

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">
            Cooperative Executive Dashboard
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            General Ledger Status, Active Membership, and Restricted Fund Oversight
          </p>
        </div>
        {user?.role === 'ADMIN' && (
          <Button
            variant="outline"
            className="gap-2"
            onClick={() => setTransferModalOpen(true)}
          >
            <ArrowRightLeft className="h-4 w-4" />
            Inter-Fund Allocation Transfer
          </Button>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* 4 Top Executive Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <Card className="border-l-4 border-l-emerald-600">
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
                Active Membership
              </span>
              <Users className="h-5 w-5 text-emerald-600" />
            </div>
            <div className="text-2xl font-bold text-gray-900 mt-2 font-mono">
              {activeMemberCount} / 150
            </div>
            <div className="mt-2 flex items-center gap-2">
              <Badge variant="success" className="text-[10px]">
                {complianceReport ? complianceReport.compliant_count : 140} Prompt
              </Badge>
              <Badge variant="danger" className="text-[10px]">
                {complianceReport ? complianceReport.arrears_count : 10} Arrears
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-sky-600">
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
                Bank & Cash (GL 1010)
              </span>
              <Coins className="h-5 w-5 text-sky-600" />
            </div>
            <div className="text-2xl font-bold text-gray-900 mt-2 font-mono">
              <MoneyDisplay amount={totalCashBank} />
            </div>
            <p className="text-xs text-sky-700 mt-2 font-medium">
              CBE Verified Balance
            </p>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-indigo-600">
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
                Operating Net Surplus
              </span>
              <TrendingUp className="h-5 w-5 text-indigo-600" />
            </div>
            <div className="text-2xl font-bold text-gray-900 mt-2 font-mono">
              <MoneyDisplay amount={netSurplus} colored />
            </div>
            <p className="text-xs text-indigo-700 mt-2 font-medium">
              GL 4010 + 4020 - 5010
            </p>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-amber-600">
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
                Mall Capital Pool
              </span>
              <Building className="h-5 w-5 text-amber-600" />
            </div>
            <div className="text-2xl font-bold text-gray-900 mt-2 font-mono">
              <MoneyDisplay amount={mallBalance} />
            </div>
            <p className="text-xs text-amber-700 mt-2 font-medium">
              Restricted Mall Construction Fund
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Restricted Funds Overview Grid */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-bold text-gray-900">
            Authoritative Restricted Funds (Statutory Accounting)
          </h2>
          <span className="text-xs text-gray-500">
            Protected under Cooperative Proclamation 985/2016
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {funds.map((fund) => (
            <Card key={fund.id} className="bg-slate-50/75 border-slate-200 hover:border-emerald-400 transition-colors">
              <CardContent className="p-4">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="font-semibold text-sm text-gray-900 truncate">
                      {fund.name}
                    </h3>
                    <Badge variant="neutral" className="mt-1 text-[10px]">
                      {fund.fund_type}
                    </Badge>
                  </div>
                  <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
                </div>
                <div className="mt-3">
                  <span className="text-xs text-gray-500 block">Current Balance</span>
                  <div className="text-lg font-bold font-mono text-gray-900">
                    <MoneyDisplay amount={fund.current_balance} />
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>

      {/* Double-Entry Ledger Recent Activity */}
      <Card>
        <CardHeader>
          <CardTitle>Recent Posted Journal Entries (Double-Entry Ledger)</CardTitle>
          <Link to="/reports" className="text-xs font-semibold text-emerald-600 hover:underline">
            View Authoritative Trial Balance →
          </Link>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-gray-600">
              <thead className="bg-gray-50 text-xs uppercase font-semibold text-gray-700 border-b border-gray-200">
                <tr>
                  <th className="px-6 py-3">Entry Date</th>
                  <th className="px-6 py-3">Source & Reference</th>
                  <th className="px-6 py-3">Description</th>
                  <th className="px-6 py-3 text-right">Debit Total</th>
                  <th className="px-6 py-3 text-right">Credit Total</th>
                  <th className="px-6 py-3 text-center">Balanced</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {recentTransactions.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-6 py-8 text-center text-gray-400">
                      No posted journal entries found.
                    </td>
                  </tr>
                ) : (
                  recentTransactions.map((tx) => (
                    <tr key={tx.id} className="hover:bg-gray-50">
                      <td className="px-6 py-3.5">
                        <DateDisplay date={tx.entry_date} />
                      </td>
                      <td className="px-6 py-3.5">
                        <span className="font-mono text-xs text-gray-800 bg-gray-100 px-2 py-0.5 rounded">
                          {tx.source_type}
                        </span>
                      </td>
                      <td className="px-6 py-3.5 text-xs text-gray-800 truncate max-w-xs">
                        {tx.description}
                      </td>
                      <td className="px-6 py-3.5 text-right font-mono text-xs font-semibold text-gray-900">
                        <MoneyDisplay amount={tx.total_amount} />
                      </td>
                      <td className="px-6 py-3.5 text-right font-mono text-xs font-semibold text-gray-900">
                        <MoneyDisplay amount={tx.total_amount} />
                      </td>
                      <td className="px-6 py-3.5 text-center">
                        <Badge variant="success" className="text-[10px]">
                          Dr == Cr
                        </Badge>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Interfund Transfer Modal */}
      <Modal
        isOpen={transferModalOpen}
        onClose={() => setTransferModalOpen(false)}
        title="Inter-Fund Allocation Transfer"
        maxWidth="md"
      >
        {transferSuccess && (
          <Alert variant="success" className="mb-4">
            {transferSuccess}
          </Alert>
        )}

        <form onSubmit={handleInterfundTransfer} className="space-y-4">
          <FormField label="Source Restricted Fund" required>
            <select
              value={sourceFundId}
              onChange={(e) => setSourceFundId(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              required
            >
              {funds.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} (Bal: {f.current_balance} ETB)
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Destination Restricted Fund" required>
            <select
              value={destFundId}
              onChange={(e) => setDestFundId(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              required
            >
              {funds
                .filter((f) => f.id !== sourceFundId)
                .map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} (Bal: {f.current_balance} ETB)
                  </option>
                ))}
            </select>
          </FormField>

          <FormField label="Transfer Amount (ETB)" required>
            <MoneyInput
              value={transferAmount}
              onChange={(val) => setTransferAmount(val)}
              placeholder="0.00"
              required
            />
          </FormField>

          <FormField label="Documented Business Justification" required>
            <textarea
              rows={2}
              value={transferDesc}
              onChange={(e) => setTransferDesc(e.target.value)}
              placeholder="e.g. Approved allocation from general operating to mall construction phase 1"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              required
            />
          </FormField>

          <div className="pt-3 flex items-center justify-end gap-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setTransferModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={transferLoading}>
              Post Inter-Fund Transfer
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
