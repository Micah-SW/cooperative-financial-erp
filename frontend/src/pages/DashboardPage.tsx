import { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { ArrowUpRight, RefreshCw, ChevronRight } from 'lucide-react';
import { approvalsApi, bankApi, fundsApi, membersApi, reportsApi, transactionsApi } from '../api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { Button, DataTable, Modal } from '../components/ui';
import type { JournalEntryResponse } from '../types';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

async function available<T>(request: Promise<T>) {
  try {
    return await request;
  } catch {
    return null;
  }
}

async function snapshot(viewer: boolean, cashier: boolean, days: number) {
  const today = new Date();
  const iso = (date: Date) => date.toLocaleDateString('sv-SE', { timeZone: 'Africa/Addis_Ababa' });
  const period = days
    ? { start_date: iso(new Date(today.getTime() - (days - 1) * 86400000)), end_date: iso(today) }
    : {};
  const [members, funds, income, trial, suspense, approvals, journal] = await Promise.all([
    available(membersApi.listMembers({ status: 'ACTIVE', per_page: 1 })),
    available(fundsApi.listFunds()),
    viewer ? undefined : available(reportsApi.getIncomeStatementReport(period)),
    viewer ? undefined : available(reportsApi.getTrialBalanceReport()),
    viewer ? undefined : available(bankApi.listSuspense({ status_filter: 'SUSPENSE' })),
    viewer || cashier ? undefined : available(approvalsApi.listRequests()),
    viewer ? undefined : available(transactionsApi.listTransactions()),
  ]);
  return { members, funds, income, trial, suspense, approvals, journal };
}

export function DashboardPage() {
  const { user } = useAuth();
  const { language } = useLanguage();
  const am = language === 'am';
  const viewer = user?.role === 'VIEWER';
  const cashier = user?.role === 'CASHIER';
  const member = user?.role === 'MEMBER';
  const [data, setData] = useState<Awaited<ReturnType<typeof snapshot>>>();
  const [days, setDays] = useState(30);
  const [revision, refresh] = useState(0);
  const [query, search] = useState('');
  const [page, setPage] = useState(1);
  const [entry, inspect] = useState<JournalEntryResponse>();
  useEffect(() => {
    if (member) return;
    let active = true;
    setData(undefined);
    setPage(1);
    inspect(undefined);
    snapshot(viewer, cashier, days).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [viewer, cashier, member, days, revision]);
  if (member) return <Navigate replace to="/member-portal" />;

  const money = (amount?: string) => (amount == null ? '—' : formatMoney(amount, { locale: language }));
  const funds = data?.funds?.filter((f) => f.is_active);
  const largest = Math.max(1, ...(funds ?? []).map((f) => Math.abs(Number(f.current_balance))));
  const rows =
    data?.journal?.filter((row) =>
      [row.description, row.source_type, row.source_id, row.entry_date, row.total_amount]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    ) ?? [];
  const tasks = [
    { to: '/members', name: am ? 'ንቁ አባላት' : 'Active members', value: data?.members?.total },
    ...(!viewer && !cashier
      ? [
          {
            to: '/approvals',
            name: am ? 'ማጽደቅ የሚጠብቁ' : 'Pending approvals',
            value: data?.approvals?.filter((a) => a.current_status.startsWith('PENDING_')).length,
          },
        ]
      : []),
    ...(!viewer
      ? [
          {
            to: '/bank-reconciliation',
            name: am ? 'ያልተዛመዱ ተቀማጮች' : 'Unmatched deposits',
            value: data?.suspense?.length,
          },
          {
            to: '/reports',
            name: am ? 'የሙከራ ሚዛን' : 'Trial balance',
            value: data?.trial
              ? data.trial.is_balanced
                ? am
                  ? 'ሚዛኑ የተጠበቀ'
                  : 'Balanced'
                : am
                  ? 'ልዩነት'
                  : 'Review imbalance'
              : '—',
          },
        ]
      : []),
  ];

  return (
    <div className="overview space-y-6" aria-busy={!data}>
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <h1>{am ? 'አጠቃላይ እይታ' : 'Cooperative overview'}</h1>
        <Button
          variant="outline"
          disabled={!data}
          onClick={() => refresh((n) => n + 1)}
          className="gap-2"
        >
          <RefreshCw size={15} className={!data ? 'animate-spin' : ''} />
          {am ? 'አድስ' : 'Refresh'}
        </Button>
      </div>
      {data && Object.values(data).includes(null) && (
        <p role="alert" className="text-sm text-amber-800 dark:text-amber-300">
          {am
            ? 'አንዳንድ መረጃዎች አልተገኙም።'
            : 'Some records could not load. Unavailable figures show a dash. Refresh to retry.'}
        </p>
      )}
      {!viewer && (
        <section className="income-panel">
          <div className="flex items-center justify-between gap-3">
            <h2>{am ? 'የገቢ መግለጫ' : 'Income statement'}</h2>
            <select
              aria-label="Income period"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              <option value="30">{am ? 'ያለፉት 30 ቀናት' : 'Last 30 days'}</option>
              <option value="90">{am ? 'ያለፉት 90 ቀናት' : 'Last 90 days'}</option>
              <option value="0">{am ? 'ሁሉም' : 'All time'}</option>
            </select>
          </div>
          <dl className="grid md:grid-cols-3 gap-6 mt-6">
            {[
              [am ? 'ገቢ' : 'Revenue', data?.income?.total_revenue],
              [am ? 'ወጪ' : 'Expenses', data?.income?.total_expense],
              [am ? 'የተጣራ ትርፍ' : 'Net surplus / deficit', data?.income?.net_surplus],
            ].map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{money(value)}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      <div className="grid xl:grid-cols-[1.4fr_1fr] gap-6">
        <section className="desk-panel">
          <Link className="flex items-center justify-between" to="/funds">
            <h2>{am ? 'ፈንዶች' : 'Fund balances'}</h2>
            <ArrowUpRight size={18} />
          </Link>
          {funds?.length === 0 && <p className="mt-6">No active funds</p>}
          {data?.funds === null && <p role="alert">Fund balances unavailable</p>}
          {funds?.map((f) => (
            <Link key={f.id} to={'/funds/' + f.id} className="block mt-5 text-sm">
              <div className="flex justify-between gap-2 flex-wrap">
                <span>{f.name}</span>
                <strong>{money(f.current_balance)}</strong>
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-700 mt-2">
                <div
                  className={
                    Number(f.current_balance) < 0
                      ? 'bg-rose-600 h-full rounded-full'
                      : 'bg-emerald-600 h-full rounded-full'
                  }
                  style={{ width: (Math.abs(Number(f.current_balance)) / largest) * 100 + '%' }}
                />
              </div>
            </Link>
          ))}
        </section>
        <section className="desk-panel">
          <h2>{am ? 'የዕለት ሥራ' : 'Daily operations'}</h2>
          <div className="mt-3 divide-y divide-slate-100 dark:divide-slate-700">
            {tasks.map((task) => (
              <Link key={task.to} to={task.to} className="flex items-center py-3 gap-2 text-sm">
                {task.name}
                <strong
                  className={
                    task.to === '/reports' && data?.trial?.is_balanced === false
                      ? 'ml-auto text-rose-700 dark:text-rose-300'
                      : 'ml-auto'
                  }
                >
                  {task.value ?? '—'}
                </strong>
                <ChevronRight size={15} />
              </Link>
            ))}
          </div>
        </section>
      </div>
      {!viewer && (
        <section className="space-y-4">
          <h2>{am ? 'የቅርብ ጊዜ ግብይቶች' : 'Recent journal entries'}</h2>
          {data?.journal === null ? (
            <p role="alert">Journal unavailable</p>
          ) : (
            <DataTable<JournalEntryResponse>
              data={rows.slice((page - 1) * 7, page * 7)}
              isLoading={!data}
              keyExtractor={(r) => r.id}
              onRowClick={inspect}
              searchQuery={query}
              onSearchChange={(v) => {
                search(v);
                setPage(1);
              }}
              searchPlaceholder={am ? 'ፈልግ' : 'Search latest 100 entries'}
              pagination={{
                currentPage: page,
                totalPages: Math.max(1, Math.ceil(rows.length / 7)),
                totalItems: rows.length,
                onPageChange: setPage,
              }}
              columns={[
                { header: am ? 'ቀን' : 'Date', accessor: (r) => formatDualDate(r.entry_date, language) },
                { header: am ? 'ምንጭ' : 'Source', accessor: (r) => r.source_type.replace(/_/g, ' ') },
                { header: am ? 'መግለጫ' : 'Description', accessor: 'description' },
                {
                  header: am ? 'መጠን' : 'Amount',
                  align: 'right',
                  accessor: (r) => <strong>{money(r.total_amount)}</strong>,
                },
                { header: '', accessor: () => <ChevronRight size={15} /> },
              ]}
            />
          )}
        </section>
      )}
      <Modal
        isOpen={!!entry}
        onClose={() => inspect(undefined)}
        title={am ? 'ግብይት' : 'Journal entry'}
        maxWidth="2xl"
      >
        {entry && (
          <div className="space-y-4 text-sm">
            <p>
              {formatDualDate(entry.entry_date, language)} · {entry.description}
            </p>
            <p className="break-all">
              {entry.source_type} · {entry.source_id || entry.id}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-right">
                <thead>
                  <tr>
                    <th className="text-left">Account</th>
                    <th>Debit</th>
                    <th>Credit</th>
                  </tr>
                </thead>
                <tbody>
                  {entry.lines.map((line) => (
                    <tr key={line.id}>
                      <td className="py-3 text-left">
                        {line.account_code} {line.account_name}
                      </td>
                      <td>{money(line.debit_amount)}</td>
                      <td>{money(line.credit_amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
