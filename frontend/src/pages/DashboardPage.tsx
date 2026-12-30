import { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { ArrowUpRight, RefreshCw, ChevronRight } from 'lucide-react';
import { approvalsApi, bankApi, fundsApi, membersApi, reportsApi, transactionsApi } from '../api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { Performance, Trend, Allocation } from '../components/FinancialCharts';
import { DataTable, Modal } from '../components/ui';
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
  }, [user?.role, viewer, cashier, member, days, revision]);
  if (user?.role === 'MEMBER') return <Navigate replace to="/member-portal" />;

  const money = (amount?: string) => (amount == null ? '—' : formatMoney(amount, { locale: language }));
  const funds = data?.funds === null ? null : data?.funds?.filter((f) => f.is_active);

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

  const profiles = {
    ADMIN: ['Cooperative overview', 'አጠቃላይ እይታ', '/approvals', 'Review inbox', 'ግምገማ', '/approvals'],
    OFFICER: ['Member operations', 'የአባላት አገልግሎት', '/members', 'Member directory', 'አባላት', '/members'],
    CASHIER: [
      'Collections desk',
      'ስብስቦች',
      '/contributions',
      'Contributions',
      'መዋጮ',
      '/bank-reconciliation',
    ],
    TREASURER: ['Treasury overview', 'የፋይናንስ እይታ', '/funds', 'Manage funds', 'ፈንዶች', '/approvals'],
    AUDITOR: ['Audit overview', 'የኦዲት እይታ', '/audit-logs', 'Audit trail', 'ኦዲት', '/reports'],
    VIEWER: ['Portfolio overview', 'አጠቃላይ እይታ', '/properties', 'Properties', 'ንብረቶች', '/members'],
  };
  const [title, titleAm, action, actionLabel, actionAm, priorityPath] = profiles[user?.role ?? 'VIEWER'];
  tasks.sort((a, b) => Number(b.to === priorityPath) - Number(a.to === priorityPath));
  const operations = (
    <section className="panel operations" aria-label={am ? 'የዕለት ሥራ' : 'Daily operations'}>
      {tasks.map((task) => (
        <Link key={task.to} to={task.to}>
          {task.name}
          <strong className={task.to === '/reports' && !data?.trial?.is_balanced ? 'warning' : ''}>
            {task.value ?? '—'}
          </strong>
          <ChevronRight size={14} />
        </Link>
      ))}
    </section>
  );
  const priority = cashier || user?.role === 'OFFICER' || user?.role === 'AUDITOR' || viewer;
  return (
    <div className={user?.role === 'TREASURER' ? 'overview treasury' : 'overview'} aria-busy={!data}>
      <div className="overview-head">
        <h1>{am ? titleAm : title}</h1>
        <div className="overview-tools">
          {!viewer && (
            <select
              aria-label="Income period"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              <option value="7">{am ? 'ያለፉት 7 ቀናት' : 'Last 7 days'}</option>
              <option value="30">{am ? 'ያለፉት 30 ቀናት' : 'Last 30 days'}</option>
              <option value="90">{am ? 'ያለፉት 90 ቀናት' : 'Last 90 days'}</option>
              <option value="0">{am ? 'ሁሉም' : 'All time'}</option>
            </select>
          )}
          <button
            aria-label={am ? 'አድስ' : 'Refresh'}
            title={am ? 'አድስ' : 'Refresh'}
            disabled={!data}
            onClick={() => refresh((n) => n + 1)}
          >
            <RefreshCw size={15} className={!data ? 'animate-spin' : ''} />
          </button>
          <Link to={action}>
            {am ? actionAm : actionLabel} <ArrowUpRight size={16} />
          </Link>
        </div>
      </div>
      {data && Object.values(data).includes(null) && (
        <p role="alert" className="text-sm text-amber-800 dark:text-amber-300">
          {am
            ? 'አንዳንድ መረጃዎች አልተገኙም።'
            : 'Some records could not load. Unavailable figures show a dash. Refresh to retry.'}
        </p>
      )}
      {priority && operations}
      {!viewer && <Performance income={data?.income} am={am} />}
      <div className={viewer ? 'portfolio-grid' : 'chart-grid'}>
        {!viewer && <Trend key={days + '-' + revision} income={data?.income} am={am} />}
        <Allocation funds={funds} am={am} />
        {viewer && (
          <section className="panel portfolio-links">
            <h2>{am ? 'ንብረቶች' : 'Assets and projects'}</h2>
            {[
              [am ? 'ንብረቶች' : 'Properties', '/properties'],
              [am ? 'የኪራይ ውሎች' : 'Leases', '/leases'],
              [am ? 'ፕሮጀክቶች' : 'Capital projects', '/projects'],
            ].map(([name, path]) => (
              <Link key={path} to={path}>
                {name}
                <ArrowUpRight size={16} />
              </Link>
            ))}
          </section>
        )}
      </div>
      {!priority && operations}
      {!viewer && (
        <section className="panel journal space-y-4">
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
            {!cashier && !viewer && <Link className="underline" to={'/executive?tab=Trace&entry='+entry.id}>Trace source and approvals ↗</Link>}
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
