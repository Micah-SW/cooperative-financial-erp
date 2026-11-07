import React from 'react';
import { cn } from '../../utils/cn';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?:
    | 'default'
    | 'success'
    | 'warning'
    | 'danger'
    | 'info'
    | 'neutral'
    | 'primary';
  status?: string;
  dot?: boolean;
  size?: 'sm' | 'md' | 'lg' | string;
}

export const Badge: React.FC<BadgeProps> = ({
  className,
  variant,
  status,
  dot = false,
  size,
  children,
  ...props
}) => {
  // If status is supplied, map status to semantic variant
  let resolvedVariant = variant || 'default';
  if (status) {
    const s = status.toUpperCase();
    if (
      [
        'ACTIVE',
        'VERIFIED',
        'APPROVED',
        'DISBURSED',
        'RECONCILED',
        'PAID',
        'COMPLETED',
        'OPERATIONAL',
      ].includes(s)
    ) {
      resolvedVariant = 'success';
    } else if (
      [
        'RECORDED',
        'SUBMITTED',
        'PENDING',
        'PENDING_APPROVAL',
        'PLANNING',
        'SUSPENSE',
        'DRAFT',
      ].includes(s)
    ) {
      resolvedVariant = 'warning';
    } else if (
      [
        'EXITED',
        'REJECTED',
        'REVERSED',
        'SUSPENDED',
        'CANCELLED',
        'DISPUTED',
        'FAILED',
      ].includes(s)
    ) {
      resolvedVariant = 'danger';
    } else if (
      ['UNDER_CONSTRUCTION', 'ADMINISTRATIVE', 'MAINTENANCE', 'INFO'].includes(s)
    ) {
      resolvedVariant = 'info';
    }
  }

  // All colors strictly meet WCAG 2.2 AA (>= 4.5:1 contrast)
  const variantStyles = {
    default:
      'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800/70 dark:text-slate-200 dark:border-slate-700',
    success:
      'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-200 dark:border-emerald-800/60',
    warning:
      'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/50 dark:text-amber-200 dark:border-amber-800/60',
    danger:
      'bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/50 dark:text-rose-200 dark:border-rose-800/60',
    info:
      'bg-sky-50 text-sky-800 border-sky-200 dark:bg-sky-950/50 dark:text-sky-200 dark:border-sky-800/60',
    neutral:
      'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800/70 dark:text-slate-300 dark:border-slate-700',
    primary:
      'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-900/50 dark:text-emerald-100 dark:border-emerald-700',
  };

  const dotStyles = {
    default: 'bg-slate-500',
    success: 'bg-emerald-600 dark:bg-emerald-400',
    warning: 'bg-amber-600 dark:bg-amber-400',
    danger: 'bg-rose-600 dark:bg-rose-400',
    info: 'bg-sky-600 dark:bg-sky-400',
    neutral: 'bg-slate-500 dark:bg-slate-400',
    primary: 'bg-emerald-600 dark:bg-emerald-400',
  };

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full font-semibold border tracking-wide uppercase select-none transition-colors',
        size === 'sm' ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-xs',
        variantStyles[resolvedVariant],
        className
      )}
      {...props}
    >
      {dot && (
        <span
          className={cn('h-1.5 w-1.5 rounded-full shrink-0', dotStyles[resolvedVariant])}
          aria-hidden="true"
        />
      )}
      {children || status}
    </span>
  );
};
