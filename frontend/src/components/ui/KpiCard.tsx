import React from 'react';
import { cn } from '../../utils/cn';
import { LucideIcon, TrendingUp, TrendingDown } from 'lucide-react';
import { Skeleton } from './Skeleton';
import { Badge } from './Badge';

export interface KpiCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: LucideIcon;
  trend?: {
    value: number | string;
    label?: string;
    positive?: boolean;
  };
  badgeText?: string;
  badgeVariant?: 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'primary';
  variant?: 'default' | 'primary' | 'success' | 'warning' | 'accent' | 'elevated' | 'subtle';
  isLoading?: boolean;
  loading?: boolean;
  onClick?: () => void;
  className?: string;
}

export const KpiCard: React.FC<KpiCardProps> = ({
  title,
  value,
  subtitle,
  icon: Icon,
  trend,
  badgeText,
  badgeVariant = 'neutral',
  variant = 'default',
  isLoading: propIsLoading = false,
  loading = false,
  onClick,
  className,
}) => {
  const isLoading = propIsLoading || loading;
  const resolvedVariant: 'default' | 'primary' | 'success' | 'warning' | 'accent' =
    variant === 'elevated' ? 'primary' : variant === 'subtle' ? 'default' : variant;

  const borderVariants = {
    default: 'border-slate-200/90 dark:border-slate-800',
    primary: 'border-emerald-500/30 dark:border-emerald-500/30 bg-emerald-50/20 dark:bg-emerald-950/10',
    success: 'border-emerald-500/40 dark:border-emerald-500/30',
    warning: 'border-amber-500/40 dark:border-amber-500/30',
    accent: 'border-amber-600/40 dark:border-amber-600/30 bg-amber-50/20 dark:bg-amber-950/10',
  };

  const iconVariants = {
    default:
      'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    primary:
      'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800/60',
    success:
      'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800/60',
    warning:
      'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800/60',
    accent:
      'bg-amber-100/70 text-amber-900 border-amber-300 dark:bg-amber-900/40 dark:text-amber-100 dark:border-amber-700',
  };

  return (
    <div
      role="status"
      aria-label={`${title}: ${isLoading ? 'Loading' : value}`}
      onClick={onClick}
      className={cn(
        'relative bg-white dark:bg-slate-900 rounded-xl border p-5 shadow-subtle transition-all duration-150 overflow-hidden',
        borderVariants[resolvedVariant],
        onClick && 'cursor-pointer hover:shadow-elevated hover:border-emerald-500/50',
        className
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1.5 flex-1 min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 truncate">
            {title}
          </p>

          {isLoading ? (
            <div className="py-1">
              <Skeleton className="h-8 w-3/4 mb-1.5" />
              <Skeleton className="h-4 w-1/2" />
            </div>
          ) : (
            <>
              <div className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100 tnum font-tabular truncate">
                {value}
              </div>

              {subtitle && (
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  {subtitle}
                </p>
              )}
            </>
          )}
        </div>

        <div className="flex flex-col items-end gap-2 shrink-0">
          {Icon && (
            <div
              className={cn(
                'p-2.5 rounded-lg border shadow-xs transition-colors',
                iconVariants[resolvedVariant]
              )}
            >
              <Icon className="h-5 w-5" aria-hidden="true" />
            </div>
          )}

          {badgeText && !isLoading && (
            <Badge variant={badgeVariant} className="text-[10px] px-2 py-0">
              {badgeText}
            </Badge>
          )}
        </div>
      </div>

      {trend && !isLoading && (
        <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 flex items-center gap-1.5 text-xs">
          <span
            className={cn(
              'inline-flex items-center gap-0.5 font-semibold',
              trend.positive
                ? 'text-emerald-700 dark:text-emerald-400'
                : 'text-rose-700 dark:text-rose-400'
            )}
          >
            {trend.positive ? (
              <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <TrendingDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{trend.value}</span>
          </span>
          {trend.label && (
            <span className="text-slate-500 dark:text-slate-400 truncate">
              {trend.label}
            </span>
          )}
        </div>
      )}
    </div>
  );
};
