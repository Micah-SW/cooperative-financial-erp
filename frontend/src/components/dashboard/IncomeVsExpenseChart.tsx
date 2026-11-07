import React from 'react';
import { IncomeStatementReport } from '../../types';
import { formatMoney, parseMoney } from '../../utils/currency';
import { useLanguage } from '../../context/LanguageContext';
import { Skeleton, Badge } from '../ui';
import { TrendingUp, TrendingDown, BarChart3, Scale } from 'lucide-react';
import { cn } from '../../utils/cn';

interface IncomeVsExpenseChartProps {
  incomeStatement: IncomeStatementReport | null;
  isLoading?: boolean;
  className?: string;
}

export const IncomeVsExpenseChart: React.FC<IncomeVsExpenseChartProps> = ({
  incomeStatement,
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
        <Skeleton className="h-44 w-full rounded-lg mb-4" />
        <div className="grid grid-cols-2 gap-4">
          <Skeleton className="h-16 rounded-lg" />
          <Skeleton className="h-16 rounded-lg" />
        </div>
      </div>
    );
  }

  const totalRevenue = parseMoney(incomeStatement?.total_revenue || '0');
  const totalExpense = parseMoney(
    incomeStatement?.total_expenses || incomeStatement?.total_expense || '0'
  );
  const netSurplus =
    incomeStatement?.net_surplus !== undefined
      ? parseMoney(incomeStatement.net_surplus)
      : totalRevenue - totalExpense;
  const isSurplus = netSurplus >= 0;

  // Compute maximum scale for SVG bars
  const maxVal = Math.max(totalRevenue, totalExpense, 1);
  const revPct = Math.min(100, Math.round((totalRevenue / maxVal) * 100));
  const expPct = Math.min(100, Math.round((totalExpense / maxVal) * 100));

  // Revenue accounts list
  const revenues = incomeStatement?.revenues || [];
  const expenses = incomeStatement?.expenses || [];

  return (
    <div
      className={cn(
        'bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 shadow-subtle transition-colors flex flex-col justify-between',
        className
      )}
    >
      {/* Header */}
      <div>
        <div className="flex items-center justify-between gap-3 mb-1">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t('dashboard.income_vs_expense', 'Monthly Revenue vs. Expense Analysis')}
            </h2>
          </div>
          <Badge variant={isSurplus ? 'success' : 'danger'} dot className="text-xs">
            {isSurplus ? 'Net Operating Surplus' : 'Operating Deficit'}
          </Badge>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400 mb-5">
          {t(
            'dashboard.income_vs_expense_desc',
            'Operating fees & rental income vs. construction & administrative expenditures'
          )}
        </p>

        {/* Visual SVG Comparison Chart */}
        <div className="bg-slate-50/70 dark:bg-slate-950/40 rounded-xl border border-slate-200/80 dark:border-slate-800/80 p-5 mb-5">
          <div className="space-y-4">
            {/* Revenue Row */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="font-semibold text-emerald-800 dark:text-emerald-300 flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-emerald-600 dark:bg-emerald-500" />
                  Total Operating Revenues (GL 4000)
                </span>
                <span className="font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
                  {formatMoney(totalRevenue, { locale: language })}
                </span>
              </div>
              <div className="h-4 w-full bg-slate-200/70 dark:bg-slate-800 rounded-md overflow-hidden p-0.5">
                <div
                  style={{ width: `${Math.max(revPct, 4)}%` }}
                  className="h-full bg-gradient-to-r from-emerald-600 to-emerald-500 rounded-sm transition-all duration-500"
                />
              </div>
            </div>

            {/* Expense Row */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="font-semibold text-rose-800 dark:text-rose-300 flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-rose-600 dark:bg-rose-500" />
                  Total Operating Expenditures (GL 5000)
                </span>
                <span className="font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
                  {formatMoney(totalExpense, { locale: language })}
                </span>
              </div>
              <div className="h-4 w-full bg-slate-200/70 dark:bg-slate-800 rounded-md overflow-hidden p-0.5">
                <div
                  style={{ width: `${Math.max(expPct, 4)}%` }}
                  className="h-full bg-gradient-to-r from-rose-600 to-rose-500 rounded-sm transition-all duration-500"
                />
              </div>
            </div>
          </div>

          {/* Net Surplus Banner */}
          <div className="mt-4 pt-3.5 border-t border-slate-200/90 dark:border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div
                className={cn(
                  'p-1.5 rounded-md border text-xs font-semibold flex items-center gap-1',
                  isSurplus
                    ? 'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800'
                    : 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800'
                )}
              >
                {isSurplus ? (
                  <TrendingUp className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <TrendingDown className="h-4 w-4" aria-hidden="true" />
                )}
                <span>Net Surplus / Deficit</span>
              </div>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                GL 4000 - GL 5000
              </span>
            </div>
            <div
              className={cn(
                'text-lg font-bold tnum font-tabular tracking-tight',
                isSurplus
                  ? 'text-emerald-700 dark:text-emerald-400'
                  : 'text-rose-700 dark:text-rose-400'
              )}
            >
              {formatMoney(netSurplus, { locale: language })}
            </div>
          </div>
        </div>
      </div>

      {/* Account Line Item Breakdown */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
        {/* Top Revenues */}
        <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 p-3 bg-white dark:bg-slate-900/60">
          <div className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 dark:text-slate-400 mb-2 flex items-center gap-1.5">
            <Scale className="h-3.5 w-3.5 text-emerald-600" />
            Revenue Inflows (GL 4000)
          </div>
          <div className="space-y-1.5 text-xs">
            {revenues.length === 0 ? (
              <p className="text-slate-400 text-xs italic">No revenue items recorded</p>
            ) : (
              revenues.slice(0, 3).map((item) => (
                <div key={item.account_code} className="flex items-center justify-between">
                  <span className="text-slate-600 dark:text-slate-300 truncate max-w-[150px]">
                    {item.account_code} - {item.account_name}
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100 tnum font-tabular">
                    {formatMoney(item.amount, { locale: language })}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Top Expenses */}
        <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 p-3 bg-white dark:bg-slate-900/60">
          <div className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 dark:text-slate-400 mb-2 flex items-center gap-1.5">
            <Scale className="h-3.5 w-3.5 text-rose-600" />
            Expenditures (GL 5000)
          </div>
          <div className="space-y-1.5 text-xs">
            {expenses.length === 0 ? (
              <p className="text-slate-400 text-xs italic">No expense items recorded</p>
            ) : (
              expenses.slice(0, 3).map((item) => (
                <div key={item.account_code} className="flex items-center justify-between">
                  <span className="text-slate-600 dark:text-slate-300 truncate max-w-[150px]">
                    {item.account_code} - {item.account_name}
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100 tnum font-tabular">
                    {formatMoney(item.amount, { locale: language })}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
