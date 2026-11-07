import React from 'react';
import { FundResponse } from '../../types';
import { formatMoney, parseMoney } from '../../utils/currency';
import { useLanguage } from '../../context/LanguageContext';
import { Badge, Button, Skeleton } from '../ui';
import { ShieldCheck, ArrowRightLeft, PieChart } from 'lucide-react';
import { cn } from '../../utils/cn';

interface FundDistributionChartProps {
  funds: FundResponse[];
  isLoading?: boolean;
  onTransferClick?: () => void;
  canTransfer?: boolean;
  className?: string;
}

const FUND_COLOR_CONFIG: Record<string, { bg: string; text: string; fill: string; barColor: string }> = {
  PROJECT: {
    bg: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800/60',
    text: 'text-emerald-800 dark:text-emerald-200',
    fill: '#15803d',
    barColor: 'bg-emerald-600 dark:bg-emerald-500',
  },
  OPERATING: {
    bg: 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800/60',
    text: 'text-amber-800 dark:text-amber-200',
    fill: '#ca8a04',
    barColor: 'bg-amber-500 dark:bg-amber-400',
  },
  RENTAL: {
    bg: 'bg-sky-50 dark:bg-sky-950/40 border-sky-200 dark:border-sky-800/60',
    text: 'text-sky-800 dark:text-sky-200',
    fill: '#0284c7',
    barColor: 'bg-sky-600 dark:bg-sky-500',
  },
  RESERVE: {
    bg: 'bg-indigo-50 dark:bg-indigo-950/40 border-indigo-200 dark:border-indigo-800/60',
    text: 'text-indigo-800 dark:text-indigo-200',
    fill: '#4f46e5',
    barColor: 'bg-indigo-600 dark:bg-indigo-500',
  },
  RETENTION: {
    bg: 'bg-teal-50 dark:bg-teal-950/40 border-teal-200 dark:border-teal-800/60',
    text: 'text-teal-800 dark:text-teal-200',
    fill: '#0d9488',
    barColor: 'bg-teal-600 dark:bg-teal-500',
  },
};

export const FundDistributionChart: React.FC<FundDistributionChartProps> = ({
  funds,
  isLoading = false,
  onTransferClick,
  canTransfer = false,
  className,
}) => {
  const { language, t } = useLanguage();

  if (isLoading) {
    return (
      <div className={cn('bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle', className)}>
        <div className="flex items-center justify-between mb-4">
          <Skeleton className="h-6 w-56" />
          <Skeleton className="h-8 w-28" />
        </div>
        <Skeleton className="h-4 w-full rounded-full mb-6" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-lg" />
          ))}
        </div>
      </div>
    );
  }

  // Calculate total across all funds
  const totalFundsValue = funds.reduce((acc, f) => acc + parseMoney(f.current_balance), 0);

  return (
    <div
      className={cn(
        'bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle transition-colors',
        className
      )}
    >
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-5">
        <div>
          <div className="flex items-center gap-2">
            <PieChart className="h-5 w-5 text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t('dashboard.fund_distribution', 'Restricted Capital Fund Distribution')}
            </h2>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            {t(
              'dashboard.fund_distribution_desc',
              'Authoritative allocation protected under Cooperative Proclamation 985/2016'
            )}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-right">
            <span className="text-[11px] uppercase tracking-wider font-semibold text-slate-400 dark:text-slate-500 block">
              Total Capital Pool
            </span>
            <span className="text-sm font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
              {formatMoney(totalFundsValue, { locale: language })}
            </span>
          </div>

          {canTransfer && onTransferClick && (
            <Button
              variant="outline"
              size="sm"
              onClick={onTransferClick}
              className="gap-1.5 shrink-0 text-xs"
            >
              <ArrowRightLeft className="h-3.5 w-3.5" aria-hidden="true" />
              {t('dashboard.interfund_transfer', 'Inter-Fund Transfer')}
            </Button>
          )}
        </div>
      </div>

      {/* Segmented Distribution Bar */}
      <div className="mb-6">
        <div
          role="progressbar"
          aria-label="Fund allocation breakdown"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={100}
          className="h-3.5 w-full rounded-full overflow-hidden flex bg-slate-100 dark:bg-slate-800 shadow-inner"
        >
          {funds.map((fund) => {
            const amount = parseMoney(fund.current_balance);
            const pct = totalFundsValue > 0 ? (amount / totalFundsValue) * 100 : 0;
            const style = FUND_COLOR_CONFIG[fund.fund_type] || FUND_COLOR_CONFIG.OPERATING;
            if (pct <= 0) return null;

            return (
              <div
                key={fund.id}
                style={{ width: `${Math.max(pct, 1)}%` }}
                title={`${fund.name}: ${pct.toFixed(1)}% (${formatMoney(amount, { locale: language })})`}
                className={cn(style.barColor, 'h-full transition-all duration-300 relative group cursor-pointer hover:opacity-90')}
              />
            );
          })}
        </div>

        {/* Legend */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 mt-2.5 text-xs text-slate-600 dark:text-slate-400">
          {funds.map((fund) => {
            const amount = parseMoney(fund.current_balance);
            const pct = totalFundsValue > 0 ? (amount / totalFundsValue) * 100 : 0;
            const style = FUND_COLOR_CONFIG[fund.fund_type] || FUND_COLOR_CONFIG.OPERATING;

            return (
              <div key={fund.id} className="flex items-center gap-1.5">
                <span className={cn('h-2.5 w-2.5 rounded-full shrink-0', style.barColor)} aria-hidden="true" />
                <span className="font-medium text-slate-700 dark:text-slate-300 truncate max-w-[140px]">
                  {fund.name}
                </span>
                <span className="text-[11px] text-slate-400 dark:text-slate-500 tnum font-tabular">
                  ({pct.toFixed(1)}%)
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Fund Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {funds.map((fund) => {
          const amount = parseMoney(fund.current_balance);
          const pct = totalFundsValue > 0 ? (amount / totalFundsValue) * 100 : 0;

          return (
            <div
              key={fund.id}
              className={cn(
                'rounded-lg border p-4 transition-all duration-150 hover:shadow-subtle',
                'bg-slate-50/70 dark:bg-slate-800/40 border-slate-200/90 dark:border-slate-800'
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <h3 className="font-semibold text-sm text-slate-900 dark:text-slate-100 truncate" title={fund.name}>
                    {fund.name}
                  </h3>
                  <Badge variant="neutral" className="mt-1 text-[10px] px-1.5 py-0">
                    {fund.fund_type}
                  </Badge>
                </div>
                <div className="p-1 rounded bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800/60 shrink-0">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
                </div>
              </div>

              <div className="mt-3">
                <span className="text-[11px] text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
                  Authoritative Balance
                </span>
                <div className="text-lg font-bold text-slate-900 dark:text-slate-100 font-mono tnum tracking-tight mt-0.5">
                  {formatMoney(fund.current_balance, { locale: language })}
                </div>

                <div className="mt-2 pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                  <span>Share of Pool</span>
                  <span className="font-semibold text-slate-700 dark:text-slate-300 tnum font-tabular">
                    {pct.toFixed(1)}%
                  </span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
