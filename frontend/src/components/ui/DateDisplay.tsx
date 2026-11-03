import React from 'react';
import { formatDualDate, toEthiopianDate, toGeezNumeral } from '../../utils/ethiopianDate';
import { cn } from '../../utils/cn';

export interface DateDisplayProps {
  date: string | Date | null | undefined;
  className?: string;
  showGeez?: boolean;
}

export const DateDisplay: React.FC<DateDisplayProps> = ({
  date,
  className,
  showGeez = false,
}) => {
  if (!date) return <span className="text-gray-400">—</span>;

  const dual = formatDualDate(date);
  const eth = toEthiopianDate(date);
  const geezYear = toGeezNumeral(eth.year);
  const geezDay = toGeezNumeral(eth.day);

  return (
    <span
      className={cn('inline-flex items-center text-sm text-gray-700', className)}
      title={showGeez ? `ግዕዝ: ${geezDay}/${toGeezNumeral(eth.month)}/${geezYear}` : undefined}
    >
      {dual}
    </span>
  );
};
