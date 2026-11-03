import React from 'react';
import { useAuth } from '../../context/AuthContext';
import { formatDualDate } from '../../utils/ethiopianDate';
import { Badge } from '../ui/Badge';
import { Menu, LogOut, Calendar } from 'lucide-react';

export interface HeaderProps {
  onToggleSidebar: () => void;
}

export const Header: React.FC<HeaderProps> = ({ onToggleSidebar }) => {
  const { user, logout } = useAuth();
  const todayDual = formatDualDate(new Date());

  return (
    <header className="h-16 bg-white border-b border-gray-200 px-4 sm:px-6 flex items-center justify-between shadow-xs sticky top-0 z-30">
      {/* Left: Mobile Toggle & Dual Date */}
      <div className="flex items-center gap-4">
        <button
          onClick={onToggleSidebar}
          className="lg:hidden p-2 rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-700 focus:outline-none"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Dual Date Header */}
        <div className="flex items-center gap-2 text-xs text-gray-600 bg-gray-50 px-3 py-1.5 rounded-lg border border-gray-200/70">
          <Calendar className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
          <span className="font-medium text-gray-900">{todayDual}</span>
        </div>
      </div>

      {/* Right: User Profile & Logout */}
      <div className="flex items-center gap-3">
        {user && (
          <div className="flex items-center gap-3">
            <div className="hidden sm:flex flex-col text-right">
              <span className="text-xs font-semibold text-gray-900 leading-tight">
                {user.full_name}
              </span>
              <span className="text-[10px] text-gray-400 font-mono">
                @{user.username}
              </span>
            </div>
            <Badge status={user.role} className="text-[11px] px-2 py-0.5">
              {user.role}
            </Badge>
          </div>
        )}

        <div className="h-6 w-px bg-gray-200 mx-1" />

        <button
          onClick={logout}
          title="Sign out"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-rose-50 hover:text-rose-700 transition-colors border border-transparent hover:border-rose-200"
        >
          <LogOut className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Logout</span>
        </button>
      </div>
    </header>
  );
};
