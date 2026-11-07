import React from 'react';
import { useTheme } from '../../context/ThemeContext';
import { Sun, Moon, Laptop } from 'lucide-react';

export interface ThemeToggleProps {
  className?: string;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ className = '' }) => {
  const { theme, effectiveTheme, toggleTheme } = useTheme();

  const getLabel = () => {
    if (theme === 'system') return 'System theme (auto)';
    if (theme === 'dark') return 'Dark theme active';
    return 'Light theme active';
  };

  const getNextLabel = () => {
    if (theme === 'light') return 'Switch to Dark theme';
    if (theme === 'dark') return 'Switch to System theme';
    return 'Switch to Light theme';
  };

  return (
    <button
      type="button"
      onClick={toggleTheme}
      className={`inline-flex items-center justify-center p-2 rounded-lg text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 hover:text-slate-900 dark:hover:text-white transition-all shadow-2xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 dark:focus-visible:ring-emerald-400 ${className}`}
      aria-label={`${getLabel()}. Click to ${getNextLabel()}`}
      title={`${getLabel()} — Click to switch`}
    >
      {theme === 'system' ? (
        <Laptop className="h-4 w-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
      ) : effectiveTheme === 'dark' ? (
        <Moon className="h-4 w-4 text-amber-400" aria-hidden="true" />
      ) : (
        <Sun className="h-4 w-4 text-amber-600" aria-hidden="true" />
      )}
    </button>
  );
};
