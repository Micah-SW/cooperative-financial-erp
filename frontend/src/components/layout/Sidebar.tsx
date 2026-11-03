import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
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
} from 'lucide-react';
import { UserRole } from '../../types';

export interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

interface NavItem {
  name: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: UserRole[];
}

export const Sidebar: React.FC<SidebarProps> = ({ isOpen, onClose }) => {
  const { user } = useAuth();

  const navItems: NavItem[] = [
    // Common / Dashboard
    {
      name: user?.role === 'MEMBER' ? 'My Overview' : 'Dashboard',
      href: '/dashboard',
      icon: LayoutDashboard,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'MEMBER', 'TREASURER', 'VIEWER'],
    },
    // Member self-service statement
    {
      name: 'My Statement',
      href: '/my-statement',
      icon: FileText,
      roles: ['MEMBER'],
    },
    // Operations Desk (Staff & Auditor)
    {
      name: 'Members Directory',
      href: '/members',
      icon: Users,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    {
      name: 'Contributions & Dues',
      href: '/contributions',
      icon: Coins,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    {
      name: 'Bank Reconciliation',
      href: '/bank-reconciliation',
      icon: Landmark,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER'],
    },
    {
      name: 'Commercial Properties',
      href: '/properties',
      icon: Building2,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    {
      name: 'Capital Projects',
      href: '/projects',
      icon: HardHat,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    {
      name: 'Expense Vouchers',
      href: '/expenses',
      icon: Receipt,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    {
      name: 'Restricted Funds',
      href: '/funds',
      icon: PiggyBank,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    {
      name: 'Financial Reports',
      href: '/reports',
      icon: FileBarChart2,
      roles: ['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER'],
    },
    // Admin Only
    {
      name: 'System Settings',
      href: '/settings',
      icon: Settings,
      roles: ['ADMIN'],
    },
  ];

  const visibleItems = navItems.filter(
    (item) => user && item.roles.includes(user.role)
  );

  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Sidebar Container */}
      <aside
        className={cn(
          'fixed top-0 bottom-0 left-0 z-50 w-64 bg-slate-900 text-white flex flex-col transition-transform duration-200 ease-in-out lg:static lg:translate-x-0',
          isOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Cooperative Brand Logo */}
        <div className="h-16 flex items-center justify-between px-6 bg-slate-950/60 border-b border-slate-800">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-emerald-600 flex items-center justify-center font-bold text-white shadow-md">
              ሴ
            </div>
            <div>
              <h1 className="font-bold text-sm tracking-tight text-white leading-tight">
                Ethiopian Women's ERP
              </h1>
              <p className="text-[10px] text-emerald-400 font-medium">
                የሴቶች የህብረት ሥራ ማህበር
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Link List */}
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {visibleItems.map((item) => (
            <NavLink
              key={item.name}
              to={item.href}
              onClick={() => onClose()}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold tracking-wide transition-colors',
                  isActive
                    ? 'bg-emerald-600 text-white shadow-sm'
                    : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
                )
              }
            >
              <item.icon className="h-4 w-4 shrink-0" />
              <span>{item.name}</span>
            </NavLink>
          ))}
        </nav>

        {/* User Mini Profile in Sidebar Footer */}
        {user && (
          <div className="p-4 border-t border-slate-800/80 bg-slate-950/40">
            <div className="flex items-center gap-3">
              <div className="h-8 w-8 rounded-full bg-emerald-700/60 text-emerald-200 border border-emerald-500/30 flex items-center justify-center font-semibold text-xs">
                {user.full_name.charAt(0).toUpperCase()}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-xs font-semibold text-white truncate">
                  {user.full_name}
                </p>
                <p className="text-[10px] text-emerald-400 uppercase font-mono tracking-wider truncate">
                  {user.role}
                </p>
              </div>
            </div>
          </div>
        )}
      </aside>
    </>
  );
};
