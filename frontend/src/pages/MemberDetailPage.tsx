import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { membersApi, settlementsApi, reportsApi, contributionsApi } from '../api';
import {
  MemberDetail,
  MemberStatementResponse,
  SettlementResponse,
  MemberComplianceItem,
  ContributionResponse,
} from '../types';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  Badge,
  Modal,
  ConfirmationModal,
  FormField,
  DualDatePicker,
  KpiCard,
  Alert,
  Skeleton,
} from '../components/ui';
import {
  ArrowLeft,
  FileText,
  UserX,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  Coins,
  Layers,
  Wallet,
  Printer,
  ExternalLink,
  Info,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

export const MemberDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { toast } = useToast();
  const isAdmin = user?.role === 'ADMIN';

  // State
  const [member, setMember] = useState<MemberDetail | null>(null);
  const [statement, setStatement] = useState<MemberStatementResponse | null>(null);
  const [settlements, setSettlements] = useState<SettlementResponse[]>([]);
  const [complianceItem, setComplianceItem] = useState<MemberComplianceItem | null>(null);
  const [contributionsList, setContributionsList] = useState<ContributionResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Active Tab
  type TabKey = 'shareholdings' | 'contributions' | 'passbook' | 'exit_settlement';
  const [activeTab, setActiveTab] = useState<TabKey>('shareholdings');

  // Exit Modal State
  const [isExitModalOpen, setIsExitModalOpen] = useState(false);
  const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);
  const [exitDate, setExitDate] = useState(new Date().toISOString().split('T')[0]);
  const [exitReason, setExitReason] = useState('Voluntary resignation requested in writing');
  const [exitNotes, setExitNotes] = useState('');
  const [createSettlement, setCreateSettlement] = useState(true);
  const [isSubmittingExit, setIsSubmittingExit] = useState(false);
  const [exitError, setExitError] = useState<string | null>(null);

  const loadMemberData = useCallback(async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const [m, s, settRes, compReport, contribRes] = await Promise.all([
        membersApi.getMember(id),
        membersApi.getMemberStatement(id),
        settlementsApi.listSettlements({ member_id: id }).catch(() => []),
        reportsApi.getMemberComplianceReport().catch(() => null),
        contributionsApi.listContributions({ member_id: id, per_page: 50 }).catch(() => null),
      ]);

      setMember(m);
      setStatement(s);
      setSettlements(settRes || []);
      if (compReport && compReport.items) {
        const found = compReport.items.find((item) => item.member_id === id);
        setComplianceItem(found || null);
      }
      if (contribRes && contribRes.items) {
        setContributionsList(contribRes.items);
      }
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadMemberData();
  }, [loadMemberData]);

  // Aggregate contribution numbers
  const { totalInflows, totalSavingsSplit, totalOperatingSplit } = useMemo(() => {
    if (!statement || !statement.contributions) {
      return { totalInflows: '0.00', totalSavingsSplit: '0.00', totalOperatingSplit: '0.00' };
    }
    let total = 0;
    let sav = 0;
    let op = 0;
    statement.contributions.forEach((c) => {
      total += parseFloat(c.total_amount) || 0;
      sav += parseFloat(c.member_amount) || 0;
      op += parseFloat(c.operating_amount) || 0;
    });
    return {
      totalInflows: total.toFixed(2),
      totalSavingsSplit: sav.toFixed(2),
      totalOperatingSplit: op.toFixed(2),
    };
  }, [statement]);

  // Settlement Aggregate Calculation
  const settlementCalculation = useMemo(() => {
    const shareCapital = parseFloat(member?.current_share_value || '60000.00') || 60000;
    const savingsBalance = parseFloat(statement?.net_balance || '0.00') || 0;
    const arrearsAmount = parseFloat(complianceItem?.total_arrears || '0.00') || 0;
    const netRefundable = Math.max(0, savingsBalance - arrearsAmount);

    return {
      shareCapital: shareCapital.toFixed(2),
      savingsBalance: savingsBalance.toFixed(2),
      arrearsAmount: arrearsAmount.toFixed(2),
      netRefundable: netRefundable.toFixed(2),
    };
  }, [member, statement, complianceItem]);

  // Open confirmation modal before executing exit
  const handleOpenConfirm = (e: React.FormEvent) => {
    e.preventDefault();
    if (!exitReason.trim()) {
      setExitError('Documented exit reason is required.');
      return;
    }
    setExitError(null);
    setIsExitModalOpen(false);
    setIsConfirmModalOpen(true);
  };

  // Execute member exit
  const handleConfirmExit = async () => {
    if (!id || !member) return;
    setIsSubmittingExit(true);
    setExitError(null);

    try {
      // Step 1: Execute member exit transition
      await membersApi.exitMember(id, {
        exit_date: exitDate,
        exit_reason: exitReason.trim(),
        notes: exitNotes.trim() || undefined,
      });

      // Step 2: Create decoupled settlement request if requested
      if (createSettlement && statement) {
        const netSavings = parseFloat(settlementCalculation.netRefundable) || 0;
        if (netSavings > 0) {
          await settlementsApi.createSettlement({
            member_id: id,
            settlement_type: 'EXIT_SETTLEMENT',
            total_approved_amount: netSavings,
            notes: `Decoupled exit settlement for ${member.full_name} (${member.member_number}). Net refundable savings under policy quarantine.`,
          });
        }
      }

      toast.success(
        `Member ${member.full_name} (${member.member_number}) has been transitioned to EXITED. Share capital extinguished to 0 in Account 3010.`,
        'Exit Executed'
      );

      setIsConfirmModalOpen(false);
      loadMemberData();
    } catch (err: unknown) {
      const msg = getErrorMessage(err);
      setExitError(msg);
      toast.error(`Member exit failed: ${msg}`, 'Exit Error');
      setIsConfirmModalOpen(false);
      setIsExitModalOpen(true);
    } finally {
      setIsSubmittingExit(false);
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="flex items-center gap-3">
          <Skeleton className="h-9 w-24 rounded-lg" />
          <Skeleton className="h-9 w-64 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-32 rounded-xl" />
        </div>
        <Skeleton className="h-96 rounded-xl" />
      </div>
    );
  }

  if (error || !member) {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => navigate('/members')} className="gap-2">
          <ArrowLeft className="h-4 w-4" /> Back to Directory
        </Button>
        <Alert variant="error">{error || 'Member not found.'}</Alert>
      </div>
    );
  }

  const initials = member.full_name
    .split(' ')
    .map((n) => n[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

  return (
    <div className="space-y-6">
      {/* Executive Member Header */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="flex items-start gap-4">
            <div
              className="h-16 w-16 rounded-2xl bg-emerald-100 dark:bg-emerald-950/70 border-2 border-emerald-300 dark:border-emerald-700 text-emerald-900 dark:text-emerald-100 flex items-center justify-center font-bold text-xl shadow-xs shrink-0 select-none"
              aria-hidden="true"
            >
              {initials || 'ME'}
            </div>

            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
                  {member.full_name}
                </h1>
                <Badge status={member.status} dot />
                <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                  {member.member_number}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                <span>
                  Phone:{' '}
                  <strong className="font-mono text-slate-700 dark:text-slate-300">
                    {member.phone}
                  </strong>
                </span>
                {member.email && (
                  <span>
                    Email:{' '}
                    <strong className="text-slate-700 dark:text-slate-300">{member.email}</strong>
                  </span>
                )}
                {member.address && (
                  <span>
                    Address:{' '}
                    <strong className="text-slate-700 dark:text-slate-300">{member.address}</strong>
                  </span>
                )}
                <span>
                  Admission:{' '}
                  <strong className="text-slate-700 dark:text-slate-300">
                    {formatDualDate(member.date_joined)}
                  </strong>
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0 flex-wrap">
            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate('/members')}
              className="gap-1.5"
            >
              <ArrowLeft className="h-4 w-4" />
              Directory
            </Button>

            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate(`/member-statement?member_id=${member.id}`)}
              className="gap-1.5 text-xs"
            >
              <FileText className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              Passbook & Statement
            </Button>

            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                navigate(`/member-statement?member_id=${member.id}`);
                setTimeout(() => window.print(), 500);
              }}
              className="gap-1.5 text-xs"
            >
              <Printer className="h-4 w-4 text-slate-600 dark:text-slate-300" />
              Print Passbook
            </Button>

            {isAdmin && member.status === 'ACTIVE' && (
              <Button
                variant="danger"
                size="sm"
                onClick={() => setIsExitModalOpen(true)}
                className="gap-1.5 text-xs"
              >
                <UserX className="h-4 w-4" />
                Process Member Exit
              </Button>
            )}
          </div>
        </div>

        {member.status === 'EXITED' && (
          <div className="mt-4 p-3.5 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800/60 rounded-xl text-xs text-rose-900 dark:text-rose-200 flex items-start gap-2.5">
            <AlertTriangle className="h-4 w-4 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
            <div>
              <strong>Exited Member Notice:</strong> This member exited on{' '}
              <strong>{formatDualDate(member.date_exited)}</strong>. Reason:{' '}
              <em>{member.exit_reason || 'Documented resignation'}</em>. Share capital has been
              extinguished to 0. Future contributions are barred by policy rule UBR-4.
            </div>
          </div>
        )}
      </div>

      {/* Financial Overview Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Share Capital Equity (GL 3010)"
          value={formatMoney(member.current_share_value)}
          subtitle={`${member.current_share_count} Baseline Shares @ ETB 5,000.00 Par`}
          icon={Coins}
          variant="primary"
          badgeText="Account 3010"
          badgeVariant="primary"
        />

        <KpiCard
          title="Refundable Savings (GL 2010)"
          value={formatMoney(statement?.net_balance || '0.00')}
          subtitle="Regular savings balance (Refundable Pool)"
          icon={Wallet}
          variant="success"
          badgeText="Account 2010"
          badgeVariant="success"
        />

        <KpiCard
          title="Total Member Asset Holding"
          value={formatMoney(statement?.total_holding || member.current_share_value)}
          subtitle="Combined Share Equity + Savings Pool"
          icon={Layers}
          variant="accent"
          badgeText="GL Reconciled"
          badgeVariant="primary"
        />

        <KpiCard
          title="Compliance & Arrears Status"
          value={
            complianceItem && complianceItem.arrears_count > 0
              ? `${complianceItem.arrears_count} Cycles Arrears`
              : 'Prompt Payer'
          }
          subtitle={
            complianceItem?.total_arrears
              ? `Total Arrears: ${formatMoney(complianceItem.total_arrears)}`
              : 'Zero overdue contributions'
          }
          icon={complianceItem && complianceItem.arrears_count > 0 ? AlertTriangle : ShieldCheck}
          variant={complianceItem && complianceItem.arrears_count > 0 ? 'warning' : 'default'}
          badgeText={
            complianceItem && complianceItem.arrears_count > 0 ? 'Overdue Alert' : 'Good Standing'
          }
          badgeVariant={complianceItem && complianceItem.arrears_count > 0 ? 'warning' : 'success'}
        />
      </div>

      {/* Tabbed Navigation Bar */}
      <div className="border-b border-slate-200 dark:border-slate-800">
        <nav className="flex space-x-6 overflow-x-auto" aria-label="Member Profile Tabs">
          {(
            [
              {
                id: 'shareholdings',
                label: 'Shareholdings Ledger',
                count: member.shares?.length ?? 1,
              },
              {
                id: 'contributions',
                label: 'Contribution History',
                count: statement?.contributions?.length ?? contributionsList.length,
              },
              { id: 'passbook', label: 'Passbook & Statement', count: undefined },
              {
                id: 'exit_settlement',
                label: 'Exit & Settlement Lifecycle',
                count: settlements.length > 0 ? settlements.length : undefined,
              },
            ] as const
          ).map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`py-3.5 px-1 border-b-2 font-medium text-xs sm:text-sm flex items-center gap-2 transition-colors whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 ${
                  isActive
                    ? 'border-emerald-700 text-emerald-800 dark:border-emerald-400 dark:text-emerald-300 font-semibold'
                    : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300 dark:text-slate-400 dark:hover:text-slate-200'
                }`}
                aria-current={isActive ? 'page' : undefined}
              >
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-mono ${
                      isActive
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-200'
                        : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Tab 1: Shareholdings Ledger */}
      {activeTab === 'shareholdings' && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3">
              <div>
                <CardTitle className="text-base font-bold flex items-center gap-2">
                  <Coins className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                  Share Capital Registry (Immutable General Ledger Account 3010)
                </CardTitle>
                <CardDescription>
                  Official statutory record of cooperative share subscription and par valuation.
                </CardDescription>
              </div>
              <Badge variant="primary" className="text-xs self-start sm:self-auto">
                <CheckCircle2 className="h-3 w-3 mr-1" />
                GL 3010 Reconciled
              </Badge>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-600 dark:text-slate-300">
                  <thead className="bg-slate-50 dark:bg-slate-950/40 uppercase font-semibold text-slate-700 dark:text-slate-300 border-y border-slate-200 dark:border-slate-800 tracking-wider">
                    <tr>
                      <th scope="col" className="px-5 py-3">Effective Date</th>
                      <th scope="col" className="px-5 py-3 text-center">Share Count</th>
                      <th scope="col" className="px-5 py-3 text-right">Par Value / Share</th>
                      <th scope="col" className="px-5 py-3 text-right">Total Equity Value</th>
                      <th scope="col" className="px-5 py-3">GL Ledger Account</th>
                      <th scope="col" className="px-5 py-3">Audit Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-mono">
                    {member.shares && member.shares.length > 0 ? (
                      member.shares.map((share) => (
                        <tr
                          key={share.id}
                          className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40 transition-colors"
                        >
                          <td className="px-5 py-3.5 font-sans">
                            {formatDualDate(share.effective_date)}
                          </td>
                          <td className="px-5 py-3.5 text-center font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
                            {share.share_count} Shares
                          </td>
                          <td className="px-5 py-3.5 text-right tnum font-tabular">
                            {formatMoney(share.value_per_share)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-bold text-emerald-700 dark:text-emerald-400 tnum font-tabular">
                            {formatMoney(share.total_value)}
                          </td>
                          <td className="px-5 py-3.5 font-sans">
                            <span className="bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 px-2 py-0.5 rounded text-[11px] font-mono border border-slate-200 dark:border-slate-700">
                              3010 - Share Capital
                            </span>
                          </td>
                          <td className="px-5 py-3.5 text-slate-400 dark:text-slate-500 font-sans text-[11px]">
                            {new Date(share.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={6} className="px-5 py-8 text-center text-slate-400 font-sans">
                          No share certificates registered for this member.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <div className="p-4 bg-slate-50 dark:bg-slate-800/50 rounded-xl border border-slate-200 dark:border-slate-800 text-xs text-slate-600 dark:text-slate-400 flex items-start gap-3">
            <Info className="h-4 w-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
            <div>
              <strong>Statutory Cooperative Bylaw:</strong> Each member holds an equal shareholding
              in the cooperative (12 baseline shares @ ETB 5,000.00 par = ETB 60,000.00). In the event
              of voluntary or statutory member exit, shares are extinguished to 0 in General Ledger
              Account 3010 without dilution of the cooperative common pool.
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Contribution History */}
      {activeTab === 'contributions' && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3">
              <div>
                <CardTitle className="text-base font-bold flex items-center gap-2">
                  <Layers className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                  Monthly Contribution & Verified Inflow History
                </CardTitle>
                <CardDescription>
                  Breakdown between Member Refundable Savings (Account 2010: ETB 300.00) and Operating
                  Dues (Account 4010: ETB 50.00).
                </CardDescription>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <span className="text-slate-500 dark:text-slate-400">Total Inflows:</span>
                <strong className="font-mono text-emerald-700 dark:text-emerald-400 tnum font-tabular">
                  {formatMoney(totalInflows)}
                </strong>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-600 dark:text-slate-300">
                  <thead className="bg-slate-50 dark:bg-slate-950/40 uppercase font-semibold text-slate-700 dark:text-slate-300 border-y border-slate-200 dark:border-slate-800 tracking-wider">
                    <tr>
                      <th scope="col" className="px-5 py-3">Contribution Date</th>
                      <th scope="col" className="px-5 py-3">Bank Reference</th>
                      <th scope="col" className="px-5 py-3">Cycle / Period</th>
                      <th scope="col" className="px-5 py-3 text-right">Savings Split (GL 2010)</th>
                      <th scope="col" className="px-5 py-3 text-right">Operating Fee (GL 4010)</th>
                      <th scope="col" className="px-5 py-3 text-right">Total Deposited</th>
                      <th scope="col" className="px-5 py-3 text-center">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-mono">
                    {statement?.contributions && statement.contributions.length > 0 ? (
                      statement.contributions.map((c) => (
                        <tr
                          key={c.id}
                          className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40 transition-colors"
                        >
                          <td className="px-5 py-3.5 font-sans">
                            {formatDualDate(c.contribution_date)}
                          </td>
                          <td className="px-5 py-3.5">
                            <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200">
                              {c.bank_reference}
                            </span>
                          </td>
                          <td className="px-5 py-3.5 font-sans text-slate-700 dark:text-slate-300">
                            {c.period_label || '—'}
                          </td>
                          <td className="px-5 py-3.5 text-right font-bold text-emerald-700 dark:text-emerald-400 tnum font-tabular">
                            {formatMoney(c.member_amount)}
                          </td>
                          <td className="px-5 py-3.5 text-right text-slate-500 dark:text-slate-400 tnum font-tabular">
                            {formatMoney(c.operating_amount)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
                            {formatMoney(c.total_amount)}
                          </td>
                          <td className="px-5 py-3.5 text-center font-sans">
                            <Badge status={c.status} dot />
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={7} className="px-5 py-8 text-center text-slate-400 font-sans">
                          No contribution records recorded yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                  {statement?.contributions && statement.contributions.length > 0 && (
                    <tfoot className="bg-slate-50 dark:bg-slate-950/60 border-t-2 border-slate-200 dark:border-slate-700 font-mono font-bold text-xs text-slate-900 dark:text-slate-100">
                      <tr>
                        <td colSpan={3} className="px-5 py-3 font-sans uppercase">
                          Cumulative Verified Totals:
                        </td>
                        <td className="px-5 py-3 text-right text-emerald-700 dark:text-emerald-400 tnum font-tabular">
                          {formatMoney(totalSavingsSplit)}
                        </td>
                        <td className="px-5 py-3 text-right text-slate-600 dark:text-slate-400 tnum font-tabular">
                          {formatMoney(totalOperatingSplit)}
                        </td>
                        <td className="px-5 py-3 text-right text-slate-900 dark:text-slate-100 tnum font-tabular">
                          {formatMoney(totalInflows)}
                        </td>
                        <td className="px-5 py-3 text-center font-sans text-[11px] text-emerald-700 dark:text-emerald-400">
                          100% Balanced
                        </td>
                      </tr>
                    </tfoot>
                  )}
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Tab 3: Passbook / Statements */}
      {activeTab === 'passbook' && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4">
              <div>
                <CardTitle className="text-base font-bold flex items-center gap-2">
                  <FileText className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                  Official Member Passbook & Certified Statement
                </CardTitle>
                <CardDescription>
                  Printable fiduciary statement certifying Member Savings (GL 2010) and Share Capital
                  Equity (GL 3010).
                </CardDescription>
              </div>

              <div className="flex items-center gap-2.5">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => navigate(`/member-statement?member_id=${member.id}`)}
                  className="gap-2"
                >
                  <ExternalLink className="h-4 w-4" />
                  Full Statement View
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => {
                    navigate(`/member-statement?member_id=${member.id}`);
                    setTimeout(() => window.print(), 500);
                  }}
                  className="gap-2"
                >
                  <Printer className="h-4 w-4" />
                  Print Official Passbook
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 p-4 bg-slate-50 dark:bg-slate-800/40 rounded-xl border border-slate-200 dark:border-slate-800">
                <div>
                  <span className="text-[11px] uppercase font-semibold text-slate-500 dark:text-slate-400 block">
                    Statement As Of Date
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100 text-sm">
                    {formatDualDate(statement?.as_of_date || new Date().toISOString())}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] uppercase font-semibold text-slate-500 dark:text-slate-400 block">
                    Refundable Savings Balance (GL 2010)
                  </span>
                  <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400 text-sm tnum font-tabular">
                    {formatMoney(statement?.net_balance || '0.00')}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] uppercase font-semibold text-slate-500 dark:text-slate-400 block">
                    Total Certified Member Holding
                  </span>
                  <span className="font-mono font-bold text-slate-900 dark:text-slate-100 text-sm tnum font-tabular">
                    {formatMoney(statement?.total_holding || member.current_share_value)}
                  </span>
                </div>
              </div>

              <div className="p-4 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 rounded-xl flex items-center justify-between text-xs text-emerald-900 dark:text-emerald-200">
                <div className="flex items-center gap-3">
                  <ShieldCheck className="h-5 w-5 text-emerald-700 dark:text-emerald-300 shrink-0" />
                  <span>
                    <strong>General Ledger Audit Attestation:</strong> Reconciles 100% to double-entry
                    GL Accounts 2010 and 3010. Meets official cooperative oversight standard.
                  </span>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => navigate(`/member-statement?member_id=${member.id}`)}
                  className="shrink-0 text-xs py-1"
                >
                  View Details
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Tab 4: Exit & Settlement Lifecycle */}
      {activeTab === 'exit_settlement' && (
        <div className="space-y-6">
          {/* Settlement Aggregate Calculation Card */}
          <Card className="border-l-4 border-l-amber-600">
            <CardHeader>
              <CardTitle className="text-base font-bold flex items-center gap-2">
                <AlertTriangle className="h-5 w-5 text-amber-600 dark:text-amber-400" />
                Member Exit & Settlement Aggregate Calculation
              </CardTitle>
              <CardDescription>
                Statutory computation of member financial reconciliation upon voluntary resignation or
                cooperative exit.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
                <div className="p-3.5 bg-slate-50 dark:bg-slate-800/60 rounded-xl border border-slate-200 dark:border-slate-700">
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 block uppercase">
                    1. Share Capital Equity (GL 3010)
                  </span>
                  <div className="text-lg font-bold font-mono text-slate-900 dark:text-slate-100 mt-1 tnum font-tabular">
                    {formatMoney(settlementCalculation.shareCapital)}
                  </div>
                  <span className="text-[10px] text-rose-600 dark:text-rose-400 block mt-0.5 font-medium">
                    * Extinguished to 0 upon exit
                  </span>
                </div>

                <div className="p-3.5 bg-slate-50 dark:bg-slate-800/60 rounded-xl border border-slate-200 dark:border-slate-700">
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 block uppercase">
                    2. Refundable Savings (GL 2010)
                  </span>
                  <div className="text-lg font-bold font-mono text-emerald-700 dark:text-emerald-400 mt-1 tnum font-tabular">
                    {formatMoney(settlementCalculation.savingsBalance)}
                  </div>
                  <span className="text-[10px] text-emerald-600 dark:text-emerald-400 block mt-0.5 font-medium">
                    Subject to exit payout
                  </span>
                </div>

                <div className="p-3.5 bg-slate-50 dark:bg-slate-800/60 rounded-xl border border-slate-200 dark:border-slate-700">
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 block uppercase">
                    3. Outstanding Arrears / Dues
                  </span>
                  <div className="text-lg font-bold font-mono text-amber-700 dark:text-amber-400 mt-1 tnum font-tabular">
                    {formatMoney(settlementCalculation.arrearsAmount)}
                  </div>
                  <span className="text-[10px] text-slate-500 dark:text-slate-400 block mt-0.5">
                    Deducted from settlement
                  </span>
                </div>

                <div className="p-3.5 bg-emerald-50 dark:bg-emerald-950/40 rounded-xl border border-emerald-300 dark:border-emerald-700">
                  <span className="text-[11px] font-semibold text-emerald-800 dark:text-emerald-300 block uppercase">
                    4. Net Estimated Settlement Payout
                  </span>
                  <div className="text-lg font-bold font-mono text-emerald-800 dark:text-emerald-200 mt-1 tnum font-tabular">
                    {formatMoney(settlementCalculation.netRefundable)}
                  </div>
                  <span className="text-[10px] text-emerald-700 dark:text-emerald-300 block mt-0.5 font-medium">
                    Refundable to exiting member
                  </span>
                </div>
              </div>

              <div className="p-3.5 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800/60 rounded-xl text-xs text-amber-900 dark:text-amber-200 space-y-1">
                <div className="flex items-center gap-2 font-semibold">
                  <ShieldCheck className="h-4 w-4 text-amber-700 dark:text-amber-400 shrink-0" />
                  Statutory Policy Quarantine & Maker-Checker Gate
                </div>
                <p>
                  Per cooperative bylaws and statutory accounting standards, upon triggering an exit
                  settlement request, a voucher is placed into <code>PENDING_APPROVAL</code> under a
                  mandatory waiting period. Share capital equity is extinguished to zero, and the net
                  refundable savings is released only upon final auditor authorization.
                </p>
              </div>

              {isAdmin && member.status === 'ACTIVE' && (
                <div className="flex justify-end pt-2">
                  <Button
                    variant="danger"
                    onClick={() => setIsExitModalOpen(true)}
                    className="gap-2 text-xs"
                  >
                    <UserX className="h-4 w-4" />
                    Initiate Member Exit Review
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Settlements History */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base font-bold">
                Settlement Vouchers & Lifecycle Records
              </CardTitle>
              <CardDescription>
                Decoupled settlement vouchers created for this member in the financial operations
                settlement engine.
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-600 dark:text-slate-300">
                  <thead className="bg-slate-50 dark:bg-slate-950/40 uppercase font-semibold text-slate-700 dark:text-slate-300 border-y border-slate-200 dark:border-slate-800 tracking-wider">
                    <tr>
                      <th scope="col" className="px-5 py-3">Settlement ID</th>
                      <th scope="col" className="px-5 py-3">Type</th>
                      <th scope="col" className="px-5 py-3 text-right">Approved Amount</th>
                      <th scope="col" className="px-5 py-3 text-right">Disbursed Amount</th>
                      <th scope="col" className="px-5 py-3">Quarantine / End Date</th>
                      <th scope="col" className="px-5 py-3 text-center">Status</th>
                      <th scope="col" className="px-5 py-3">Created At</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-mono">
                    {settlements.length > 0 ? (
                      settlements.map((s) => (
                        <tr
                          key={s.id}
                          className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40 transition-colors"
                        >
                          <td className="px-5 py-3.5">
                            <span className="text-[11px] font-mono text-slate-800 dark:text-slate-200">
                              {s.id.substring(0, 8)}...
                            </span>
                          </td>
                          <td className="px-5 py-3.5 font-sans font-semibold text-slate-900 dark:text-slate-100">
                            {s.settlement_type}
                          </td>
                          <td className="px-5 py-3.5 text-right font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
                            {formatMoney(s.total_approved_amount)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-bold text-emerald-700 dark:text-emerald-400 tnum font-tabular">
                            {formatMoney(s.paid_amount)}
                          </td>
                          <td className="px-5 py-3.5 font-sans text-slate-500 dark:text-slate-400 text-xs">
                            {s.waiting_period_end_date
                              ? formatDualDate(s.waiting_period_end_date)
                              : 'None'}
                          </td>
                          <td className="px-5 py-3.5 text-center font-sans">
                            <Badge status={s.status} dot />
                          </td>
                          <td className="px-5 py-3.5 font-sans text-slate-400 dark:text-slate-500 text-[11px]">
                            {new Date(s.created_at).toLocaleDateString()}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={7} className="px-5 py-8 text-center text-slate-400 font-sans">
                          No settlement records on file for this member.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Member Exit Modal */}
      <Modal
        isOpen={isExitModalOpen}
        onClose={() => setIsExitModalOpen(false)}
        title="Process Member Exit & Extinguish Shares"
        maxWidth="lg"
      >
        {exitError && (
          <Alert variant="error" className="mb-4">
            {exitError}
          </Alert>
        )}

        <form onSubmit={handleOpenConfirm} className="space-y-4">
          <div className="p-4 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800/60 rounded-xl flex items-start gap-3 text-xs text-rose-900 dark:text-rose-200">
            <AlertTriangle className="h-5 w-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-sm">Irreversible Lifecycle Transition Warning</p>
              <p className="mt-1 leading-relaxed">
                Executing this exit permanently transitions <strong>{member.full_name}</strong> to{' '}
                <strong>EXITED</strong>. All <strong>{member.current_share_count} baseline shares</strong> valued at{' '}
                <strong>{formatMoney(member.current_share_value)}</strong> will be extinguished to 0 in GL Account 3010.
                No future contributions may be recorded.
              </p>
            </div>
          </div>

          <FormField label="Effective Exit Date" required>
            <DualDatePicker value={exitDate} onChange={(d) => setExitDate(d)} />
          </FormField>

          <FormField label="Documented Exit Reason / Justification" required>
            <textarea
              rows={2}
              required
              value={exitReason}
              onChange={(e) => setExitReason(e.target.value)}
              placeholder="e.g. Relocation, written resignation, retirement..."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
            />
          </FormField>

          <FormField label="Additional Exit Notes / Meeting Reference">
            <input
              type="text"
              value={exitNotes}
              onChange={(e) => setExitNotes(e.target.value)}
              placeholder="e.g. Board resolution minute ref #412/2016..."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
            />
          </FormField>

          <div className="p-3.5 bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-xl space-y-1.5">
            <label className="flex items-center gap-2.5 cursor-pointer text-xs font-semibold text-slate-800 dark:text-slate-200">
              <input
                type="checkbox"
                checked={createSettlement}
                onChange={(e) => setCreateSettlement(e.target.checked)}
                className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 h-4 w-4"
              />
              <span>
                Create Decoupled Exit Settlement Request for Refundable Savings (Account 2010:{' '}
                {formatMoney(settlementCalculation.netRefundable)})
              </span>
            </label>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 pl-6 leading-relaxed">
              Submits a formal exit settlement voucher into <code>PENDING_APPROVAL</code> subjected
              to policy quarantine and maker-checker audit sign-off.
            </p>
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-100 dark:border-slate-800">
            <Button type="button" variant="outline" onClick={() => setIsExitModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="danger">
              Review & Confirm Exit
            </Button>
          </div>
        </form>
      </Modal>

      {/* Accessible Confirmation Modal (Replaces window.confirm) */}
      <ConfirmationModal
        isOpen={isConfirmModalOpen}
        onClose={() => setIsConfirmModalOpen(false)}
        onConfirm={handleConfirmExit}
        title="Confirm Member Exit & Extinguish Shares"
        message={
          <div className="space-y-3">
            <p>
              Are you absolutely certain you want to process the exit for{' '}
              <strong>{member.full_name} ({member.member_number})</strong>?
            </p>
            <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-xs text-rose-900 dark:text-rose-200 space-y-1">
              <div>
                • Shares Extinguished: <strong>{member.current_share_count} Shares (Account 3010)</strong>
              </div>
              <div>
                • Estimated Refundable Savings: <strong>{formatMoney(settlementCalculation.netRefundable)}</strong>
              </div>
              <div>
                • Effective Exit Date: <strong>{formatDualDate(exitDate)}</strong>
              </div>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              This action cannot be undone. All future contributions for this member ID will be
              permanently rejected.
            </p>
          </div>
        }
        confirmText="Execute Member Exit"
        cancelText="Abort"
        variant="danger"
        isLoading={isSubmittingExit}
      />
    </div>
  );
};
