import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  X,
  Users,
  Building2,
  HardHat,
  Landmark,
  LayoutDashboard,
  Coins,
  Receipt,
  PiggyBank,
  FileBarChart2,
  Settings,
  ShieldCheck,
  FileText,
  ArrowRight,
  Command,
} from 'lucide-react';
import { membersApi } from '../../api/members';
import { propertiesApi } from '../../api/properties';
import { projectsApi } from '../../api/projects';
import { bankApi } from '../../api/bank';
import { useLanguage } from '../../context/LanguageContext';
import { useAuth } from '../../context/AuthContext';

export interface GlobalSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
}

interface SearchResultItem {
  id: string;
  category: 'nav' | 'member' | 'property' | 'project' | 'bank';
  title: string;
  subtitle: string;
  badge?: string;
  route: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const GlobalSearchModal: React.FC<GlobalSearchModalProps> = ({ isOpen, onClose }) => {
  const { t } = useLanguage();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [isSearching, setIsSearching] = useState(false);

  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  // Navigation desk items
  const routes: SearchResultItem[] = [
    {
      id: 'nav-dashboard',
      category: 'nav',
      title: t('nav.dashboard', 'Dashboard'),
      subtitle: 'Executive financial summary & key cooperative metrics',
      route: '/dashboard',
      icon: LayoutDashboard,
    },
    {
      id: 'nav-members',
      category: 'nav',
      title: t('nav.members', 'Members Directory'),
      subtitle: 'Member directory and shareholdings',
      route: '/members',
      icon: Users,
    },
    {
      id: 'nav-contributions',
      category: 'nav',
      title: t('nav.contributions', 'Contributions & Dues'),
      subtitle: 'Monthly 300/50 savings and operating fee deposits',
      route: '/contributions',
      icon: Coins,
    },
    {
      id: 'nav-bank',
      category: 'nav',
      title: t('nav.bank', 'Bank Reconciliation & Suspense'),
      subtitle: 'CBE statement matching and unreferenced suspense parking',
      route: '/bank-reconciliation',
      icon: Landmark,
    },
    {
      id: 'nav-properties',
      category: 'nav',
      title: t('nav.properties', 'Commercial Leases & Properties'),
      subtitle: 'Mall rental units, tenant leases, and union income',
      route: '/properties',
      icon: Building2,
    },
    {
      id: 'nav-projects',
      category: 'nav',
      title: t('nav.projects', 'Capital Projects'),
      subtitle: 'Construction phases, budgets, and contractor retention',
      route: '/projects',
      icon: HardHat,
    },
    {
      id: 'nav-expenses',
      category: 'nav',
      title: t('nav.expenses', 'Expense Vouchers'),
      subtitle: 'Maker-Checker multi-stage authorization workflow',
      route: '/expenses',
      icon: Receipt,
    },
    {
      id: 'nav-funds',
      category: 'nav',
      title: t('nav.funds', 'Restricted Funds'),
      subtitle: 'Operating, Mall Project, and Property Development reserves',
      route: '/funds',
      icon: PiggyBank,
    },
    {
      id: 'nav-reports',
      category: 'nav',
      title: t('nav.reports', 'Financial Reports'),
      subtitle: 'Trial Balance, Balance Sheet, Income & Expense, Ledger',
      route: '/reports',
      icon: FileBarChart2,
    },
    {
      id: 'nav-settings',
      category: 'nav',
      title: t('nav.settings', 'System Settings & Audit'),
      subtitle: 'System parameters, share valuations, and immutable logs',
      route: '/settings',
      icon: Settings,
    },
    {
      id: 'nav-approvals',
      category: 'nav',
      title: t('nav.approvals', 'Maker-Checker Approvals Queue'),
      subtitle: 'Pending vouchers requiring dual sign-off',
      route: '/approvals',
      icon: ShieldCheck,
    },
    {
      id: 'nav-statement',
      category: 'nav',
      title: t('nav.my_statement', 'My Passbook & Statement'),
      subtitle: 'Contribution history and current holdings',
      route: '/my-statement',
      icon: FileText,
    },
  ];

  const navItems = routes.filter(({route}) => {
    if (!user) return false;
    if (user.role === 'MEMBER') return ['/dashboard', '/my-statement'].includes(route);
    if (route === '/settings') return user.role === 'ADMIN';
    if (route === '/approvals') return !['VIEWER', 'CASHIER'].includes(user.role);
    if (route === '/reports' || route === '/bank-reconciliation') return user.role !== 'VIEWER';
    return route !== '/my-statement';
  });

  // Auto-focus input when opened
  useEffect(() => {
    if (isOpen) {
      setQuery('');
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [isOpen]);

  const latest = useRef(0);
  // Aggregate search across navigation and live backend entities
  const performSearch = useCallback(
    async (q: string) => {
      const request = ++latest.current;
      const cleanQ = q.trim().toLowerCase();
      if (!cleanQ) {
        // When empty, show default quick navigation items
        setIsSearching(false);
        setResults(navItems.slice(0, 6));
        setSelectedIndex(0);
        return;
      }

      setIsSearching(true);
      const items: SearchResultItem[] = [];

      // 1. Navigation items matching query
      const matchedNav = navItems.filter(
        (n) =>
          n.title.toLowerCase().includes(cleanQ) ||
          n.subtitle.toLowerCase().includes(cleanQ)
      );
      items.push(...matchedNav);

      // 2. Fetch live matching members if staff/admin
      if (user && user.role !== 'MEMBER') {
        try {
          const membersRes = await membersApi.listMembers({ search: cleanQ, per_page: 5 });
          if (membersRes && membersRes.items) {
            membersRes.items.forEach((m) => {
              items.push({
                id: `member-${m.id}`,
                category: 'member',
                title: m.full_name,
                subtitle: `Member #${m.member_number} · ${m.phone || 'No phone'}`,
                badge: m.status,
                route: `/members/${m.id}`,
                icon: Users,
              });
            });
          }
        } catch {
          // Ignore search error
        }

        // 3. Match properties
        try {
          const propsRes = await propertiesApi.listProperties({ per_page: 10 });
          if (propsRes && propsRes.items) {
            propsRes.items
              .filter(
                (p) =>
                  p.name.toLowerCase().includes(cleanQ) ||
                  p.address?.toLowerCase().includes(cleanQ)
              )
              .slice(0, 4)
              .forEach((p) => {
                items.push({
                  id: `prop-${p.id}`,
                  category: 'property',
                  title: p.name,
                  subtitle: `${p.address || 'Commercial Property'} · ${p.total_units} unit(s)`,
                  route: `/properties/${p.id}`,
                  icon: Building2,
                });
              });
          }
        } catch {
          // Ignore
        }

        // 4. Match capital projects
        try {
          const projRes = await projectsApi.listProjects({ per_page: 10 });
          if (projRes && projRes.items) {
            projRes.items
              .filter(
                (p) =>
                  p.name.toLowerCase().includes(cleanQ) ||
                  p.description?.toLowerCase().includes(cleanQ)
              )
              .slice(0, 3)
              .forEach((p) => {
                items.push({
                  id: `proj-${p.id}`,
                  category: 'project',
                  title: p.name,
                  subtitle: `${p.description || 'Capital Project'} · ${p.status}`,
                  badge: p.status,
                  route: '/projects',
                  icon: HardHat,
                });
              });
          }
        } catch {
          // Ignore
        }

        // 5. Match bank suspense items
        try {
          const suspense = user.role === 'VIEWER' ? [] : await bankApi.listSuspense();
          if (suspense) {
            suspense
              .filter(
                (s) =>
                  s.bank_reference?.toLowerCase().includes(cleanQ) ||
                  String(s.amount).includes(cleanQ)
              )
              .slice(0, 3)
              .forEach((s) => {
                items.push({
                  id: `suspense-${s.id}`,
                  category: 'bank',
                  title: `Suspense Ref: ${s.bank_reference}`,
                  subtitle: `ETB ${s.amount} parked on ${s.deposit_date}`,
                  badge: s.status,
                  route: '/bank-reconciliation',
                  icon: Landmark,
                });
              });
          }
        } catch {
          // Ignore
        }
      }

      if (request !== latest.current) return;
      setResults(items);
      setSelectedIndex(0);
      setIsSearching(false);
    },
    [user, t]
  );

  useEffect(() => {
    if (!isOpen) return;
    const timer = setTimeout(() => {
      performSearch(query);
    }, 180);
    return () => clearTimeout(timer);
  }, [query, performSearch, isOpen]);

  const handleSelect = (item: SearchResultItem) => {
    onClose();
    navigate(item.route);
  };

  // Keyboard navigation inside modal
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev < results.length - 1 ? prev + 1 : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev > 0 ? prev - 1 : results.length - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (results[selectedIndex]) {
        handleSelect(results[selectedIndex]);
      }
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    }
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-16 sm:pt-24 px-4 bg-slate-950/60 backdrop-blur-xs animate-in fade-in duration-150"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t('search.title', 'Omnibar Quick Jump & Search')}
        className="w-full max-w-2xl rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden elevation-3"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        {/* Search Input Bar */}
        <div className="relative flex items-center px-4 py-3.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40">
          <Search className="h-5 w-5 text-emerald-700 dark:text-emerald-400 shrink-0 mr-3" aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('search.placeholder', 'Search members, leases, projects, accounts, or navigate...')}
            className="w-full bg-transparent text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none"
            role="combobox"
            aria-expanded={results.length > 0}
            aria-controls="global-search-results"
            aria-activedescendant={results[selectedIndex] ? results[selectedIndex].id : undefined}
          />
          {query ? (
            <button
              type="button"
              onClick={() => setQuery('')}
              className="p-1 rounded-md text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              aria-label="Clear search input"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            <div className="flex items-center gap-1 text-[11px] font-mono text-slate-400 dark:text-slate-500 bg-slate-200/60 dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-300/60 dark:border-slate-700">
              <Command className="h-3 w-3 inline" />
              <span>K</span>
            </div>
          )}
        </div>

        {/* Results List */}
        <div
          id="global-search-results"
          ref={listRef}
          role="listbox"
          className="max-h-96 overflow-y-auto p-2 divide-y divide-slate-100 dark:divide-slate-800/60"
        >
          {isSearching ? (
            <div className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">
              Searching cooperative database...
            </div>
          ) : results.length === 0 ? (
            <div className="py-10 text-center">
              <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                {t('search.no_results', 'No matching records found')}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                Try searching for a member name, phone number, property, or desk name.
              </p>
            </div>
          ) : (
            results.map((item, idx) => {
              const isSelected = idx === selectedIndex;
              const Icon = item.icon;
              return (
                <div
                  key={item.id}
                  id={item.id}
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => handleSelect(item)}
                  onMouseEnter={() => setSelectedIndex(idx)}
                  className={`flex items-center justify-between p-3 rounded-xl cursor-pointer transition-all ${
                    isSelected
                      ? 'bg-emerald-800 text-white shadow-sm dark:bg-emerald-700'
                      : 'hover:bg-slate-100 dark:hover:bg-slate-800/60 text-slate-800 dark:text-slate-200'
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className={`p-2 rounded-lg shrink-0 ${
                        isSelected
                          ? 'bg-emerald-900/60 text-white'
                          : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold truncate">
                          {item.title}
                        </span>
                        {item.badge && (
                          <span
                            className={`text-[10px] px-1.5 py-0.2 rounded-full font-mono uppercase tracking-wider ${
                              isSelected
                                ? 'bg-emerald-950/80 text-emerald-200 border border-emerald-600'
                                : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border border-slate-200 dark:border-slate-700'
                            }`}
                          >
                            {item.badge}
                          </span>
                        )}
                      </div>
                      <p
                        className={`text-[11px] truncate mt-0.5 ${
                          isSelected ? 'text-emerald-100' : 'text-slate-500 dark:text-slate-400'
                        }`}
                      >
                        {item.subtitle}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0 ml-3">
                    <span
                      className={`text-[10px] uppercase font-semibold tracking-wider ${
                        isSelected ? 'text-emerald-200' : 'text-slate-400 dark:text-slate-500'
                      }`}
                    >
                      {item.category === 'nav' ? 'Desk' : item.category}
                    </span>
                    <ArrowRight className={`h-3 w-3 ${isSelected ? 'text-white' : 'text-slate-400'}`} />
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Modal Footer Keyboard Shortcut Guide */}
        <div className="px-4 py-2.5 bg-slate-50 dark:bg-slate-800/40 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
          <span>{t('search.shortcut_hint', 'Press Esc to dismiss, ↑↓ to navigate, Enter to select')}</span>
          <span className="font-mono text-[10px]">ESC to close</span>
        </div>
      </div>
    </div>
  );
};
