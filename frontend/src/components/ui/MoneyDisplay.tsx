import React from 'react';
import { formatMoney } from '../../utils/currency';
import { cn } from '../../utils/cn';

export interface MoneyDisplayProps {
  amount: string | number | null | undefined;
  className?: string;
  colored?: boolean;
}

export const MoneyDisplay: React.FC<MoneyDisplayProps> = ({
  amount,
  className,
  colored = false,
}) => {
  const formatted = formatMoney(amount);
  const num = typeof amount === 'string' ? parseFloat(amount) : Number(amount || 0);

  let colorClass = 'text-gray-900';
  if (colored) {
    if (num > 0) colorClass = 'text-emerald-600';
    else if (num < 0) colorClass = 'text-rose-600';
    else colorClass = 'text-gray-500';
  }

  return (
    <span className={cn('font-mono font-medium', colorClass, className)}>
      {formatted}
    </span>
  );
};
