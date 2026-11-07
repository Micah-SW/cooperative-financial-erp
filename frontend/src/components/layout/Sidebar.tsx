import React, { useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { cn } from '../../utils/cn';
import {
  LayoutDashboard,
  Users,
  Coins,
  Landmark,
  Building2,
  HardHat,
  Receipt,
  PiggyBank,
  FileBarChart2,
  Settings,
  FileText,
  X,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  FileSignature,
  Scale,
  History,
  UserCheck,
} from 'lucide-react';
import { UserRole } from '../../types';

export interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
}

interface NavItemConfig {
  id: string;
  i18nKey: string;
  defaultName: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: UserRole[];
  group: 'core' | 'ops' | 'assets' | 'governance' | 'admin';
  badgeKey?: 'pending_approvals' | 'unreconciled_deposits';
}

export const Sidebar: React.FC<SidebarProps> = ({
  isOpen,
  onClose,
  isCollapsed: externalCollapsed,
  onToggleCollapse: externalToggleCollapse,
}) => {
  const { user } = useAuth();
  const { t } = useLanguage();

  // Internal collapse state fallback
  const [internalCollapsed, setInternalCollapsed] = useState(false);
  const isCollapsed = externalCollapsed !== undefined ? externalCollapsed : internalCollapsed;
  const toggleCollapse =
    externalToggleCollapse !== undefined
      ? externalToggleCollapse
      : () => setInternalCollapsed((prev) => !prev);

  const navItems: NavItemConfig[] = [
    // 1. Core & Executive
    {
      id: 'dashboard',
      i18nKey: user?.role === 'MEMBER' ? 'nav.my_overview' : 'nav.dashboard',
      defaultName: user?.role === 'MEMBER' ? 'My Overview' : 'Dashboard',
      href: '/dashboard',
      icon: LayoutDashboard,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'MEMBER', 'TREASURER', 'VIEWER'],
      group: 'core',
    },
    {
      id: 'statement',
      i18nKey: 'nav.my_statement',
      defaultName: 'My Statement',
      href: '/my-statement',
      icon: FileText,
      roles: ['MEMBER'],
      group: 'core',
    },
    {
      id: 'portal',
      i18nKey: 'nav.portal',
      defaultName: 'Member Self-Service',
      href: '/member-portal',
      icon: UserCheck,
      roles: ['MEMBER'],
      group: 'core',
    },

    // 2. Financial Operations
    {
      id: 'approvals',
      i18nKey: 'nav.approvals',
      defaultName: 'Maker-Checker Approvals',
      href: '/approvals',
      icon: ShieldCheck,
      roles: ['ADMIN', 'OFFICER', 'TREASURER', 'AUDITOR'],
      group: 'ops',
    },
    {
      id: 'contributions',
      i18nKey: 'nav.contributions',
      defaultName: 'Contributions & Dues',
      href: '/contributions',
      icon: Coins,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'ops',
    },
    {
      id: 'expenses',
      i18nKey: 'nav.expenses',
      defaultName: 'Expense Vouchers',
      href: '/expenses',
      icon: Receipt,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'ops',
    },
    {
      id: 'bank',
      i18nKey: 'nav.bank',
      defaultName: 'Bank Reconciliation',
      href: '/bank-reconciliation',
      icon: Landmark,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER'],
      group: 'ops',
    },
    {
      id: 'funds',
      i18nKey: 'nav.funds',
      defaultName: 'Restricted Funds',
      href: '/funds',
      icon: PiggyBank,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'ops',
    },

    // 3. Assets & Real Estate
    {
      id: 'members',
      i18nKey: 'nav.members',
      defaultName: 'Members Directory',
      href: '/members',
      icon: Users,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'assets',
    },
    {
      id: 'properties',
      i18nKey: 'nav.properties',
      defaultName: 'Commercial Properties',
      href: '/properties',
      icon: Building2,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'assets',
    },
    {
      id: 'leases',
      i18nKey: 'nav.leases',
      defaultName: 'Commercial Leases',
      href: '/leases',
      icon: FileSignature,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'assets',
    },
    {
      id: 'projects',
      i18nKey: 'nav.projects',
      defaultName: 'Capital Projects',
      href: '/projects',
      icon: HardHat,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'assets',
    },

    // 4. Governance & Audit
    {
      id: 'reports',
      i18nKey: 'nav.reports',
      defaultName: 'Financial Reports',
      href: '/reports',
      icon: FileBarChart2,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
      group: 'governance',
    },
    {
      id: 'governance',
      i18nKey: 'nav.governance',
      defaultName: 'Board Governance & Vault',
      href: '/governance',
      icon: Scale,
      roles: ['ADMIN', 'OFFICER', 'AUDITOR', 'TREASURER', 'VIEWER', 'MEMBER'],
      group: 'governance',
    },
    {
      id: 'audit_logs',
      i18nKey: 'nav.audit_logs',
      defaultName: 'Audit Trail & Compliance',
      href: '/audit-logs',
      icon: History,
      roles: ['ADMIN', 'AUDITOR'],
      group: 'governance',
    },

    // 5. Administration
    {
      id: 'settings',
      i18nKey: 'nav.settings',
      defaultName: 'System Settings',
      href: '/settings',
      icon: Settings,
      roles: ['ADMIN'],
      group: 'admin',
    },
  ];


  const visibleItems = navItems.filter(
    (item) => user && item.roles.includes(user.role)
  );

  // Group items
  const groups: { key: NavItemConfig['group']; labelKey: string; defaultLabel: string }[] = [
    { key: 'core', labelKey: 'nav.group_core', defaultLabel: 'Core' },
    { key: 'ops', labelKey: 'nav.group_ops', defaultLabel: 'Financial Operations' },
    { key: 'assets', labelKey: 'nav.group_assets', defaultLabel: 'Assets & Registry' },
    { key: 'governance', labelKey: 'nav.group_governance', defaultLabel: 'Governance' },
    { key: 'admin', labelKey: 'nav.group_admin', defaultLabel: 'Administration' },
  ];

  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/70 backdrop-blur-xs lg:hidden transition-opacity"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      {/* Sidebar Container */}
      <aside
        className={cn(
          'fixed top-0 bottom-0 left-0 z-50 bg-[#0f172a] dark:bg-[#0b0f17] text-white flex flex-col transition-all duration-300 ease-in-out border-r border-slate-800/80 shadow-xl lg:static lg:translate-x-0',
          isOpen ? 'translate-x-0' : '-translate-x-full',
          isCollapsed ? 'lg:w-20' : 'lg:w-64',
          'w-64'
        )}
        role="navigation"
        aria-label="Main Navigation"
      >
        {/* Cooperative Brand Header */}
        <div className="h-16 flex items-center justify-between px-4 bg-[#0a0e17] border-b border-slate-800/80 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            {/* Ge'ez Symbol Shield */}
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#166534] to-[#14532d] border border-amber-500/40 flex items-center justify-center font-bold text-base text-amber-200 shadow-md shrink-0">
              ሴ
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <h1 className="font-bold text-xs tracking-tight text-white leading-tight truncate">
                  {t('app.name', "Ethiopian Women's ERP")}
                </h1>
                <p className="text-[10px] text-amber-400 font-medium font-ethiopic truncate">
                  {t('app.subtitle', 'የሴቶች የህብረት ሥራ ማህበር')}
                </p>
              </div>
            )}
          </div>

          {/* Mobile close button */}
          <button
            type="button"
            onClick={onClose}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 focus:outline-none"
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Groupings & Links */}
        <nav className="flex-1 px-3 py-4 space-y-4 overflow-y-auto overflow-x-hidden">
          {groups.map((grp) => {
            const grpItems = visibleItems.filter((i) => i.group === grp.key);
            if (grpItems.length === 0) return null;

            return (
              <div key={grp.key} className="space-y-1">
                {/* Group Section Header (only when not collapsed) */}
                {!isCollapsed && (
                  <div className="px-3 pt-2 pb-1 text-[10px] font-bold tracking-wider uppercase text-slate-400">
                    {t(grp.labelKey, grp.defaultLabel)}
                  </div>
                )}

                {grpItems.map((item) => {
                  const Icon = item.icon;
                  const label = t(item.i18nKey, item.defaultName);

                  return (
                    <NavLink
                      key={item.id}
                      to={item.href}
                      onClick={() => onClose()}
                      title={isCollapsed ? label : undefined}
                      className={({ isActive }) =>
                        cn(
                          'group relative flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-medium tracking-wide transition-all outline-none focus-visible:ring-2 focus-visible:ring-emerald-400',
                          isActive
                            ? 'bg-[#14532d] text-white shadow-sm font-semibold border-l-4 border-amber-400 pl-2.5'
                            : 'text-slate-300 hover:bg-slate-800/80 hover:text-white border-l-4 border-transparent',
                          isCollapsed && 'justify-center px-0 border-l-0'
                        )
                      }
                    >
                      {({ isActive }) => (
                        <>
                          <Icon
                            className={cn(
                              'h-4 w-4 shrink-0 transition-transform duration-150',
                              isActive
                                ? 'text-amber-300 scale-105'
                                : 'text-slate-400 group-hover:text-slate-200'
                            )}
                          />
                          {!isCollapsed && <span className="truncate">{label}</span>}
                          {isCollapsed && isActive && (
                            <span className="absolute right-1 top-2.5 h-1.5 w-1.5 rounded-full bg-amber-400" />
                          )}
                        </>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            );
          })}
        </nav>

        {/* Footer: User Profile & Collapse Toggle */}
        <div className="p-3 border-t border-slate-800/80 bg-[#0a0e17] shrink-0 space-y-2">
          {/* User Mini Card */}
          {user && (
            <div
              className={cn(
                'flex items-center gap-2.5 p-1.5 rounded-lg bg-slate-900/60 border border-slate-800/60',
                isCollapsed && 'justify-center p-1'
              )}
            >
              <div
                className="h-7 w-7 rounded-full bg-emerald-800 text-amber-200 border border-amber-500/30 flex items-center justify-center font-bold text-xs shrink-0"
                title={user.full_name}
              >
                {user.full_name.charAt(0).toUpperCase()}
              </div>
              {!isCollapsed && (
                <div className="flex-1 min-w-0">
                  <p className="text-xs font-semibold text-white truncate">
                    {user.full_name}
                  </p>
                  <p className="text-[10px] text-amber-400/90 font-mono uppercase tracking-wider truncate">
                    {user.role}
                  </p>
                </div>
              )}
            </div>
          )}

          {/* Desktop Sidebar Collapse Toggle Button */}
          <div className="hidden lg:flex justify-end">
            <button
              type="button"
              onClick={toggleCollapse}
              className="w-full flex items-center justify-center gap-2 px-2 py-1.5 rounded-lg text-xs font-medium text-slate-400 hover:text-white hover:bg-slate-800/80 transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-400"
              aria-label={isCollapsed ? t('header.expand_sidebar', 'Expand Sidebar') : t('header.collapse_sidebar', 'Collapse Sidebar')}
              title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {isCollapsed ? (
                <ChevronRight className="h-4 w-4" />
              ) : (
                <>
                  <ChevronLeft className="h-4 w-4" />
                  <span className="text-[11px] font-sans text-slate-400">
                    {t('header.collapse_sidebar', 'Collapse')}
                  </span>
                </>
              )}
            </button>
          </div>
        </div>
      </aside>
    </>
  );
};
