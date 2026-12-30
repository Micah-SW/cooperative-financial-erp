import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck, Receipt, Landmark, AlertTriangle, ArrowRight, X } from 'lucide-react';
import { expensesApi } from '../../api/expenses';
import { bankApi } from '../../api/bank';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';

export interface NotificationItem {
  id: string;
  type: 'approval' | 'suspense' | 'arrears' | 'system';
  title: string;
  description: string;
  count?: number;
  route: string;
  read: boolean;
  timestamp: string;
}

export const NotificationBell: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const drawerRef = useRef<HTMLDivElement>(null);

  // Fetch real actionable notifications from endpoints
  useEffect(() => {
    if (!user || user.role === 'MEMBER' || user.role === 'VIEWER') {
      return;
    }

    let isMounted = true;
    const fetchNotifications = async () => {
      try {
        setLoading(true);
        const alerts: NotificationItem[] = [];

        // Check for submitted/pending expenses
        try {
          const expRes = await expensesApi.listExpenses({ per_page: 20 });
          const pendingExpenses = expRes.items.filter(
            (e) => e.status === 'SUBMITTED'
          );
          if (pendingExpenses.length > 0) {
            alerts.push({
              id: 'pending-expenses',
              type: 'approval',
              title: t('notifications.pending_approvals', 'Pending Maker-Checker Approvals'),
              description: `${pendingExpenses.length} expense voucher(s) awaiting approval or disbursement.`,
              count: pendingExpenses.length,
              route: '/expenses',
              read: false,
              timestamp: 'Action required',
            });
          }
        } catch {
          // Silent fallback if API returns error
        }

        // Check for unreconciled suspense deposits
        try {
          const suspense = await bankApi.listSuspense({ status_filter: 'SUSPENSE' });
          if (suspense && suspense.length > 0) {
            alerts.push({
              id: 'unreconciled-suspense',
              type: 'suspense',
              title: t('notifications.unreconciled_deposits', 'Unreconciled Bank Suspense Inflows'),
              description: `${suspense.length} unreferenced bank deposit(s) parked in suspense account.`,
              count: suspense.length,
              route: '/bank-reconciliation',
              read: false,
              timestamp: 'Action required',
            });
          }
        } catch {
          // Silent fallback
        }

        if (isMounted) {
          setNotifications(alerts);
        }
      } catch {
        // Fallback
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    fetchNotifications();
    const interval = setInterval(fetchNotifications, 60000); // Polling every minute
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [user, t]);

  // Close on outside click
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (drawerRef.current && !drawerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    if (isOpen) {
      document.addEventListener('mousedown', handleOutsideClick);
    }
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [isOpen]);

  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen]);

  const unreadCount = notifications.filter((n) => !n.read).length;

  const handleMarkAllRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  };

  const handleItemClick = (item: NotificationItem) => {
    setNotifications((prev) =>
      prev.map((n) => (n.id === item.id ? { ...n, read: true } : n))
    );
    setIsOpen(false);
    navigate(item.route);
  };

  const handleDismiss = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  };

  return (
    <div className="relative" ref={drawerRef}>
      {/* Bell Button */}
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="relative inline-flex items-center justify-center p-2 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 hover:text-slate-900 dark:hover:text-white transition-all shadow-2xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 dark:focus-visible:ring-emerald-400"
        aria-label={`${t('header.notifications', 'Notification Center')}. ${unreadCount} unread alerts.`}
        aria-expanded={isOpen}
      >
        <Bell className="h-4 w-4" aria-hidden="true" />
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 flex h-4 min-w-4 px-1 items-center justify-center rounded-full bg-rose-600 text-[10px] font-bold text-white shadow-xs animate-pulse">
            {unreadCount}
          </span>
        )}
      </button>

      {/* Flyout Dropdown Drawer */}
      {isOpen && (
        <div
          role="dialog"
          aria-label={t('notifications.title', 'Actionable Notifications')}
          className="absolute right-0 mt-2 w-80 sm:w-96 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl z-50 overflow-hidden animate-in fade-in zoom-in-95 duration-150"
        >
          {/* Header */}
          <div className="px-4 py-3 bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <h3 className="text-xs font-bold tracking-tight text-slate-900 dark:text-slate-100 uppercase">
                {t('notifications.title', 'Actionable Alerts')}
              </h3>
              {unreadCount > 0 && (
                <span className="px-1.5 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 dark:bg-amber-950/60 text-amber-900 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                  {unreadCount}
                </span>
              )}
            </div>
            {notifications.length > 0 && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 dark:text-emerald-400 hover:underline"
              >
                <CheckCheck className="h-3 w-3" />
                {t('notifications.mark_all_read', 'Mark all read')}
              </button>
            )}
          </div>

          {/* Body List */}
          <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/60">
            {loading && notifications.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400">
                Checking system alerts...
              </div>
            ) : notifications.length === 0 ? (
              <div className="p-8 text-center">
                <CheckCheck className="h-8 w-8 text-emerald-600 dark:text-emerald-400 mx-auto mb-2 opacity-80" />
                <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                  {t('notifications.empty', 'All systems balanced')}
                </p>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
                  No pending maker-checker vouchers or unreferenced deposits.
                </p>
              </div>
            ) : (
              notifications.map((item) => (
                <div
                  key={item.id}
                  onClick={() => handleItemClick(item)}
                  className={`p-3.5 flex items-start gap-3 cursor-pointer transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/50 ${
                    item.read
                      ? 'opacity-65 bg-transparent'
                      : 'bg-emerald-50/30 dark:bg-emerald-950/20'
                  }`}
                >
                  <div className="p-2 rounded-lg bg-emerald-100/80 dark:bg-emerald-900/40 text-emerald-800 dark:text-emerald-300 shrink-0">
                    {item.type === 'approval' ? (
                      <Receipt className="h-4 w-4" />
                    ) : item.type === 'suspense' ? (
                      <Landmark className="h-4 w-4" />
                    ) : (
                      <AlertTriangle className="h-4 w-4" />
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-1">
                      <p className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                        {item.title}
                      </p>
                      <button
                        type="button"
                        onClick={(e) => handleDismiss(e, item.id)}
                        className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 p-0.5"
                        title={t('notifications.clear', 'Clear')}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 mt-0.5 line-clamp-2 leading-relaxed">
                      {item.description}
                    </p>
                    <div className="mt-2 flex items-center justify-between text-[10px]">
                      <span className="font-mono text-amber-700 dark:text-amber-400 font-medium">
                        {item.timestamp}
                      </span>
                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-400">
                        Resolve <ArrowRight className="h-2.5 w-2.5" />
                      </span>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
