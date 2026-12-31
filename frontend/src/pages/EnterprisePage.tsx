import InvoiceReader from './InvoiceReader';
import { Inquiries, Organization, Operations } from './Services';
import Onboarding from './Onboarding';
import { ReviewStages, Statements, LedgerReplay, Compare, Findings, FieldDesk, Plans, Liquidity, Questions } from './FieldDesk';
import { useState, useEffect, FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { apiGet, apiPost, getErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import './executive.css';

type CashReview = {
  sealed: boolean;
  available?: { line: string; journal: string; amount: string; description: string; number: number }[];
  status: string;
  choices: {
    line: string;
    journal: string;
    number: number;
    description: string;
  }[];
  history: {
    id: string;
    action: string;
    line: string;
    journal: string;
    lines?: string[];
    journals?: string[];
    movements?: string[];
    reviewer: string;
    time: string;
    reason: string;
  }[];
};
type Row = {
  party?: string;
  expected?: string;
  alternative?: string;
  alternative_impact?: string;
  rationale?: string;
  cap?: string;
  version?: string;
  kind: string;
  id: string;
  reference: string;
  effective: string;
  description: string;
  amount: string;
  reversed?: boolean;
  accumulated?: string;
  carrying?: string;
  retired?: boolean;
  remaining?: string;
  due?: string;
  parent?: string;
  bank?: string;
  months: number;
  residual: string;
  author: string;
  review?: { approve: boolean; entry?: string; reason: string; reviewer: string };
};
type View = {
  day: string;
  cash: string;
  headroom: string;
  payable: string;
  collectible: string;
  committed: string;
  history: Record<string, string>;
  alerts: string[];
  matches: string[];
  next_net?: string;
  tests: number;
  mae?: string;
  comparison?: Record<string, string>;
};
type Data = {
  rows: Row[];
  banks: { id: string; label: string }[];
  agenda: Row[];
  today: string;
  view: View;
  history: View[];
  ops: Record<string, string>;
  sites: {
    units: {
      id: string;
      siteId: string;
      site: string;
      unit: string;
      occupied: boolean;
      rent: string;
      area: string;
      jobs: number;
      open: number;
      inspection?: string;
      cycles?: { category: string; due: string; interval: number; tests: number; mae: number; days: number }[];
    }[];
    projects: {
      id: string;
      name: string;
      spent: string;
      budget: string;
      remaining: string;
      late: boolean;
    }[];
  };
  work: {
    people: { id: string; name: string; role: string }[];
    tasks: {
      id: string;
      mine: boolean;
      sender: string;
      recipient_name: string;
      subject: string;
      queue: string;
      due: string;
      reply?: string;
    }[];
  };
  drawer: (Record<
    'id' | 'day' | 'cashier' | 'kind' | 'reference' | 'amount' | 'expected' | 'variance',
    string
  > & { review?: CashReview })[];
};
const root = '/enterprise';
const currency = (v?: string) =>
  v == null
    ? '—'
    : Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const label = (s: string) => s.split('_').join(' ');
const kinds = [
  'Bill',
  'Invoice',
  'Asset',
  'Settlement',
  'Reversal',
  'Commitment',
  'Subscription',
  'Budget',
  'Revision',
  'Branch',
  'Department',
  'Decision',
  'Opening',
  'Retirement',
];
const links: Record<string, string[]> = {
  Retirement: ['Asset'],
  Reversal: ['Bill', 'Asset', 'Invoice', 'Settlement'],
  Settlement: ['Invoice', 'Bill', 'Asset'],
  Bill: ['Commitment', 'Budget'],
  Asset: ['Commitment', 'Budget'],
  Budget: ['Branch', 'Department'],
  Revision: ['Budget'],
  Department: ['Branch'],
  Commitment: ['Budget'],
  Subscription: ['Budget'],
};
const field = (name: string, type = 'text', title = name, value?: string) => (
  <label>
    {label(title)}
    <input
      name={name}
      type={type}
      required
      min={type === 'number' ? 0 : undefined}
      step={type === 'number' ? '0.01' : undefined}
      defaultValue={value}
    />
  </label>
);
function Stats({ items }: { items: Record<string, string> }) {
  return (
    <div className="book-stats">
      {Object.entries(items).map(([k, v]) => (
        <article className="desk-panel" key={k}>
          <small>{label(k)}</small>
          <strong>{v}</strong>
        </article>
      ))}
    </div>
  );
}
function Lines({ items, empty }: { items: string[]; empty: string }) {
  return (
    <>
      {items.length ? (
        items.map((v, i) => (
          <p className="book-item" key={i}>
            {v}
          </p>
        ))
      ) : (
        <p>{empty}</p>
      )}
    </>
  );
}
function Outlook({ v }: { v: View }) {
  const points = Object.entries(v.history).slice(-12);
  const max = Math.max(1, ...points.map(([, n]) => Math.abs(Number(n))));
  return (
    <>
      <Stats
        items={{
          'Cash · ETB': currency(v.cash),
          'Trade receivables': currency(v.collectible),
          'Trade payables': currency(v.payable),
          'Open commitments': currency(v.committed),
        }}
      />
      <div className="book-note">
        <strong>ETB {currency(v.headroom)}</strong> after recorded trade payables and commitments.
        Excludes expected collections. Check restricted funds and other obligations before spending.
      </div>
      <div className="book-spread">
        <section className="desk-panel">
          <h2>Monthly cash movement</h2>
          {points.length ? (
            <div style={{ display: 'flex', gap: 5, height: 177 }}>
              {points.map(([d, n]) => (
                <details key={d} style={{ flex: 1, minWidth: 0, position: 'relative' }}>
                  <summary
                    title={d + ' · ' + currency(n)}
                    style={{ listStyle: 'none', height: 140, position: 'relative' }}
                  >
                    <span
                      style={{
                        position: 'absolute',
                        left: 0,
                        right: 0,
                        top: '50%',
                        borderTop: '1px solid var(--quiet)',
                      }}
                    />
                    <span
                      style={{
                        position: 'absolute',
                        left: '12%',
                        right: '12%',
                        borderRadius: 4,
                        height: Math.max(1, (Math.abs(Number(n)) / max) * 66),
                        ...(Number(n) >= 0
                          ? { bottom: '50%', background: 'var(--jade)' }
                          : { top: '50%', background: 'var(--copper)' }),
                      }}
                    />
                  </summary>
                  <small
                    style={{
                      position: 'absolute',
                      top: 0,
                      right: 0,
                      background: 'var(--surface)',
                      zIndex: 1,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {currency(n)}
                  </small>
                  <span style={{ position: 'absolute', top: 145, fontSize: 11 }}>{d.slice(-2)}</span>
                </details>
              ))}
            </div>
          ) : (
            <p>Waiting for complete months of ledger activity.</p>
          )}
          <p>
            {points[0]?.[0]}{' '}
            {points.length
              ? 'through ' + points[points.length - 1][0] + ' · select a bar for its value'
              : ''}
          </p>
          <p>
            {v.next_net
              ? 'Three-month average net movement · ETB ' + currency(v.next_net)
              : 'Forecast needs three complete months after the opening month.'}
          </p>
          {v.tests > 0 && (
            <p>
              Mean absolute error · ETB {currency(v.mae)} across {v.tests} historical tests.
            </p>
          )}
          {v.comparison && (
            <p>
              Last 12 tests · seasonal error {currency(v.comparison.seasonal_error)} vs recent average
              error {currency(v.comparison.recent_error)}. Same month last year · ETB{' '}
              {currency(v.comparison.seasonal_estimate)}
              {v.comparison.neural_error && (
                <>
                  <br />
                  Experimental neural model · ETB {currency(v.comparison.neural_error)} mean error on the
                  same 12 months. Evaluation only.
                </>
              )}
            </p>
          )}
        </section>
        <section className="desk-panel">
          <h2>Review signals · {v.alerts.length}</h2>
          <Lines items={v.alerts} empty="No trade, voucher or drawer signals detected." />
          <h2>Possible bank matches</h2>
          <Lines
            items={v.matches}
            empty="No exact reference and balance matches in the latest 250 unmatched deposits."
          />
          <Link className="book-link" to="/bank-reconciliation">
            Review bank evidence ↗
          </Link>
        </section>
      </div>
    </>
  );
}

export default function EnterprisePage() {
  const { user } = useAuth();
  const role = user?.role || '';
  const staff = ['ADMIN', 'OFFICER', 'AUDITOR', 'TREASURER'].includes(role);
  const ops = ['ADMIN', 'AUDITOR'].includes(role);
  const drawer = ['CASHIER', 'TREASURER', 'AUDITOR'].includes(role);
  const tabs = [
    ...(staff
      ? [
          'Outlook',
          'Findings',
          'Register',
          'Liquidity',
          'Scenarios',
          'Sites',
          'Field work',
          'Reports',
          'Replay',
          'Setup',
        ]
      : []),
    ...(drawer ? ['Drawer'] : []),
    'Assignments',
    ...(ops ? ['Operations'] : []),
  ];
  const [tab, setTab] = useState(tabs[0]);
  const [data, setData] = useState<Data>();
  const [err, error] = useState('');
  const [notice, say] = useState('');
  const [busy, save] = useState(false);
  const [version, reload] = useState(0);
  const [kind, choose] = useState('Bill');
  const [filter, search] = useState('');
  const [cashDay, setCashDay] = useState('');
  const [past, replay] = useState(0);
  const [scenario, result] = useState<Record<string, string>>();
  const [draft, fill] = useState({ reference: '', amount: '' });
  useEffect(() => {
    const c = new AbortController();
    const get = <T,>(path: string) => apiGet<T>(root + path, { signal: c.signal });
    Promise.all([
      staff ? get<Data>('') : undefined,
      staff ? get<View>('/outlook') : undefined,
      staff ? get<View[]>('/history') : [],
      staff ? get<Data['sites']>('/sites') : undefined,
      ops ? get<Data['ops']>('/operations') : {},
      drawer ? get<Data['drawer']>(cashDay ? '/drawer?day=' + cashDay : '/drawer') : [],
      get<Data['work']>('/work'),
    ])
      .then(([register, view, history, sites, ops, drawer, work]) => {
        if (!c.signal.aborted)
          setData({
            ...register,
            view,
            history,
            sites,
            ops,
            drawer,
            work,
          } as Data);
      })
      .catch((e) => {
        if (!c.signal.aborted) error(getErrorMessage(e));
      });
    return () => c.abort();
  }, [version, role, staff, drawer, ops, cashDay]);
  async function post(path: string, body: unknown) {
    save(true);
    error('');
    say('');
    try {
      if (path === '/stress') {
        result(await apiPost<Record<string, string>>(root + path, body));
        return;
      }
      await apiPost(root + path, body);
      say('Recorded successfully.');
      reload((x) => x + 1);
      fill({ amount: '', reference: '' });
      result(undefined);
    } catch (e) {
      error(getErrorMessage(e));
    } finally {
      save(false);
    }
  }
  const form =
    (path: string, extra: object = {}) =>
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const values: Record<string, string> = {};
      new FormData(e.currentTarget).forEach((v, k) => {
        if (v) values[k] = String(v);
      });
      if (path === '' && kind === 'Revision') {
        values.version = data?.rows.find(x => x.id === values.parent)?.version ?? '';
      }
      void post(path, { ...values, ...extra });
    };
  const button = (text: string) => (
    <div className="book-tools">
      <button disabled={busy} aria-pressed="true">
        {text}
      </button>
    </div>
  );
  const parent = (r: Row) => data?.rows.find((x) => x.id === r.parent);
  const send = ['ADMIN', 'OFFICER'].includes(role);
  return (
    <main className="board-book">
      <header className="board-title">
        <div>
          <small>
            {role} / {data?.today || 'WORKSPACE'}
          </small>
          <h1>Enterprise desk</h1>
        </div>
        <div className="book-tools">
          <button
            onClick={() => {
              error('');
              say('');
              reload((x) => x + 1);
              result(undefined);
            }}
          >
            Refresh
          </button>
        </div>
      </header>
      <nav className="book-tools book-nav">
        {tabs.map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => {
              setTab(t);
              say('');
              if (data) error('');
            }}
          >
            {t}
          </button>
        ))}
      </nav>
      {err && (
        <div className="book-note" role="alert">
          {err}
        </div>
      )}
      {notice && (
        <div role="status" className="book-note">
          {notice}
        </div>
      )}
      {!data && !err && <p>Loading workspace…</p>}
      {data && (
        <>
          {tab === 'Findings' && <Findings auditor={role === 'AUDITOR'} />}
          {tab === 'Setup' && <ReviewStages role={role} />}
          {tab === 'Setup' && <Organization role={role} />}
          {tab === 'Setup' && send && <Inquiries />}
          {tab === 'Setup' && <Onboarding role={role} banks={data.banks} />}
          {tab === 'Outlook' && <Outlook v={data.view} />}
          {tab === 'Replay' && (
            <>
              <LedgerReplay today={data.today} />
              <div className="book-tools">
                <label>
                  Daily observation{' '}
                  <select value={past} onChange={(e) => replay(Number(e.target.value))}>
                    {data.history.map((x, i) => (
                      <option key={x.day} value={i}>
                        {x.day}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {data.history[past] ? (
                <Outlook v={data.history[past]} />
              ) : (
                <p>Waiting for the first daily archive.</p>
              )}
            </>
          )}
          {tab === 'Register' && (
            <>
              <Statements key={version}/>
              {role === 'OFFICER' && (
                <section className="desk-panel">
                  <h2>Submit for independent review</h2>
                  {['Bill', 'Invoice', 'Asset'].includes(kind) && (
                    <InvoiceReader
                      key={version}
                      fill={fill}
                      refs={data.rows
                        .filter((x) => !x.review || x.review.approve)
                        .map((x) => x.reference.toUpperCase())}
                    />
                  )}
                  <form onSubmit={form('', { kind })} key={version}>
                    <div className="book-fields">
                      <label>
                        Record
                        <select
                          value={kind}
                          onChange={(e) => {
                            choose(e.target.value);
                            fill({ reference: '', amount: '' });
                          }}
                        >
                          {kinds.map((k) => (
                            <option key={k}>{k}</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Reference
                        <input
                          required
                          value={draft.reference}
                          maxLength={60}
                          onChange={(e) => fill({ ...draft, reference: e.target.value })}
                        />
                        <input type="hidden" name="reference" value={draft.reference} />
                      </label>
                      {field('description')}
                      {['Subscription','Bill','Invoice','Asset'].includes(kind) && <label>
                        {kind === 'Invoice' ? 'Customer' : 'Supplier'} code and name
                        <input name="party" minLength={2} maxLength={100} list="trading-parties"/>
                        <datalist id="trading-parties">{Array.from(new Set(data.rows.map(r=>r.party).filter(Boolean))).map(p=><option key={p} value={p}/>)}</datalist>
                      </label>}
                      {kind === 'Decision' && <>
                        <label>Expected net impact · ETB<input required type="number" name="expected" step=".01"/></label>
                        <label>Alternative considered<input required name="alternative" minLength={3} maxLength={180}/></label>
                        <label>Alternative net impact · ETB<input required type="number" name="alternative_impact" step=".01"/></label>
                        <label>Reason for choice<input required name="rationale" minLength={5} maxLength={300}/></label>
                      </>}
                      {field('effective', 'date', 'Effective', data.today)}
                      {!['Branch', 'Department', 'Decision'].includes(kind) && (
                        <label>
                          {kind === 'Revision' ? 'Replacement ceiling · ETB' : 'Amount · ETB'}
                          <input
                            name="amount"
                            required
                            type="number"
                            min={kind === 'Revision' ? "0" : ".01"}
                            step=".01"
                            value={draft.amount}
                            onChange={(e) => fill({ ...draft, amount: e.target.value })}
                          />
                        </label>
                      )}
                      {['Bill', 'Invoice', 'Asset', 'Budget', 'Decision'].includes(kind) &&
                        field('due', 'date', 'Due or end date')}
                      {links[kind] && (
                        <label>
                          Source
                          <select
                            name="parent"
                            key={kind}
                            required={['Revision', 'Settlement', 'Department', 'Reversal', 'Retirement'].includes(kind)}
                          >
                            <option value="">Select source</option>
                            {data.rows
                              .filter(
                                (x) => !x.reversed && !(kind === 'Retirement' && x.retired) && x.review?.approve && links[kind].includes(x.kind),
                              )
                              .map((x) => (
                                <option key={x.id} value={x.id}>
                                  {x.reference} · {x.description} {x.cap && ' · Ceiling ' + currency(x.cap)} {x.remaining && ' · Available ' + currency(x.remaining)}
                                </option>
                              ))}
                          </select>
                        </label>
                      )}
                      {['Opening', 'Settlement'].includes(kind) && (
                        <label>
                          Bank
                          <select name="bank" required>
                            <option value="">Select bank</option>
                            {data.banks.map((x) => (
                              <option key={x.id} value={x.id}>
                                {x.label}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      {['Asset', 'Subscription'].includes(kind) &&
                        field('months', 'number', 'Months', '12')}
                      {kind === 'Retirement' && field('residual','number','Accumulated depreciation · ETB','0')}
                      {kind === 'Asset' && field('residual', 'number', 'Residual value', '0')}
                    </div>
                    <p>
                      Trade records are outside fund allocations. Subscriptions produce monthly bill
                      drafts. Opening cash requires empty books.
                    </p>
                    {kind === 'Retirement' && <p>For scrapped equipment without sale proceeds, enter original cost and accumulated depreciation. The remaining book value becomes a loss. Unpaid bills remain due.</p>}
                    {button('Submit')}
                  </form>
                </section>
              )}
              {data.agenda.length > 0 && (
                <section className="desk-panel">
                  <h2>Due for review</h2>
                  {data.agenda.map((x) => (
                    <div key={x.reference} className="book-tools">
                      {x.effective} · {x.kind} · {x.description} · {currency(x.amount)}{' '}
                      {role === 'OFFICER' && (
                        <button disabled={busy} onClick={() => post('', { ...x, due: x.effective })}>
                          Submit installment
                        </button>
                      )}
                    </div>
                  ))}
                </section>
              )}
              <section className="desk-panel">
                <div className="board-title">
                  <h2>Control register · {data.rows.length}</h2>
                  <input
                    type="search"
                    placeholder="Search records"
                    aria-label="Search records"
                    value={filter}
                    onChange={(e) => search(e.target.value)}
                  />
                </div>
                {!data.rows.length && (
                  <p>No proposals yet. Officers can submit records for treasury review.</p>
                )}
                {data.rows
                  .filter((x) =>
                    [
                      x.reference,
                      x.kind,
                      x.description,
                      x.review ? (x.review.approve ? 'approved' : 'rejected') : 'pending',
                    ]
                      .join(' ')
                      .toLowerCase()
                      .includes(filter.toLowerCase()),
                  )
                  .map((x) => (
                    <details key={x.id}>
                      <summary>
                        {x.reversed
                          ? 'Reversed'
                          : x.review
                            ? x.review.approve
                              ? 'Approved'
                              : 'Rejected'
                            : 'Pending'}{' '}
                        · {x.kind} {x.reference} · {x.description} · ETB {currency(x.amount)}
                      </summary>
                      <p>
                        {parent(x)?.reference} → {x.reference}{' '}
                        {data.rows.filter((y) => y.parent === x.id).map((y) => ' → ' + y.reference)}{' '}
                      </p>
                      <p>
                        Effective {x.effective} {x.due && ' · Due ' + x.due}{' '}
                        {x.remaining && ' · Remaining ' + currency(x.remaining)}{' '}
                        {x.bank &&
                          ' · Bank ' + (data.banks.find((b) => b.id === x.bank)?.label || x.bank)}
                      </p>
                      {['Subscription', 'Asset'].includes(x.kind) && (
                        <p>
                          {x.months} months · Residual {currency(x.residual)}
                        </p>
                      )}
                      {x.party && <p>Trading party · {x.party}</p>}
                      {x.expected != null && <p>Expected ETB {currency(x.expected)} · Alternative {x.alternative} · ETB {currency(x.alternative_impact)} · {x.rationale}</p>}
                      {x.cap != null && <p>Current ceiling ETB {currency(x.cap)} · Original ETB {currency(x.amount)}</p>}
                      {x.kind === 'Revision' && <p>Proposed ceiling ETB {currency(x.amount)} · Prior ceiling ETB {currency(data.rows.find(r => r.id === x.version)?.amount ?? '0')}</p>}
                      {x.carrying != null && <p>{x.retired ? 'Retired' : 'In service'} · Depreciated ETB {currency(x.accumulated)} · Book value ETB {currency(x.carrying)}</p>}
                      {x.kind === 'Retirement' && <p>Accumulated depreciation ETB {currency(x.residual)} · No proceeds</p>}
                      <p>Submitted by {x.author}</p>
                      {x.review ? (
                        <>
                          <p>
                            {x.review.reason} · {x.review.reviewer}
                          </p>
                          {x.review.entry && (
                            <Link
                              className="book-link"
                              to={'/executive?tab=Trace&entry=' + x.review.entry}
                            >
                              Trace journal ↗
                            </Link>
                          )}
                        </>
                      ) : (
                        role === 'TREASURER' && (
                          <form className="book-tools" onSubmit={form('/review/' + x.id)}>
                            <input
                              required
                              name="reason"
                              placeholder="Evidence and reason"
                              minLength={3}
                            />
                            <select name="approve" required defaultValue="">
                              <option value="">Decision</option>
                              <option value="false">Reject</option>
                              <option value="true">Approve and apply</option>
                            </select>
                            <button disabled={busy}>Record decision</button>
                          </form>
                        )
                      )}
                    </details>
                  ))}
              </section>
            </>
          )}

          {tab === 'Scenarios' && (
            <>
              <Compare />
              <section className="desk-panel">
                <h2>Collection stress test</h2>
                <p>
                  Start with ETB {currency(data.view.headroom)} after commitments and payables. Each open
                  trade invoice is independently collected in full or delayed. These 1,000 repeatable
                  trials use your assumptions.
                </p>
                <form onSubmit={form('/stress')} onChange={() => result(undefined)}>
                  <div className="book-fields">
                    <label>
                      Collection chance · %
                      <input type="number" name="chance" required min={0} max={100} defaultValue={80} />
                    </label>
                    {field('extra', 'number', 'Additional spending · ETB', '0')}
                  </div>
                  {button('Run scenarios')}
                </form>
              </section>
              {scenario && (
                <Stats
                  items={{
                    '5th percentile': currency(scenario.low),
                    'Median · ETB': currency(scenario.middle),
                    '95th percentile': currency(scenario.high),
                    'Below zero': scenario.negative + '%',
                  }}
                />
              )}
            </>
          )}
          {tab === 'Liquidity' && <Liquidity />}
          {tab === 'Reports' && <Questions />}
          {tab === 'Field work' && <FieldDesk role={role} />}
          {tab === 'Sites' && (
            <>
              <section className="desk-panel">
                <Plans sites={data.sites} edit={send} />
                <h2>Service outlook</h2>
                <p>Next service by category, using up to 12 recent intervals. Requires four distinct completion dates and no open job in that category. Error measures earlier estimates against subsequent jobs.</p>
                <div className="book-scroll"><table>
                  <thead><tr><th>Site / unit</th><th>Category</th><th>Typical interval</th><th>Estimated date</th><th>Mean absolute error</th></tr></thead>
                  <tbody>
                    {data.sites.units.flatMap(u => (u.cycles ?? []).map(c => ({...c, site:u.site, unit:u.unit, id:u.id}))).sort((a,b) => a.days-b.days).map(c =>
                      <tr key={c.id + c.category}><td>{c.site} / {c.unit}</td><td>{c.category}</td><td>{c.interval} days</td><td>{c.due}{c.days <= 0 && ' · Review'}</td><td>{c.mae} days · {c.tests} checks</td></tr>)}
                  </tbody>
                </table></div>
                {!data.sites.units.some(u => u.cycles?.length) && <p>No eligible service history yet.</p>}
                <h2>Unit directory</h2>
                <p>
                  Select a unit for rent and service history. Inspection dates use typical intervals
                  between completed jobs across all categories.
                </p>
                <div className="book-fields">
                  {data.sites.units.map((x, i) => (
                    <details className="book-note" key={i}>
                      <summary>
                        {x.site} · {x.unit}
                        <small>
                          {x.occupied ? 'Occupied' : 'Vacant'} · {x.open} open jobs
                        </small>
                      </summary>
                      ETB {currency(x.rent)} / month · {x.area} m²
                      <p>
                        {x.jobs} jobs · Suggested inspection {x.inspection || 'awaiting repeat history'}
                      </p>
                    </details>
                  ))}
                </div>
                {!data.sites.units.length && <Link to="/properties">Open properties ↗</Link>}
              </section>
              <section className="desk-panel">
                <h2>Construction budgets</h2>
                {data.sites.projects.map((x, i) => (
                  <div key={i} className="book-item">
                    {x.name} {x.late ? ' · Past target date' : ''}
                    <p>
                      ETB {currency(x.spent)} of {currency(x.budget)} · {currency(x.remaining)} remaining
                    </p>
                    {Number(x.budget) > 0 && (
                      <progress
                        aria-label={x.name}
                        style={{ width: '100%', accentColor: 'var(--jade)' }}
                        max={Number(x.budget)}
                        value={Number(x.spent)}
                      />
                    )}
                  </div>
                ))}
                {!data.sites.projects.length && <Link to="/projects">Open projects ↗</Link>}
              </section>
            </>
          )}
          {tab === 'Operations' && (
            <>
              <Operations />
              <Stats items={data.ops} />
              <p>Latest record dates and data quality checks. MFA counts include all active accounts.</p>
            </>
          )}
          {tab === 'Drawer' && (
            <section className="desk-panel">
              <h2>Daily cash count</h2>
              <p>
                Start with the opening float. Record each physical movement using a unique
                reference. Count closes today’s drawer. Entries here do not post journals.
              </p>
              <div className="book-tools">
                <label>
                  Business day{' '}
                  <input
                    type="date"
                    value={cashDay}
                    onChange={(e) => {
                      setCashDay(e.target.value);
                      setData(undefined);
                    }}
                  />
                </label>
                <button
                  type="button"
                  aria-pressed={!cashDay}
                  onClick={() => {
                    setCashDay('');
                    if (cashDay) setData(undefined);
                  }}
                >
                  Today
                </button>
              </div>
              {role === 'TREASURER' && (
                <p>
                  After counting, compare each receipt or payment with the original evidence. Only
                  unused cash lines with the same date, direction and amount appear. Bank-tagged
                  lines and your own postings are excluded.
                </p>
              )}
              {role !== 'CASHIER' && data.drawer.length > 0 && (
                <Stats items={{
                  'Awaiting count': String(data.drawer.filter(x => x.review?.status === 'Awaiting count').length),
                  'Unmatched movements': String(data.drawer.filter(x => x.review?.status === 'Unmatched').length),
                  'Reversed postings': String(data.drawer.filter(x => x.review?.status === 'Reversed').length),
                  'Count variances': String(data.drawer.filter(x => x.kind === 'Count' && Number(x.variance) !== 0).length),
                }} />
              )}
              {role === 'CASHIER' && !cashDay && (
                <form key={version} onSubmit={form('/drawer')}>
                  <div className="book-fields">
                    <label>
                      Activity
                      <select name="kind">
                        {['Float', 'Received', 'Paid', 'Count'].map((k) => (
                          <option key={k}>{k}</option>
                        ))}
                      </select>
                    </label>
                    {field('reference')}
                    {field('amount', 'number', 'Amount · ETB')}
                  </div>
                  {button('Record cash')}
                </form>
              )}
              {role === 'TREASURER' && data.drawer.some(x => x.review?.status === 'Unmatched') && (
                <details className="book-note">
                  <summary>Split or group cash movements</summary>
                  <p>Choose movements for one cashier and direction, then select the corresponding cash lines. Releasing any part releases the entire group.</p>
                  <form key={version} onSubmit={e => {
                    e.preventDefault();
                    const f = new FormData(e.currentTarget);
                    const ids = f.getAll('movement').map(String);
                    const lines = f.getAll('line').map(String);
                    if (!ids.length || !lines.length) return error('Select movements and journal lines.');
                    const previous = (id: string) => data.drawer.find(x => x.id === id)?.review?.history.slice(-1)[0]?.id ?? null;
                    void post('/drawer/' + ids[0] + '/review', {
                      action: 'match', line: lines[0], additional_lines: lines.slice(1),
                      previous: previous(ids[0]), reason: f.get('reason'),
                      additional_movements: Object.fromEntries(ids.slice(1).map(id => [id, previous(id)])),
                    });
                  }}>
                    <fieldset><legend>Drawer movements</legend>
                      {data.drawer.filter(x => x.review?.status === 'Unmatched').map(x =>
                        <div key={x.id}><label><input type="checkbox" name="movement" value={x.id}/> {x.cashier.slice(0,8)} · {x.reference} · {x.kind} · ETB {currency(x.amount)}</label></div>)}
                    </fieldset>
                    <fieldset><legend>Available journal lines</legend>
                      {data.drawer.flatMap(x => x.review?.available ?? []).map(c =>
                        <div key={c.line}><label><input type="checkbox" name="line" value={c.line}/> {c.description} · {c.journal} #{c.number} · ETB {currency(c.amount)}</label></div>)}
                    </fieldset>
                    <label>Group evidence <input name="reason" required minLength={5} maxLength={300}/></label>
                    {button('Match group')}
                  </form>
                </details>
              )}
              <div className="book-scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        'Day',
                        'Cashier',
                        'Type',
                        'Reference',
                        'Amount',
                        'Expected',
                        'Variance',
                        ...(role === 'CASHIER' ? [] : ['Journal review']),
                      ].map((k) => (
                        <th key={k}>{k}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {!data.drawer.length && (
                      <tr>
                        <td colSpan={role === 'CASHIER' ? 7 : 8}>
                          No drawer activity for this day.
                        </td>
                      </tr>
                    )}
                    {data.drawer.map((x) => {
                      const review = x.review;
                      const last = review?.history[review.history.length - 1];
                      const release = last?.action === 'match';
                      return (
                        <tr key={x.id}>
                          <td>{x.day}</td>
                          <td title={x.cashier}>{x.cashier.slice(0, 8)}</td>
                          <td>{x.kind}</td>
                          <td>{x.reference}</td>
                          <td>{currency(x.amount)}</td>
                          <td>{currency(x.expected)}</td>
                          <td>{currency(x.variance)}</td>
                          {role !== 'CASHIER' && (
                            <td>
                              {review ? (
                                <div className="min-w-60 max-w-sm whitespace-normal">
                                  <strong>{review.status}{review.sealed ? ' · Period closed' : ''}</strong>
                                  {last && (
                                    <details>
                                      <summary>Review history ({review.history.length})</summary>
                                      {review.history.map((h) => (
                                        <p key={h.id} className="break-words">
                                          {h.action} · {h.time} · {h.reason}
                                          <br />
                                          Journals {(h.journals ?? [h.journal]).join(', ')}
                                          <br />
                                          Lines {(h.lines ?? [h.line]).join(', ')}<br/>Movements {(h.movements ?? [x.id]).join(', ')}
                                          <br />
                                          Reviewer {h.reviewer}
                                        </p>
                                      ))}
                                    </details>
                                  )}
                                  {role === 'TREASURER' &&
                                    !review.sealed && (release || review.choices.length > 0) && (
                                      <form
                                        key={version}
                                        onSubmit={form('/drawer/' + x.id + '/review', {
                                          action: release ? 'release' : 'match',
                                          previous: last?.id,
                                        })}
                                      >
                                        <div className="book-fields">
                                          {release ? (
                                            <input name="line" type="hidden" value={last.line} />
                                          ) : (
                                            <label>
                                              Cash line for {x.reference}
                                              <select name="line" required defaultValue="">
                                                <option value="" disabled>
                                                  Select a posting
                                                </option>
                                                {review.choices.map((c) => (
                                                  <option key={c.line} value={c.line}>
                                                    {c.description} · {c.journal} #{c.number}
                                                  </option>
                                                ))}
                                              </select>
                                            </label>
                                          )}
                                          <label>
                                            {release ? 'Correction reason' : 'Evidence reference'}
                                            <input
                                              name="reason"
                                              required
                                              minLength={5}
                                              maxLength={300}
                                            />
                                          </label>
                                        </div>
                                        {button(release ? (last.movements?.length ?? 1) > 1 ? 'Release group' : 'Release match' : 'Match cash line')}
                                      </form>
                                    )}
                                </div>
                              ) : (
                                '—'
                              )}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {tab === 'Assignments' && (
            <>
              {send && (
                <section className="desk-panel">
                  <h2>Request an update</h2>
                  <p>
                    Use a brief task description. Avoid including personal or financial details.
                    Administrators and officers can read replies.
                  </p>
                  <form onSubmit={form('/work')} key={version}>
                    <div className="book-fields">
                      <label>
                        Queue
                        <select name="queue">
                          {[
                            'Maintenance',
                            'Lease',
                            'Contract',
                            'Membership',
                            'Onboarding',
                            'Audit follow-up',
                            ...(role === 'ADMIN' ? ['Access review'] : []),
                          ].map((v) => (
                            <option key={v}>{v}</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Recipient
                        <select name="recipient" required>
                          <option value="">Select account</option>
                          {data.work.people.map((x) => (
                            <option key={x.id} value={x.id}>
                              {x.name} · {x.role}
                            </option>
                          ))}
                        </select>
                      </label>
                      {field('subject')}
                      {field('due', 'date')}
                    </div>
                    {button('Assign')}
                  </form>
                </section>
              )}
              <section className="desk-panel">
                <h2>Work requests</h2>
                {!data.work.tasks.length && <p>No requests yet.</p>}
                {data.work.tasks.map((x) => (
                  <article className="book-item" key={x.id}>
                    <small>
                      {x.queue} · Due {x.due} · {x.sender} → {x.recipient_name}
                    </small>
                    <p>{x.subject}</p>
                    {x.reply ? (
                      <strong>{x.reply}</strong>
                    ) : x.mine ? (
                      <form onSubmit={form('/work/' + x.id)} className="book-tools">
                        <input name="text" aria-label="Reply" required minLength={3} maxLength={400} />
                        <button disabled={busy}>Send reply</button>
                      </form>
                    ) : (
                      'Waiting for response'
                    )}
                  </article>
                ))}
              </section>
            </>
          )}
        </>
      )}
    </main>
  );
}
