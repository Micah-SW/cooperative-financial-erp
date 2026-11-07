import React, { useState } from 'react';
import { ExpenseResponse, SuspenseDepositResponse, MemberComplianceItem } from '../../types';
import { formatMoney } from '../../utils/currency';
import { formatDualDate } from '../../utils/ethiopianDate';
import { useLanguage } from '../../context/LanguageContext';
import { Badge, Button, Skeleton } from '../ui';
import {
  AlertTriangle,
  FileCheck2,
  Building2,
  Users2,
  CheckCircle2,
  ArrowRight,
  ShieldAlert,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { cn } from '../../utils/cn';

interface OperationalAlertCenterProps {
  pendingExpenses: ExpenseResponse[];
  unreconciledSuspense: SuspenseDepositResponse[];
  arrearsMembers: MemberComplianceItem[];
  currentUsername?: string;
  isLoading?: boolean;
  className?: string;
}

type AlertTab = 'expenses' | 'suspense' | 'arrears';

export const OperationalAlertCenter: React.FC<OperationalAlertCenterProps> = ({
  pendingExpenses,
  unreconciledSuspense,
  arrearsMembers,
  currentUsername,
  isLoading = false,
  className,
}) => {
  const { language, t } = useLanguage();
  const [activeTab, setActiveTab] = useState<AlertTab>('expenses');

  if (isLoading) {
    return (
      <div className={cn('bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle', className)}>
        <div className="flex items-center justify-between mb-4">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-8 w-40" />
        </div>
        <div className="space-y-3">
          {[...Array(3)].map((_, i) => (
            <Skeleton key={i} className="h-16 rounded-lg" />
          ))}
        </div>
      </div>
    );
  }

  const totalAlertsCount =
    pendingExpenses.length + unreconciledSuspense.length + arrearsMembers.length;

  return (
    <div
      className={cn(
        'bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle transition-colors',
        className
      )}
    >
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-600 dark:text-amber-500" aria-hidden="true" />
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t('dashboard.alerts_center', 'Operational Action Center')}
            </h2>
            {totalAlertsCount > 0 ? (
              <Badge variant="warning" className="text-xs px-2 py-0.5">
                {totalAlertsCount} {t('dashboard.action_required', 'Action Required')}
              </Badge>
            ) : (
              <Badge variant="success" className="text-xs px-2 py-0.5">
                {t('dashboard.all_clear', 'All Clear')}
              </Badge>
            )}
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            {t(
              'dashboard.alerts_center_desc',
              'Maker-checker vouchers, unreconciled deposits, and dues arrears requiring action'
            )}
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="inline-flex rounded-lg p-1 bg-slate-100 dark:bg-slate-800 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab('expenses')}
            className={cn(
              'px-3 py-1.5 rounded-md font-medium transition-all flex items-center gap-1.5',
              activeTab === 'expenses'
                ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            )}
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            <span>Vouchers</span>
            <span
              className={cn(
                'px-1.5 py-0.2 rounded-full text-[10px]',
                pendingExpenses.length > 0
                  ? 'bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-300 font-bold'
                  : 'bg-slate-200 dark:bg-slate-700 text-slate-600'
              )}
            >
              {pendingExpenses.length}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('suspense')}
            className={cn(
              'px-3 py-1.5 rounded-md font-medium transition-all flex items-center gap-1.5',
              activeTab === 'suspense'
                ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            )}
          >
            <Building2 className="h-3.5 w-3.5" />
            <span>Bank Suspense</span>
            <span
              className={cn(
                'px-1.5 py-0.2 rounded-full text-[10px]',
                unreconciledSuspense.length > 0
                  ? 'bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-300 font-bold'
                  : 'bg-slate-200 dark:bg-slate-700 text-slate-600'
              )}
            >
              {unreconciledSuspense.length}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('arrears')}
            className={cn(
              'px-3 py-1.5 rounded-md font-medium transition-all flex items-center gap-1.5',
              activeTab === 'arrears'
                ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            )}
          >
            <Users2 className="h-3.5 w-3.5" />
            <span>Arrears</span>
            <span
              className={cn(
                'px-1.5 py-0.2 rounded-full text-[10px]',
                arrearsMembers.length > 0
                  ? 'bg-rose-100 dark:bg-rose-950 text-rose-800 dark:text-rose-300 font-bold'
                  : 'bg-slate-200 dark:bg-slate-700 text-slate-600'
              )}
            >
              {arrearsMembers.length}
            </span>
          </button>
        </div>
      </div>

      {/* Tab 1: Pending Maker-Checker Expense Vouchers */}
      {activeTab === 'expenses' && (
        <div className="space-y-3">
          {pendingExpenses.length === 0 ? (
            <div className="p-6 text-center rounded-xl bg-slate-50/60 dark:bg-slate-950/30 border border-dashed border-slate-200 dark:border-slate-800">
              <CheckCircle2 className="h-8 w-8 text-emerald-600 dark:text-emerald-400 mx-auto mb-2" />
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                All Expense Vouchers Approved
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                No submitted expense vouchers currently awaiting Maker-Checker verification.
              </p>
            </div>
          ) : (
            pendingExpenses.slice(0, 5).map((exp) => {
              const isCreator =
                Boolean(currentUsername) &&
                (exp.created_by === currentUsername || exp.submitted_by === currentUsername);

              return (
                <div
                  key={exp.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800/90 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50/75 dark:hover:bg-slate-800/40 transition-colors"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-xs text-slate-900 dark:text-slate-100">
                        {exp.voucher_number || 'VOUCHER-DRAFT'}
                      </span>
                      <Badge variant="warning" className="text-[10px] px-1.5 py-0">
                        {exp.category}
                      </Badge>
                      {isCreator && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 px-1.5 py-0.2 rounded">
                          <ShieldAlert className="h-3 w-3" />
                          Maker (Self-Approval Guard)
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-300 truncate mt-1">
                      {exp.vendor} • {exp.description}
                    </p>
                    <span className="text-[11px] text-slate-400 dark:text-slate-500 block mt-0.5">
                      Submitted: {formatDualDate(exp.expense_date, language)}
                    </span>
                  </div>

                  <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                    <div className="text-right">
                      <span className="text-[11px] text-slate-400 uppercase tracking-wider block">
                        Amount
                      </span>
                      <span className="text-sm font-bold text-slate-900 dark:text-slate-100 font-mono tnum">
                        {formatMoney(exp.amount, { locale: language })}
                      </span>
                    </div>

                    <Link to="/expenses">
                      <Button variant={isCreator ? 'outline' : 'primary'} size="sm" className="text-xs gap-1">
                        <span>Review</span>
                        <ArrowRight className="h-3 w-3" />
                      </Button>
                    </Link>
                  </div>
                </div>
              );
            })
          )}

          {pendingExpenses.length > 5 && (
            <div className="pt-2 text-center">
              <Link to="/expenses" className="text-xs font-semibold text-emerald-700 dark:text-emerald-400 hover:underline">
                View all {pendingExpenses.length} pending vouchers in Expense Desk →
              </Link>
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Unreconciled Bank Suspense Inflows */}
      {activeTab === 'suspense' && (
        <div className="space-y-3">
          {unreconciledSuspense.length === 0 ? (
            <div className="p-6 text-center rounded-xl bg-slate-50/60 dark:bg-slate-950/30 border border-dashed border-slate-200 dark:border-slate-800">
              <CheckCircle2 className="h-8 w-8 text-sky-600 dark:text-sky-400 mx-auto mb-2" />
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                All Bank Deposits Reconciled
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Zero unmatched CBE bank deposits in suspense ledger (GL 1020).
              </p>
            </div>
          ) : (
            unreconciledSuspense.slice(0, 5).map((suspense) => (
              <div
                key={suspense.id}
                className="rounded-lg border border-slate-200 dark:border-slate-800/90 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50/75 dark:hover:bg-slate-800/40 transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-xs text-slate-900 dark:text-slate-100">
                      Ref: {suspense.bank_reference}
                    </span>
                    <Badge variant="warning" className="text-[10px] px-1.5 py-0">
                      Unreconciled Inflow
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300 truncate mt-1">
                    {suspense.narrative || 'Direct CBE bank deposit awaiting member or rental split'}
                  </p>
                  <span className="text-[11px] text-slate-400 dark:text-slate-500 block mt-0.5">
                    Statement Date: {formatDualDate(suspense.statement_date, language)}
                  </span>
                </div>

                <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                  <div className="text-right">
                    <span className="text-[11px] text-slate-400 uppercase tracking-wider block">
                      Inflow
                    </span>
                    <span className="text-sm font-bold text-slate-900 dark:text-slate-100 font-mono tnum">
                      {formatMoney(suspense.amount, { locale: language })}
                    </span>
                  </div>

                  <Link to="/bank-reconciliation">
                    <Button variant="secondary" size="sm" className="text-xs gap-1">
                      <span>Match Deposit</span>
                      <ArrowRight className="h-3 w-3" />
                    </Button>
                  </Link>
                </div>
              </div>
            ))
          )}

          {unreconciledSuspense.length > 5 && (
            <div className="pt-2 text-center">
              <Link to="/bank-reconciliation" className="text-xs font-semibold text-sky-700 dark:text-sky-400 hover:underline">
                View all {unreconciledSuspense.length} suspense records in Bank Desk →
              </Link>
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Overdue Member Contribution Arrears */}
      {activeTab === 'arrears' && (
        <div className="space-y-3">
          {arrearsMembers.length === 0 ? (
            <div className="p-6 text-center rounded-xl bg-slate-50/60 dark:bg-slate-950/30 border border-dashed border-slate-200 dark:border-slate-800">
              <CheckCircle2 className="h-8 w-8 text-emerald-600 dark:text-emerald-400 mx-auto mb-2" />
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                100% Member Contribution Compliance
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                All active cooperative shareholders are current with monthly dues and savings.
              </p>
            </div>
          ) : (
            arrearsMembers.slice(0, 5).map((m) => (
              <div
                key={m.member_id}
                className="rounded-lg border border-slate-200 dark:border-slate-800/90 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50/75 dark:hover:bg-slate-800/40 transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-xs text-slate-900 dark:text-slate-100">
                      {m.full_name}
                    </span>
                    <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                      ({m.member_number})
                    </span>
                    <Badge variant="danger" className="text-[10px] px-1.5 py-0">
                      {m.arrears_count} cycle{m.arrears_count !== 1 ? 's' : ''} overdue
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Cycles paid: {m.cycles_paid} • Total historically paid: {formatMoney(m.total_paid, { locale: language })}
                  </p>
                </div>

                <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                  <div className="text-right">
                    <span className="text-[11px] text-slate-400 uppercase tracking-wider block">
                      Overdue Dues
                    </span>
                    <span className="text-sm font-bold text-rose-700 dark:text-rose-400 font-mono tnum">
                      {formatMoney(m.total_arrears || (m.arrears_count * 350), { locale: language })}
                    </span>
                  </div>

                  <Link to={`/members/${m.member_id}`}>
                    <Button variant="outline" size="sm" className="text-xs gap-1">
                      <span>View Profile</span>
                      <ArrowRight className="h-3 w-3" />
                    </Button>
                  </Link>
                </div>
              </div>
            ))
          )}

          {arrearsMembers.length > 5 && (
            <div className="pt-2 text-center">
              <Link to="/reports" className="text-xs font-semibold text-rose-700 dark:text-rose-400 hover:underline">
                View full compliance report for all {arrearsMembers.length} members →
              </Link>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
