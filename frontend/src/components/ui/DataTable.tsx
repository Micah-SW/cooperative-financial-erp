import React from 'react';
import { cn } from '../../utils/cn';
import { ChevronLeft, ChevronRight, Search, ChevronUp, ChevronDown, ArrowUpDown } from 'lucide-react';
import { TableSkeleton } from './TableSkeleton';
import { EmptyState } from './EmptyState';

export interface Column<T> {
  key?: string;
  header: React.ReactNode;
  accessor?: keyof T | ((row: T, index: number) => React.ReactNode);
  render?: (row: T, index: number) => React.ReactNode;
  className?: string;
  align?: 'left' | 'center' | 'right';
  sortable?: boolean;
  sortKey?: string;
}

export interface DataTableProps<T> {
  columns: Column<T>[];
  data: T[];
  keyExtractor: (item: T, index: number) => string;
  isLoading?: boolean;
  emptyMessage?: string;
  onRowClick?: (item: T) => void;
  searchQuery?: string;
  onSearchChange?: (query: string) => void;
  searchPlaceholder?: string;
  actions?: React.ReactNode;
  pageSize?: number;
  pagination?: {
    currentPage: number;
    totalPages: number;
    totalItems?: number;
    onPageChange: (page: number) => void;
  };
  sortColumn?: string;
  sortDirection?: 'asc' | 'desc';
  onSort?: (sortKey: string) => void;
  className?: string;
}

export function DataTable<T>({
  columns,
  data,
  keyExtractor,
  isLoading = false,
  emptyMessage,
  onRowClick,
  searchQuery,
  onSearchChange,
  searchPlaceholder = 'Search records...',
  actions,
  pagination,
  sortColumn,
  sortDirection,
  onSort,
  className,
}: DataTableProps<T>) {
  return (
    <div
      className={cn(
        'bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-subtle overflow-hidden transition-colors',
        className
      )}
    >
      {/* Table Toolbar */}
      {(onSearchChange !== undefined || actions) && (
        <div className="p-4 border-b border-slate-100 dark:border-slate-800/80 flex flex-col sm:flex-row items-center justify-between gap-3">
          {onSearchChange !== undefined && (
            <div className="relative w-full sm:w-72">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 dark:text-slate-500" aria-hidden="true" />
              <input
                type="text"
                value={searchQuery || ''}
                onChange={(e) => onSearchChange(e.target.value)}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="w-full pl-9 pr-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus:border-emerald-500"
              />
            </div>
          )}
          {actions && <div className="flex items-center gap-2 w-full sm:w-auto justify-end">{actions}</div>}
        </div>
      )}

      {/* Table Element */}
      <div className="overflow-x-auto">
        {isLoading ? (
          <TableSkeleton cols={columns.length} rows={5} showHeader={true} />
        ) : (
          <table className="w-full text-left text-sm text-slate-600 dark:text-slate-300">
            <thead className="bg-slate-50/80 dark:bg-slate-950/40 border-b border-slate-200 dark:border-slate-800 text-xs uppercase font-semibold text-slate-700 dark:text-slate-300 tracking-wider select-none">
              <tr>
                {columns.map((col, idx) => {
                  const isSorted = col.sortKey && sortColumn === col.sortKey;
                  const canSort = col.sortable && col.sortKey && onSort;

                  return (
                    <th
                      key={idx}
                      scope="col"
                      aria-sort={
                        isSorted
                          ? sortDirection === 'asc'
                            ? 'ascending'
                            : 'descending'
                          : col.sortable
                          ? 'none'
                          : undefined
                      }
                      className={cn(
                        'px-6 py-3.5',
                        col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left',
                        canSort && 'cursor-pointer hover:text-slate-900 dark:hover:text-slate-100 transition-colors',
                        col.className
                      )}
                      tabIndex={canSort ? 0 : undefined}
                      onKeyDown={canSort ? (event) => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          onSort(col.sortKey!);
                        }
                      } : undefined}
                      onClick={canSort ? () => onSort(col.sortKey!) : undefined}
                    >
                      <div
                        className={cn(
                          'inline-flex items-center gap-1.5',
                          col.align === 'right' && 'justify-end w-full'
                        )}
                      >
                        <span>{col.header}</span>
                        {canSort && (
                          <span className="shrink-0 text-slate-400 dark:text-slate-500">
                            {isSorted ? (
                              sortDirection === 'asc' ? (
                                <ChevronUp className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                              ) : (
                                <ChevronDown className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                              )
                            ) : (
                              <ArrowUpDown className="h-3.5 w-3.5 opacity-60" />
                            )}
                          </span>
                        )}
                      </div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {data.length === 0 ? (
                <tr>
                  <td colSpan={columns.length} className="py-8 px-6 text-center">
                    <EmptyState
                      title="No records found"
                      description={emptyMessage}
                      className="border-none bg-transparent p-4 sm:p-6"
                    />
                  </td>
                </tr>
              ) : (
                data.map((item, rowIndex) => (
                  <tr
                    key={keyExtractor(item, rowIndex)}
                    onClick={() => onRowClick?.(item)}
                    tabIndex={onRowClick ? 0 : undefined}
                    role={onRowClick ? 'button' : undefined}
                    onKeyDown={
                      onRowClick
                        ? (e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              onRowClick(item);
                            }
                          }
                        : undefined
                    }
                    className={cn(
                      'transition-colors hover:bg-slate-50/75 dark:hover:bg-slate-800/50',
                      onRowClick && 'cursor-pointer focus:outline-none focus:bg-slate-100/90 dark:focus:bg-slate-800/80 focus:ring-1 focus:ring-inset focus:ring-emerald-500'
                    )}
                  >
                    {columns.map((col, colIndex) => {
                      let content: React.ReactNode = null;
                      if (typeof col.accessor === 'function') {
                        content = col.accessor(item, rowIndex);
                      } else if (col.render) {
                        content = col.render(item, rowIndex);
                      } else if (col.accessor) {
                        content = item[col.accessor] as unknown as React.ReactNode;
                      }

                      return (
                        <td
                          key={colIndex}
                          className={cn(
                            'px-6 py-4 whitespace-nowrap text-slate-800 dark:text-slate-200',
                            col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left',
                            col.className
                          )}
                        >
                          {content}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        )}
      </div>

      {/* Pagination Footer */}
      {pagination && pagination.totalPages > 1 && (
        <div className="px-6 py-3 border-t border-slate-100 dark:border-slate-800/80 bg-slate-50/50 dark:bg-slate-950/30 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <div>
            Page <span className="font-semibold text-slate-700 dark:text-slate-200">{pagination.currentPage}</span> of{' '}
            <span className="font-semibold text-slate-700 dark:text-slate-200">{pagination.totalPages}</span>
            {pagination.totalItems !== undefined && (
              <span className="ml-2 text-slate-500 dark:text-slate-400">({pagination.totalItems} total)</span>
            )}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => pagination.onPageChange(pagination.currentPage - 1)}
              disabled={pagination.currentPage <= 1 || isLoading}
              aria-label="Previous page"
              className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              onClick={() => pagination.onPageChange(pagination.currentPage + 1)}
              disabled={pagination.currentPage >= pagination.totalPages || isLoading}
              aria-label="Next page"
              className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
