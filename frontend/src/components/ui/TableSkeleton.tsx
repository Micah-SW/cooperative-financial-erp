import React from 'react';
import { cn } from '../../utils/cn';
import { Skeleton } from './Skeleton';

export interface TableSkeletonProps {
  rows?: number;
  cols?: number;
  showHeader?: boolean;
  className?: string;
}

export const TableSkeleton: React.FC<TableSkeletonProps> = ({
  rows = 5,
  cols = 4,
  showHeader = true,
  className,
}) => {
  // Pre-configured width variations to create a realistic tabular silhouette
  const widthVariations = ['w-3/4', 'w-1/2', 'w-5/6', 'w-2/3', 'w-4/5', 'w-full'];

  return (
    <div
      role="status"
      aria-label="Loading table data"
      className={cn('w-full overflow-hidden', className)}
    >
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          {showHeader && (
            <thead className="bg-slate-50/75 dark:bg-slate-900/50 border-b border-slate-200 dark:border-slate-800">
              <tr>
                {Array.from({ length: cols }).map((_, cIdx) => (
                  <th key={cIdx} className="px-6 py-3.5">
                    <Skeleton className="h-3.5 w-24" />
                  </th>
                ))}
              </tr>
            </thead>
          )}
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {Array.from({ length: rows }).map((_, rIdx) => (
              <tr key={rIdx} className="bg-white dark:bg-slate-900">
                {Array.from({ length: cols }).map((_, cIdx) => {
                  const widthClass = widthVariations[(rIdx + cIdx) % widthVariations.length];
                  return (
                    <td key={cIdx} className="px-6 py-4">
                      <Skeleton className={cn('h-4', widthClass)} />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <span className="sr-only">Loading records...</span>
    </div>
  );
};
