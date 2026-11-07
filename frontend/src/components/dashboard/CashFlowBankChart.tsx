import React from 'react';
import { TrialBalanceResponse, SuspenseDepositResponse, BankAccountResponse } from '../../types';
import { formatMoney, parseMoney } from '../../utils/currency';
import { useLanguage } from '../../context/LanguageContext';
import { Skeleton, Badge, Button } from '../ui';
import { Building2, ArrowRightLeft, ShieldCheck, AlertCircle, ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { cn } from '../../utils/cn';

interface CashFlowBankChartProps {
  trialBalance: TrialBalanceResponse | null;
  suspenseDeposits: SuspenseDepositResponse[];
  bankAccounts?: BankAccountResponse[];
  isLoading?: boolean;
  className?: string;
}

export const CashFlowBankChart: React.FC<CashFlowBankChartProps> = ({
  trialBalance,
  suspenseDeposits,
  bankAccounts = [],
  isLoading = false,
  className,
}) => {
  const { language, t } = useLanguage();

  if (isLoading) {
    return (
      <div className={cn('bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle', className)}>
        <div className="flex items-center justify-between mb-4">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-6 w-24" />
        </div>
        <Skeleton className="h-28 w-full rounded-lg mb-4" />
        <Skeleton className="h-20 w-full rounded-lg" />
      </div>
    );
  }

  // Account 1010 CBE Operational Control
  const bankControlAccount = trialBalance?.accounts.find((a) => a.account_code === '1010');
  const bank1010Amount = parseMoney(bankControlAccount?.net_balance || '0');

  // Account 1020 Suspense
  const suspenseAccount = trialBalance?.accounts.find((a) => a.account_code === '1020');
  const suspenseLedgerAmount = parseMoney(suspenseAccount?.net_balance || '0');

  // Unreconciled suspense items
  const unreconciledItems = suspenseDeposits.filter(
    (s) => s.status === 'UNRECONCILED' || !s.reconciled_journal_entry_id
  );
  const unreconciledSum = unreconciledItems.reduce((acc, s) => acc + parseMoney(s.amount), 0);
  const unreconciledCount = unreconciledItems.length;

  // Reconciled ratio
  const totalBankFund = bank1010Amount + unreconciledSum;
  const reconciledRatio =
    totalBankFund > 0 ? Math.min(100, Math.round((bank1010Amount / totalBankFund) * 100)) : 100;

  return (
    <div
      className={cn(
        'bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle transition-colors flex flex-col justify-between',
        className
      )}
    >
      <div>
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-1">
          <div className="flex items-center gap-2">
            <Building2 className="h-5 w-5 text-sky-700 dark:text-sky-400" aria-hidden="true" />
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t('dashboard.cash_flow_bank', 'Cash Flow & Bank Control (GL 1010 / 1020)')}
            </h2>
          </div>
          <Link to="/bank-reconciliation">
            <Button variant="ghost" size="sm" className="gap-1 text-xs text-sky-700 dark:text-sky-300">
              <span>{t('nav.bank', 'Bank Reconciliation Desk')}</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400 mb-5">
          {t(
            'dashboard.cash_flow_bank_desc',
            'Commercial Bank of Ethiopia operational accounts vs. suspense deposits'
          )}
        </p>

        {/* Bank & Suspense Balances Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-5">
          {/* Account 1010: CBE Operational */}
          <div className="rounded-xl border border-sky-200 dark:border-sky-800/80 bg-sky-50/40 dark:bg-sky-950/20 p-4">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[11px] uppercase tracking-wider font-semibold text-sky-800 dark:text-sky-300">
                CBE Operational Control (1010)
              </span>
              <div className="p-1 rounded bg-sky-100 dark:bg-sky-900/60 text-sky-700 dark:text-sky-300">
                <ShieldCheck className="h-3.5 w-3.5" />
              </div>
            </div>
            <div className="text-xl font-bold font-mono text-slate-900 dark:text-slate-100 tnum tracking-tight">
              {formatMoney(bank1010Amount, { locale: language })}
            </div>
            <p className="text-[11px] text-sky-700 dark:text-sky-300/80 mt-1.5 flex items-center gap-1">
              <span>CBE Verified & Reconciled Cash</span>
            </p>
          </div>

          {/* Account 1020: Bank Suspense */}
          <div
            className={cn(
              'rounded-xl border p-4',
              unreconciledCount > 0
                ? 'border-amber-300 dark:border-amber-800/80 bg-amber-50/40 dark:bg-amber-950/20'
                : 'border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/40'
            )}
          >
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[11px] uppercase tracking-wider font-semibold text-amber-900 dark:text-amber-300">
                Bank Suspense Control (1020)
              </span>
              <div
                className={cn(
                  'p-1 rounded text-xs',
                  unreconciledCount > 0
                    ? 'bg-amber-100 dark:bg-amber-900/60 text-amber-800 dark:text-amber-200'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-500'
                )}
              >
                <AlertCircle className="h-3.5 w-3.5" />
              </div>
            </div>
            <div className="text-xl font-bold font-mono text-slate-900 dark:text-slate-100 tnum tracking-tight">
              {formatMoney(suspenseLedgerAmount || unreconciledSum, { locale: language })}
            </div>
            <div className="mt-1.5 flex items-center justify-between text-[11px]">
              <span className="text-slate-500 dark:text-slate-400">
                {unreconciledCount} pending inflow{unreconciledCount !== 1 ? 's' : ''}
              </span>
              {unreconciledCount > 0 && (
                <Badge variant="warning" className="text-[10px] px-1.5 py-0">
                  Matching Required
                </Badge>
              )}
            </div>
          </div>
        </div>

        {/* Reconciliation Ratio Progress Bar */}
        <div className="bg-slate-50/80 dark:bg-slate-950/40 rounded-xl border border-slate-200/80 dark:border-slate-800/80 p-4 mb-4">
          <div className="flex items-center justify-between text-xs mb-2">
            <span className="font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
              <ArrowRightLeft className="h-3.5 w-3.5 text-sky-600" />
              CBE Bank Reconciliation Equilibrium
            </span>
            <span className="font-bold text-sky-700 dark:text-sky-300 tnum font-tabular">
              {reconciledRatio}% Verified
            </span>
          </div>
          <div className="h-2.5 w-full bg-slate-200 dark:bg-slate-800 rounded-full overflow-hidden">
            <div
              style={{ width: `${reconciledRatio}%` }}
              className="h-full bg-sky-600 dark:bg-sky-500 rounded-full transition-all duration-300"
            />
          </div>
          <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 mt-2">
            <span>Verified GL 1010: {formatMoney(bank1010Amount, { locale: language })}</span>
            <span>Unmatched: {formatMoney(unreconciledSum, { locale: language })}</span>
          </div>
        </div>
      </div>

      {/* Active Accounts Footer */}
      <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
        <div className="flex items-center gap-2 truncate">
          <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" />
          <span className="truncate">
            {bankAccounts.length > 0
              ? `${bankAccounts[0].bank_name} - ${bankAccounts[0].branch} Branch (${bankAccounts[0].account_number})`
              : 'Commercial Bank of Ethiopia (CBE) - Primary Operating Account'}
          </span>
        </div>
        <span className="shrink-0 font-medium text-emerald-700 dark:text-emerald-400">
          Connected & Audited
        </span>
      </div>
    </div>
  );
};
