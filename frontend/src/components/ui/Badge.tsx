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
}

export const Badge: React.FC<BadgeProps> = ({
  className,
  variant,
  status,
  children,
  ...props
}) => {
  // If status is supplied, map status to semantic variant
  let resolvedVariant = variant || 'default';
  if (status) {
    const s = status.toUpperCase();
    if (['ACTIVE', 'VERIFIED', 'APPROVED', 'DISBURSED', 'RECONCILED', 'PAID', 'COMPLETED', 'OPERATIONAL'].includes(s)) {
      resolvedVariant = 'success';
    } else if (['RECORDED', 'SUBMITTED', 'PENDING', 'PENDING_APPROVAL', 'PLANNING', 'SUSPENSE'].includes(s)) {
      resolvedVariant = 'warning';
    } else if (['EXITED', 'REJECTED', 'REVERSED', 'SUSPENDED', 'CANCELLED', 'DISPUTED'].includes(s)) {
      resolvedVariant = 'danger';
    } else if (['UNDER_CONSTRUCTION', 'ADMINISTRATIVE', 'MAINTENANCE'].includes(s)) {
      resolvedVariant = 'info';
    }
  }

  const variantStyles = {
    default: 'bg-gray-100 text-gray-800 border-gray-200',
    success: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    warning: 'bg-amber-50 text-amber-700 border-amber-200',
    danger: 'bg-rose-50 text-rose-700 border-rose-200',
    info: 'bg-sky-50 text-sky-700 border-sky-200',
    neutral: 'bg-slate-100 text-slate-700 border-slate-200',
    primary: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  };

  return (
    <span
      className={cn(
        'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border tracking-wide uppercase',
        variantStyles[resolvedVariant],
        className
      )}
      {...props}
    >
      {children || status}
    </span>
  );
};
