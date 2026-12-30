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
  const Element = onClick ? 'button' : 'div';
  return (
    <Element
      type={onClick ? 'button' : undefined}
      onClick={onClick}
      className={cn('metric', className)}
      data-variant={variant}
      aria-busy={isLoading}
    >
      <span className="flex items-center gap-2 text-sm font-medium">
        {Icon && <Icon aria-hidden size={16} className="shrink-0" />}
        {title}
      </span>
      {isLoading ? (
        <Skeleton className="h-7 w-28 my-2" />
      ) : (
        <>
          <strong>{value}</strong>
          {subtitle && <span className="text-xs">{subtitle}</span>}
          {badgeText && <Badge variant={badgeVariant}>{badgeText}</Badge>}
          {trend && (
            <span className="flex items-center gap-1 text-xs">
              {trend.positive ? <TrendingUp size={14} /> : <TrendingDown size={14} />}
              {trend.value} {trend.label}
            </span>
          )}
        </>
      )}
    </Element>
  );
};
