import React from 'react';
import { useLanguage } from '../../context/LanguageContext';
import { Languages } from 'lucide-react';

export interface LanguageToggleProps {
  className?: string;
}

export const LanguageToggle: React.FC<LanguageToggleProps> = ({ className = '' }) => {
  const { language, toggleLanguage } = useLanguage();

  return (
    <button
      type="button"
      onClick={toggleLanguage}
      className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold tracking-wide transition-all border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700/70 hover:border-emerald-600/40 dark:hover:border-emerald-400/40 shadow-2xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 dark:focus-visible:ring-emerald-400 ${className}`}
      aria-label={`Switch language. Current language: ${language === 'en' ? 'English' : 'Amharic'}`}
      title={language === 'en' ? 'ወደ አማርኛ ቀይር (Switch to Amharic)' : 'Switch to English'}
    >
      <Languages className="h-3.5 w-3.5 text-emerald-700 dark:text-emerald-400 shrink-0" aria-hidden="true" />
      <span className="flex items-center gap-1">
        <span className={language === 'en' ? 'text-emerald-800 dark:text-emerald-300 font-bold' : 'text-slate-400 dark:text-slate-500'}>
          EN
        </span>
        <span className="text-slate-300 dark:text-slate-600">/</span>
        <span className={language === 'am' ? 'text-emerald-800 dark:text-emerald-300 font-bold font-ethiopic' : 'text-slate-400 dark:text-slate-500 font-ethiopic'}>
          አማ
        </span>
      </span>
    </button>
  );
};
