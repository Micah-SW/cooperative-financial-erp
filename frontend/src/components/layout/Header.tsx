import React from 'react';
import { useLocation, Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { formatDualDate } from '../../utils/ethiopianDate';
import { Badge } from '../ui/Badge';
import { LanguageToggle } from '../ui/LanguageToggle';
import { ThemeToggle } from '../ui/ThemeToggle';
import { NotificationBell } from '../ui/NotificationBell';
import {
  Menu,
  LogOut,
  Calendar,
  Search,
  ChevronRight,
  Command,
} from 'lucide-react';

export interface HeaderProps {
  onToggleSidebar: () => void;
  onOpenSearch?: () => void;
}

export const Header: React.FC<HeaderProps> = ({ onToggleSidebar, onOpenSearch }) => {
  const { user, logout } = useAuth();
  const { language, t } = useLanguage();
  const location = useLocation();

  const todayDual = formatDualDate(new Date(), language);

  // Generate dynamic breadcrumb items based on current route
  const getBreadcrumbs = () => {
    const path = location.pathname;
    const parts = path.split('/').filter(Boolean);

    if (parts.length === 0 || parts[0] === 'dashboard') {
      return [{ label: t('nav.dashboard', 'Dashboard'), to: '/dashboard' }];
    }

    const breadcrumbs = [{ label: 'ERP', to: '/dashboard' }];

    if (parts[0] === 'members') {
      breadcrumbs.push({ label: t('nav.members', 'Members Directory'), to: '/members' });
      if (parts[1]) {
        breadcrumbs.push({ label: 'Member Profile', to: `/members/${parts[1]}` });
      }
    } else if (parts[0] === 'contributions') {
      breadcrumbs.push({ label: t('nav.contributions', 'Contributions & Dues'), to: '/contributions' });
    } else if (parts[0] === 'bank-reconciliation') {
      breadcrumbs.push({ label: t('nav.bank', 'Bank Reconciliation'), to: '/bank-reconciliation' });
    } else if (parts[0] === 'properties') {
      breadcrumbs.push({ label: t('nav.properties', 'Commercial Leases'), to: '/properties' });
      if (parts[1]) {
        breadcrumbs.push({ label: 'Property Detail', to: `/properties/${parts[1]}` });
      }
    } else if (parts[0] === 'projects') {
      breadcrumbs.push({ label: t('nav.projects', 'Capital Projects'), to: '/projects' });
    } else if (parts[0] === 'expenses') {
      breadcrumbs.push({ label: t('nav.expenses', 'Expense Vouchers'), to: '/expenses' });
    } else if (parts[0] === 'funds') {
      breadcrumbs.push({ label: t('nav.funds', 'Restricted Funds'), to: '/funds' });
      if (parts[1]) {
        breadcrumbs.push({ label: 'Fund Ledger', to: `/funds/${parts[1]}` });
      }
    } else if (parts[0] === 'reports') {
      breadcrumbs.push({ label: t('nav.reports', 'Financial Reports'), to: '/reports' });
    } else if (parts[0] === 'settings') {
      breadcrumbs.push({ label: t('nav.settings', 'System Settings'), to: '/settings' });
    } else if (parts[0] === 'my-statement' || parts[0] === 'member-statement') {
      breadcrumbs.push({ label: t('nav.my_statement', 'My Statement'), to: '/my-statement' });
    } else {
      breadcrumbs.push({ label: parts[0].charAt(0).toUpperCase() + parts[0].slice(1), to: path });
    }

    return breadcrumbs;
  };

  const breadcrumbs = getBreadcrumbs();

  return (
    <header className="h-16 bg-white dark:bg-[#0f172a] border-b border-slate-200 dark:border-slate-800 px-3 sm:px-6 flex items-center justify-between shadow-2xs sticky top-0 z-30 transition-colors">
      {/* Left: Mobile Toggle & Dynamic Breadcrumbs */}
      <div className="flex items-center gap-2 sm:gap-4 min-w-0">
        <button
          type="button"
          onClick={onToggleSidebar}
          className="lg:hidden p-2 rounded-lg text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 shrink-0"
          aria-label={t('header.toggle_sidebar', 'Toggle Sidebar')}
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Dynamic Breadcrumbs Hierarchy */}
        <nav aria-label="Breadcrumb" className="hidden sm:flex items-center gap-1.5 text-xs">
          {breadcrumbs.map((crumb, idx) => {
            const isLast = idx === breadcrumbs.length - 1;
            return (
              <React.Fragment key={crumb.to + idx}>
                {idx > 0 && (
                  <ChevronRight className="h-3.5 w-3.5 text-slate-400 dark:text-slate-600 shrink-0" />
                )}
                {isLast ? (
                  <span
                    aria-current="page"
                    className="font-semibold text-slate-900 dark:text-slate-100 truncate max-w-[160px] md:max-w-xs"
                  >
                    {crumb.label}
                  </span>
                ) : (
                  <Link
                    to={crumb.to}
                    className="text-slate-500 dark:text-slate-400 hover:text-emerald-700 dark:hover:text-emerald-400 transition-colors truncate max-w-[100px]"
                  >
                    {crumb.label}
                  </Link>
                )}
              </React.Fragment>
            );
          })}
        </nav>

        {/* Omnibar Search Trigger Button */}
        {onOpenSearch && (
          <button
            type="button"
            onClick={onOpenSearch}
            className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs text-slate-500 dark:text-slate-400 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 hover:border-emerald-600/50 dark:hover:border-emerald-400/50 hover:bg-slate-100 dark:hover:bg-slate-800 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 shadow-2xs"
            aria-label={t('header.search', 'Search (Ctrl+K)')}
            title="Global search (Ctrl+K)"
          >
            <Search className="h-3.5 w-3.5 text-emerald-700 dark:text-emerald-400 shrink-0" />
            <span className="hidden md:inline font-normal">
              {t('header.search', 'Search (Ctrl+K)...')}
            </span>
            <kbd className="hidden lg:inline-flex items-center gap-0.5 px-1.5 py-0.5 text-[10px] font-mono text-slate-500 dark:text-slate-400 bg-white dark:bg-slate-900 rounded border border-slate-200 dark:border-slate-700">
              <Command className="h-2.5 w-2.5" /> K
            </kbd>
          </button>
        )}
      </div>

      {/* Right: Date, Localization, Theme, Notifications & User Profile */}
      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        {/* Dual Calendar Date Header */}
        <div
          className="hidden xl:flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/80 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700"
          title={t('header.today', 'Current Working Date')}
        >
          <Calendar className="h-3.5 w-3.5 text-emerald-700 dark:text-emerald-400 shrink-0" />
          <span className="font-medium text-slate-900 dark:text-slate-100 font-mono text-[11px]">
            {todayDual}
          </span>
        </div>

        {/* Language Switcher */}
        <LanguageToggle />

        {/* Theme Switcher */}
        <ThemeToggle />

        {/* Actionable Notification Bell & Drawer */}
        <NotificationBell />

        <div className="h-5 w-px bg-slate-200 dark:bg-slate-800 hidden sm:block" />

        {/* User Profile Chip */}
        {user && (
          <div className="flex items-center gap-2 sm:gap-3">
            <div className="hidden md:flex flex-col text-right">
              <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 leading-tight truncate max-w-[130px]">
                {user.full_name}
              </span>
              <span className="text-[10px] text-slate-600 dark:text-slate-400 font-mono">
                @{user.username}
              </span>
            </div>
            <Badge status={user.role} className="hidden sm:inline-flex text-[10px] px-2 py-0.5">
              {user.role}
            </Badge>
          </div>
        )}

        {/* Logout Button */}
        <button
          type="button"
          onClick={logout}
          title={t('nav.logout', 'Sign Out')}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-rose-50 dark:hover:bg-rose-950/40 hover:text-rose-700 dark:hover:text-rose-300 transition-colors border border-transparent hover:border-rose-200 dark:hover:border-rose-800/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
          aria-label={t('nav.logout', 'Sign Out')}
        >
          <LogOut className="h-3.5 w-3.5 shrink-0" />
          <span className="hidden lg:inline">{t('nav.logout', 'Sign Out')}</span>
        </button>
      </div>
    </header>
  );
};
