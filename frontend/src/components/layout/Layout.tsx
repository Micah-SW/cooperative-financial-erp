import { apiGet } from '../../api/client';
import React, { useState, useEffect } from 'react';
import { Outlet } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { ToastContainer } from '../ui/ToastContainer';
import { GlobalSearchModal } from '../ui/GlobalSearchModal';
import { useLanguage } from '../../context/LanguageContext';

export const Layout: React.FC = () => {
  const [sandbox,setSandbox] = useState(location.port === '47593');
  useEffect(()=>{if(location.port==='47593')return; const c=new AbortController();apiGet<{simulation:unknown}>('/field/company',{signal:c.signal}).then(r=>setSandbox(Boolean(r.simulation))).catch(()=>{}); return ()=>c.abort()},[]);
  const [marble, setMarble] = useState(() => localStorage.getItem('coop_finish') !== 'classic');
  const toggleFinish = () => {
    localStorage.setItem('coop_finish', marble ? 'classic' : 'marble');
    setMarble(!marble);
  };
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const { t, language } = useLanguage();
  const [offline, setOffline] = useState(!navigator.onLine);
  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    return () => {
      window.removeEventListener('online', update);
      window.removeEventListener('offline', update);
    };
  }, []);
  useEffect(() => {
    if (!sidebarOpen) return;
    const panel = document.querySelector('aside');
    const content = document.getElementById('main-content')?.parentElement;
    if (!panel || !content) return;
    const previous = document.activeElement;
    content.inert = true;
    panel.querySelector('button')?.focus();
    const media = window.matchMedia('(min-width: 1024px)');
    const close = () => setSidebarOpen(false);
    media.addEventListener('change', close);
    return () => {
      media.removeEventListener('change', close);
      content.inert = false;
      if (previous instanceof HTMLElement) previous.focus();
    };
  }, [sidebarOpen]);

  // Global keyboard shortcut: Ctrl+K / Cmd+K to open Global Search Omnibar
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSidebarOpen(false);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };

    window.addEventListener('keydown', handleGlobalKeyDown);
    return () => window.removeEventListener('keydown', handleGlobalKeyDown);
  }, []);

  return (
    <div data-finish={marble ? 'marble' : 'classic'} className="workspace flex h-dvh bg-[#f5f7f5] dark:bg-[#0b0f17] text-slate-900 dark:text-slate-100 overflow-hidden font-sans transition-colors">
      {/* WCAG 2.2 Accessible Skip to Content Link */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 z-50 px-4 py-2 bg-emerald-800 text-white font-semibold rounded-lg shadow-xl ring-2 ring-amber-400 focus:outline-none"
      >
        {t('app.skip_to_content', 'Skip to main content')}
      </a>

      {/* Collapsible Institutional Sidebar */}
      <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Sticky Institutional Header */}
        <Header
          marble={marble}
          onToggleFinish={toggleFinish}
          onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
          onOpenSearch={() => setSearchOpen(true)}
        />

        {/* Page Content Viewport */}
        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 bg-[#f5f7f5] dark:bg-[#0b0f17] focus:outline-none transition-colors"
        >
          <div className="max-w-7xl mx-auto space-y-6">
            {offline && (
              <p role="alert" className="rounded-xl p-4 text-sm bg-amber-100 text-amber-950">
                {language === 'am'
                  ? 'ግንኙነት ተቋርጧል። ከመድገምዎ በፊት መዝገቡን ያረጋግጡ።'
                  : 'Connection lost. Check recent entries after reconnecting before submitting again.'}
              </p>
            )}
            {sandbox&&<div role="note" className="book-note mb-4">Wanza · Simulated company · Fictional records only</div>}
            <Outlet />
          </div>
        </main>
      </div>

      {/* Mounted Global Toast Notification Engine */}
      <ToastContainer />

      {/* Mounted Omnibar Global Search Modal */}
      <GlobalSearchModal isOpen={searchOpen} onClose={() => setSearchOpen(false)} />
    </div>
  );
};
