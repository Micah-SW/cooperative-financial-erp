import { useState, useEffect, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Printer,
  ArrowUpRight,
  ShieldCheck,
  Landmark,
  ArrowLeftRight,
  ChartNoAxesCombined,
} from 'lucide-react';
import { apiGet, apiPost, getErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { ReviewInbox } from '../components/ReviewInbox';
import { settlementsApi } from '../api/settlements';
import { bankApi } from '../api/bank';
import type { SettlementResponse, BankAccountResponse } from '../types';
import './executive.css';

type Rows = (string | number)[][];
type Policy = Record<string, string | number | boolean | Record<string, string>>;
type State = {
  version: string;
  rules: Policy;
  today: string;
  closed: string | null;
  archive: { key: string; id: string; at: string }[];
  pending: { id: string; mine: boolean; author: string; kind: string; detail: Policy }[];
};
type Report = {
  name: string;
  start: string;
  end: string;
  collected: string;
  narrative?: string;
  summary: Record<string, string>;
  balanced: boolean;
  exceptions: number;
  unmatched: number;
  statements: Record<string, Rows>;
  cash_sources?: Rows;
  movements?: Rows;
  funds: Rows;
  projects: Rows;
  operations: Rows;
  decisions: Rows;
  signed?: string;
  evidence?: Rows;
};
type Trace = {
  network?: Network;
  id: string;
  title: string;
  source: string;
  posted: string;
  author: string;
  reference: string;
  lines: Rows;
  documents: { id: string; name: string }[];
  history: Rows;
  evidence: Rows;
  approvals: Rows;
  related: string[];
  connections?: { id: string; label: string }[];
};
type Entry = { id: string; title: string; source: string; date: string };
const root = '/executive';
function useRead<T>(url: string) {
  const [result, set] = useState<{ url: string; data?: T; error?: string }>();
  useEffect(() => {
    const c = new AbortController();
    if (url)
      apiGet<T>(root + url, { signal: c.signal })
        .then((data) => set({ url, data }))
        .catch((e) => {
          if (!c.signal.aborted) set({ url, error: getErrorMessage(e) });
        });
    return () => c.abort();
  }, [url]);
  return result?.url === url ? result : { data: undefined, error: undefined };
}
function grid(title: string, heading: string, rows: Rows, drill?: (code: string, row: string) => void) {
  return (
    <section className="desk-panel" key={title}>
      <h2>{title}</h2>
      {!rows.length ? (
        <p>No linked records</p>
      ) : (
        <div className="book-scroll">
          <table>
            <thead>
              <tr>
                {heading.split('|').map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i}>
                  {row.map((v, j) => (
                    <td key={j}>
                      {!j && drill && v ? (
                        <button className="book-link" onClick={() => drill(String(v), String(row[1]))}>
                          {v}
                          <ArrowUpRight size={13} />
                        </button>
                      ) : (
                        v
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
function FileButton({ url, name, label }: { url: string; name: string; label: string }) {
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState('');
  async function save() {
    setBusy(true);
    fail('');
    try {
      const file = await apiGet<Blob>(url, { responseType: 'blob' });
      const anchor = document.createElement('a');
      anchor.href = URL.createObjectURL(file);
      anchor.download = name;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(anchor.href), 1500);
    } catch {
      fail('Download unavailable. Check access, period size and supporting files.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button disabled={busy} onClick={save}>
        {busy ? 'Preparing…' : label}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
function Board({ state }: { state: State }) {
  const { user } = useAuth();
  const [, setSearch] = useSearchParams();
  const [archive, choose] = useState('');
  const [period, setPeriod] = useState({ start: state.today.slice(0, 8) + '01', end: state.today });
  const { data: b, error } = useRead<Report>(
    archive ? '/archive/' + archive : '/report?' + new URLSearchParams(period),
  );
  const icons = [Landmark, ArrowLeftRight, ChartNoAxesCombined, ShieldCheck];
  return (
    <>
      <div className="book-tools">
        <select aria-label="Board archive" value={archive} onChange={(e) => choose(e.target.value)}>
          <option value="">Live report</option>
          {state.archive.map((a) => (
            <option key={a.id} value={a.id}>
              {a.key}
            </option>
          ))}
        </select>
        {!archive && (
          <form
            key={state.today}
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              setPeriod({ start: String(f.get('start')), end: String(f.get('end')) });
            }}
          >
            <input
              aria-label="Start"
              name="start"
              type="date"
              required
              max={state.today}
              defaultValue={period.start}
            />
            <input
              aria-label="End"
              name="end"
              type="date"
              required
              max={state.today}
              defaultValue={period.end}
            />
            <button>Apply dates</button>
          </form>
        )}
        {b && !archive && ['TREASURER', 'AUDITOR'].includes(user?.role || '') && (
          <FileButton
            url={root + '/audit-pack?' + new URLSearchParams(period)}
            name={'Audit-' + b.start + '-' + b.end + '.zip'}
            label="Audit ZIP"
          />
        )}
        <button disabled={!b} onClick={() => window.print()}>
          <Printer size={16} /> Print / PDF
        </button>
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : !b ? (
        <p>Reading journals…</p>
      ) : (
        <>
          <div className="board-title">
            <div>
              <small>
                {b.signed
                  ? 'CLOSED · ' + b.signed
                  : archive
                    ? 'ARCHIVED · MANAGEMENT REPORT'
                    : 'LIVE · MANAGEMENT REPORT'}
              </small>
              <h2>{b.name}</h2>
            </div>
            <strong>
              {b.start} — {b.end} · ETB
            </strong>
          </div>
          <div className="book-stats">
            {Object.entries(b.summary).map(([name, value], i) => {
              const Icon = icons[i];
              return (
                <article className="desk-panel" key={name}>
                  <small>
                    <Icon size={16} />
                    {name}
                  </small>
                  <strong>{value}</strong>
                </article>
              );
            })}
          </div>
          <div className="book-note">
            {b.narrative && <p>{b.narrative}</p>}
            <strong>
              {b.balanced ? 'Balance sheet in balance' : 'Balance sheet difference'}
            </strong> · {b.exceptions} register discrepancies · {b.unmatched} unresolved bank lines
            <Link to="?tab=Exceptions"> Review exceptions ↗</Link>
          </div>
          <div className="book-spread">
            {Object.entries(b.statements).map(([name, rows]) =>
              grid(
                name,
                'Code|Account|Class|ETB',
                rows,
                archive
                  ? undefined
                  : (code, row) =>
                      setSearch({
                        tab: 'Trace',
                        account: code,
                        start:
                          name === 'Balance sheet' || ['Opening', 'Closing'].includes(row)
                            ? ''
                            : b.start,
                        end:
                          row === 'Opening'
                            ? new Date(Date.parse(b.start) - 86400000).toISOString().slice(0, 10)
                            : b.end,
                      }),
              ),
            )}
          </div>
          {b.cash_sources &&
            grid('Cash by transaction type', 'Source|Received|Paid|Change', b.cash_sources)}
          {b.movements &&
            grid(
              'Fund utilization · period',
              'Allocation|Credits|Debits|Net transfers|Net change',
              b.movements,
            )}
          <p>
            Fund movements include reversals and contractor retention. Transfers reallocate funds without
            moving cash.
          </p>
          <div className="board-title">
            <h2>Operations at collection</h2>
            <span>{new Date(b.collected).toLocaleString()}</span>
          </div>
          <p>
            These balances reflect the collection time, including activity after the reporting period.
            Vacant rent is the monthly asking amount.
          </p>
          {grid('Register reconciliation', 'Name|Ledger|Register|Difference|Check', b.funds)}
          {grid('Construction', 'Project|Budget|Ledger|Register|Available|Check', b.projects)}
          <div className="book-spread">
            {grid('Operations and exposure', 'Measure|Count|ETB', b.operations)}
            {grid('Latest resolutions', 'Motion|Status', b.decisions)}
          </div>
          {b.evidence && grid('Signed review', 'Check|Reviewer ID|Evidence', b.evidence)}
        </>
      )}
    </>
  );
}
function Journal({ state }: { state: State }) {
  const [params, set] = useSearchParams();
  const id = params.get('entry');
  const offset = Number(params.get('offset')) || 0;
  const query = new URLSearchParams({
    end: params.get('end') || state.today,
    offset: String(offset),
    account: params.get('account') || '',
  });
  if (params.get('start')) query.set('start', params.get('start')!);
  const list = useRead<Entry[]>(id ? '' : '/entries?' + query);
  const { data: t, error } = useRead<Trace>(id ? '/trace/' + encodeURIComponent(id) : '');
  function update(key: string, value: string) {
    const p = new URLSearchParams(params);
    p.set(key, value);
    set(p);
  }
  return (
    <>
      <div className="book-tools">
        <button onClick={() => set({ tab: 'Trace' })}>All journals</button>
        {id && <button onClick={() => update('entry', '')}>Back to list</button>}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            update('entry', String(new FormData(e.currentTarget).get('id')).trim());
          }}
        >
          <input name="id" aria-label="Journal ID" placeholder="Journal ID" required />
          <button>Trace</button>
        </form>
      </div>
      {(error || list.error) && <p role="alert">{error || list.error}</p>}
      {list.data && (
        <section className="desk-panel">
          <h2>
            {query.get('account') ? 'Account ' + query.get('account') : 'Journal register'} ·{' '}
            {query.get('start') || 'Opening'} — {query.get('end')}
          </h2>
          {list.data.length === 0 && <p>No posted entries</p>}
          {list.data.map((r) => (
            <button key={r.id} className="book-item" onClick={() => update('entry', r.id)}>
              <small>
                {r.date} · {r.source}
              </small>
              {r.title}
            </button>
          ))}
          <div className="book-tools">
            <button disabled={!offset} onClick={() => update('offset', String(offset - 50))}>
              Previous
            </button>
            <button
              disabled={list.data.length < 50}
              onClick={() => update('offset', String(offset + 50))}
            >
              Next
            </button>
          </div>
        </section>
      )}
      {t && (
        <>
          <section className="desk-panel">
            <small>
              {t.source} · {t.reference || 'No source ID'}
            </small>
            <h2>{t.title}</h2>
            <p>
              {t.author} · {t.posted} · {t.id}
            </p>
            <div className="trace-flow">
              <div>
                {t.evidence.map((row, i) => (
                  <p key={i}>
                    {row[0]} · {row[1]}
                  </p>
                ))}
              </div>
              <span aria-hidden="true">→</span>
              <div>
                <strong>{t.source}</strong>
                <small>{t.approvals.length} approval records</small>
              </div>
              <span aria-hidden="true">→</span>
              <div>
                {t.lines.map((row, i) => (
                  <p key={i}>
                    {row[0]} · {row[1]}
                  </p>
                ))}
              </div>
            </div>
            {t.network?.nodes.length ? <TradeNetwork key={t.id} graph={t.network} jump={entry => update('entry', entry)} /> : t.connections?.map((c) => (
              <button key={c.id} className="book-link" onClick={() => update('entry', c.id)}>
                {c.label} ↗
              </button>
            ))}
            {t.related.map((r) => (
              <button className="book-link" key={r} onClick={() => update('entry', r)}>
                Reversal pair · {r}
              </button>
            ))}
          </section>
          {grid('Journal lines', 'Code|Account|Debit|Credit|Dimension', t.lines)}
          {grid('Source records', 'Type|Reference|Current state', t.evidence)}
          <div className="book-tools">
            {t.documents.length ? (
              t.documents.map((doc) => (
                <FileButton
                  key={doc.id}
                  url={'/vault/' + doc.id + '/download'}
                  label={doc.name}
                  name={doc.id + '.bin'}
                />
              ))
            ) : (
              <p>No accessible agreement linked.</p>
            )}
          </div>
          {grid('Approval register', 'Type|Amount|Status|First signer|Second signer', t.approvals)}
          {grid('Audit history', 'Sequence|Recorded|Actor|Record|Action', t.history)}
        </>
      )}
    </>
  );
}
const assumptions = {
  year: 2026,
  months: 12,
  members: 60,
  collection_percent: 95,
  occupied_units: 5,
  rent_per_unit: 4500,
  monthly_cost: 12000,
  opening_capital: 150000,
  construction: 75000,
  overrun_percent: 0,
  collection_delay_days: 0,
};
const headings = {
  weekly: 'Week|From|Through|Due receipts collected|Payments|Closing cash',
  monthly: 'Month|Paid|Dues|Rent|Cost|Build|Missed to date|Result|Cash|Less refundable',
  ledger: 'Date|Reference|Account|Debit|Credit',
  receipts: 'Date|Receipt|Member|Refundable|Operating|Total',
  applications: 'Member|Name|Joined|Status|Monthly dues',
};
type Run = Record<keyof typeof headings, Rows> & { reserve: string; minimum: string };
function download(name: keyof typeof headings, rows: Rows) {
  const text = [headings[name].split('|').join(','), ...rows.map((row) => row.join(','))].join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
  a.download = 'SIM-Wanza-' + name + '.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function fields(values: Policy) {
  return Object.entries(values).map(([key, value]) =>
    typeof value === 'object' ? (
      <div className="book-guidance" key={key}>
        {fields(value)}
      </div>
    ) : (
      <label key={key}>
        {key.split('_').join(' ')}
        {typeof value === 'boolean' ? (
          <input type="checkbox" name={key} defaultChecked={value} />
        ) : (
          <input
            type={key in assumptions || typeof value === 'number' ? 'number' : 'text'}
            step="any"
            name={key}
            required
            defaultValue={value}
          />
        )}
      </label>
    ),
  );
}
function Lab({ state }: { state: State }) {
  const [result, set] = useState<Run>();
  const [error, fail] = useState('');
  const [busy, wait] = useState(false);
  async function run(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    set(undefined);
    wait(true);
    fail('');
    try {
      set(await apiPost<Run>(root + '/simulate', Object.fromEntries(new FormData(e.currentTarget))));
    } catch (err) {
      fail(getErrorMessage(err));
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <section className="desk-panel">
        <h2>Wanza · fictional cooperative</h2>
        <p>
          Isolated scenario · no posting. January start, up to 12 months, 1–500 members and six rental
          units. Paying members round down. Monthly dues are ETB {String(state.rules.refundable)}{' '}
          refundable plus {String(state.rules.operating)} operating. Construction occurs in January.
        </p>
        <form onSubmit={run} onChange={() => set(undefined)}>
          <div className="book-fields">{fields(assumptions)}</div>
          <div className="book-tools">
            <button disabled={busy}>Run scenario</button>
          </div>
        </form>
        {error && <p role="alert">{error}</p>}
      </section>
      {result && (
        <>
          <div className="book-note">
            Lowest opening or month-end cash · ETB {result.minimum} · Illustrative reserve · ETB{' '}
            {result.reserve} assuming no prior reserve. Missed dues remain unpaid. Negative cash
            indicates a funding gap.
          </div>
          {grid('Monthly scenario · ETB', headings.monthly, result.monthly)}
          <section className="desk-panel">
            <h2>13-week cash stress test</h2>
            <p>
              Separate first-quarter scenario. Costs fall on the first of each month. Rent and dues
              arrive on the due date plus the collection delay. The construction overrun applies to both
              scenarios. The monthly ledger assumes on-time collection.
            </p>
            <div className="week-bars">
              {result.weekly.map((r) => {
                const value = Number(r[5]);
                const scale = Math.max(1, ...result.weekly.map((w) => Math.abs(Number(w[5]))));
                return (
                  <div key={r[0]} title={'Week ' + r[0] + ' · ETB ' + r[5]}>
                    <span
                      style={{
                        height: (Math.abs(value) / scale) * 72 + 'px',
                        background: value < 0 ? 'var(--copper)' : 'var(--jade)',
                        transform: value < 0 ? 'translateY(100%)' : 'none',
                      }}
                    />
                    <small>{r[0]}</small>
                  </div>
                );
              })}
            </div>
            <p>Closing cash by week · copper indicates a funding gap.</p>
          </section>
          {grid('Weekly liquidity · ETB', headings.weekly, result.weekly)}
          <section className="desk-panel">
            <h2>Sample membership application</h2>
            <small>Wanza · simulation only</small>
            <p>
              Applicant {result.applications[0][1]} · {result.applications[0][0]} · Application date{' '}
              {result.applications[0][2]}
            </p>
            <p>
              I request membership and accept monthly dues of ETB {result.applications[0][4]} under the
              sample rules.
            </p>
            <p>
              Identity checked __________________ &nbsp; Applicant signature __________________ &nbsp;
              Reviewer __________________
            </p>
            {result.receipts.length > 0 &&
              grid('Sample receipt · simulation only', headings.receipts, result.receipts.slice(0, 1))}
            <div className="book-tools">
              <button onClick={() => window.print()}>Print rehearsal</button>
            </div>
          </section>
          <div className="book-tools">
            {(Object.keys(headings) as (keyof typeof headings)[]).map((k) => (
              <button key={k} onClick={() => download(k, result[k])}>
                Sample {k} CSV
              </button>
            ))}
          </div>
        </>
      )}
    </>
  );
}
function Decisions({ state, refresh }: { state: State; refresh: () => void }) {
  const { user } = useAuth();
  const treasurer = user?.role === 'TREASURER';
  const signer = treasurer || user?.role === 'ADMIN';
  const [error, fail] = useState('');
  const [busy, wait] = useState(false);
  async function post(path: string, data?: unknown) {
    wait(true);
    fail('');
    try {
      await apiPost(root + path, data);
      refresh();
    } catch (e) {
      fail(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const policy: Policy = {};
    for (const [k, v] of Object.entries(state.rules))
      policy[k] =
        typeof v === 'object'
          ? Object.fromEntries(Object.keys(v).map((key) => [key, String(f.get(key))]))
          : typeof v === 'boolean'
            ? f.has(k)
            : String(f.get(k));
    void post('/propose/' + state.version, policy);
  }
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <section className="desk-panel">
        <h2>Independent decisions · {state.pending.length}</h2>
        <p>
          Payment approval expires at midnight in Addis Ababa. After approval, the requester repeats the
          same operation to post it.
        </p>
        {state.pending.map((r) => (
          <details key={r.id}>
            <summary>
              {r.kind} · {r.author} {r.mine ? '· Your request' : ''}
            </summary>
            <pre>{JSON.stringify(r.detail, null, 2)}</pre>
            {!r.mine && (treasurer || (signer && r.kind === 'proposal')) && (
              <div className="book-tools">
                {[true, false].map((v) => (
                  <button
                    key={String(v)}
                    disabled={busy}
                    onClick={() => post('/decide/' + r.id + '?accept=' + v)}
                  >
                    {v ? 'Approve' : 'Decline'}
                  </button>
                ))}
              </div>
            )}
          </details>
        ))}
      </section>
      <section className="desk-panel">
        <h2>Month-end · {state.closed ? 'Closed through ' + state.closed : 'No period locked'}</h2>
        <p>
          Finish all five checks in Exceptions with other reviewers. The first close also locks all
          earlier dates. Corrections require an open period.
        </p>
        {treasurer && (
          <form
            className="book-tools"
            onSubmit={(e) => {
              e.preventDefault();
              const end = String(new FormData(e.currentTarget).get('end'));
              if (confirm('Permanently close all journals and fund transfers through ' + end + '?'))
                void post('/close/' + end);
            }}
          >
            <input type="date" aria-label="Month end" required name="end" />
            <button disabled={busy}>Seal month</button>
          </form>
        )}
      </section>
      <section className="desk-panel">
        <h2>Operating rules · {state.version === 'default' ? 'Sample defaults' : 'Approved version'}</h2>
        <p>
          Changes require another signer. Existing schedules stay intact. Strict mode separates
          contribution verification and requires a treasurer for transfers and for voucher, settlement
          and contractor payouts at or above the dual limit. Use non-admin operators. Reserve rates apply
          only in the simulator. Guidance text is advisory.
        </p>
        <form onSubmit={submit}>
          <fieldset disabled={!signer || busy}>
            <div className="book-fields">{fields(state.rules)}</div>
            {signer && (
              <div className="book-tools">
                <button>Propose changes</button>
              </div>
            )}
          </fieldset>
        </form>
      </section>
    </>
  );
}
function Settlements({ state }: { state: State }) {
  const { user } = useAuth();
  const [list, set] = useState<SettlementResponse[]>([]);
  const [banks, setBanks] = useState<BankAccountResponse[]>([]);
  const [error, fail] = useState('');
  const [busy, wait] = useState(true);
  const can = user?.role !== 'AUDITOR';
  async function load() {
    try {
      set(await settlementsApi.listSettlements());
      if (can) setBanks(await bankApi.listBankAccounts());
    } catch (e) {
      fail(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  async function act(r: SettlementResponse, f?: FormData) {
    if (
      !confirm(
        f
          ? 'Record payment of ETB ' + f.get('amount') + ' for ' + r.member_id + '?'
          : 'Approve settlement for ETB ' + r.total_approved_amount + '?',
      )
    )
      return;
    wait(true);
    fail('');
    try {
      if (f)
        await settlementsApi.disburseSettlement(r.id, {
          amount: String(f.get('amount')),
          payment_date: String(f.get('date')),
          bank_account_id: String(f.get('bank')),
          bank_reference: String(f.get('reference')),
        });
      else await settlementsApi.approveSettlement(r.id, { notes: 'Reviewed in Executive review' });
      await load();
    } catch (e) {
      fail(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  return (
    <section className="desk-panel">
      <h2>Member settlements</h2>
      {error && <p role="alert">{error}</p>}
      {!busy && !error && !list.length && <p>No settlements recorded.</p>}
      {list.map((r) => (
        <details key={r.id}>
          <summary>
            {r.member_name || r.member_id} · {r.status} · ETB {r.paid_amount} / {r.total_approved_amount}
          </summary>
          <p>
            {r.id} · {r.settlement_type} · {r.notes} · Earliest date {r.waiting_period_end_date || '—'}
          </p>
          {r.journal_entry_id && (
            <Link to={'?tab=Trace&entry=' + r.journal_entry_id}>Last posting ↗</Link>
          )}
          {can && r.status === 'PENDING_APPROVAL' && r.created_by !== user?.id && (
            <div className="book-tools">
              <button disabled={busy} onClick={() => act(r)}>
                Approve settlement
              </button>
            </div>
          )}
          {can && ['APPROVED', 'PARTIALLY_PAID'].includes(r.status) && (
            <form
              className="book-tools"
              onSubmit={(e) => {
                e.preventDefault();
                void act(r, new FormData(e.currentTarget));
              }}
            >
              <input
                name="amount"
                aria-label="Payment amount"
                type="number"
                required
                placeholder="ETB"
                min=".01"
                step=".01"
              />
              <input
                name="date"
                aria-label="Payment date"
                type="date"
                required
                defaultValue={state.today}
                max={state.today}
                min={r.waiting_period_end_date || undefined}
              />
              <select name="bank" aria-label="Bank account" required>
                <option value="">Bank account</option>
                {banks
                  .filter((b) => b.is_active)
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.bank_name} · {b.account_number}
                    </option>
                  ))}
              </select>
              <input
                name="reference"
                aria-label="Bank reference"
                required
                placeholder="Bank reference"
              />
              <button disabled={busy}>Record payment</button>
            </form>
          )}
        </details>
      ))}
    </section>
  );
}
export default function ExecutivePage() {
  const [params, set] = useSearchParams();
  const tab = params.get('tab') || 'Board';
  const [rev, bump] = useState(0);
  const { data: s, error } = useRead<State>('/state?rev=' + rev + '&view=' + encodeURIComponent(tab));
  return (
    <div className="board-book">
      <div className="board-title book-nav">
        <h1>Executive review</h1>
        <button onClick={() => bump(rev + 1)}>Refresh</button>
      </div>
      <nav className="book-tools book-nav">
        {['Board', 'Trace', 'Exceptions', 'Members', 'Settlements', 'Rules', 'Simulator'].map((t) => (
          <button key={t} aria-pressed={t === tab} onClick={() => set({ tab: t })}>
            {t}
          </button>
        ))}
      </nav>
      {error ? (
        <p role="alert">{error}</p>
      ) : !s ? (
        <p>Loading review…</p>
      ) : tab === 'Board' ? (
        <Board state={s} />
      ) : tab === 'Trace' ? (
        <Journal state={s} />
      ) : tab === 'Exceptions' ? (
        <ReviewInbox />
      ) : tab === 'Members' ? (
        <MemberOperations state={s} />
      ) : tab === 'Rules' ? (
        <Decisions state={s} refresh={() => bump(rev + 1)} />
      ) : tab === 'Settlements' ? (
        <Settlements state={s} />
      ) : (
        <Lab state={s} />
      )}
    </div>
  );
}

function IdentityEvidence({ member }: { member: string }) {
  const [files, setFiles] = useState<{ id: string; filename: string }[]>();
  const [error, fail] = useState('');
  return (
    <div className="book-tools">
      <button
        type="button"
        onClick={async () => {
          try {
            fail('');
            setFiles(
              await apiGet<{ id: string; filename: string }[]>('/vault/entity/MEMBER_KYC/' + member),
            );
          } catch (e) {
            fail(getErrorMessage(e));
          }
        }}
      >
        Check identity evidence
      </button>
      {error && <p role="alert">{error}</p>}
      {files?.length === 0 && <small>No document attached</small>}
      {files?.map((f) => (
        <FileButton
          key={f.id}
          name={f.filename}
          label={f.filename}
          url={'/vault/' + f.id + '/download'}
        />
      ))}
    </div>
  );
}
type PendingIdentity = {
  member: string;
  number: string;
  name: string;
  kind: string;
  suffix: string;
  expiry: string | null;
  revision: string;
};
type Schedule = {
  cycle_label: string;
  due_date: string;
  equity_amount: string;
  operating_amount: string;
  grace_period_days: number;
};
function MemberOperations({ state }: { state: State }) {
  const { user } = useAuth();
  const reviewer = user?.role === 'ADMIN' || user?.role === 'OFFICER';
  const [year, choose] = useState(Number(state.today.slice(0, 4)));
  const [cycles, set] = useState<Schedule[]>();
  const [pending, queue] = useState<PendingIdentity[]>([]);
  const [message, notify] = useState('');
  const [busy, wait] = useState(false);
  useEffect(() => {
    let active = true;
    set(undefined);
    notify('');
    apiGet<Schedule[]>('/schedules?fiscal_year=' + year)
      .then((r) => {
        if (active) set(r);
      })
      .catch((e) => {
        if (active) notify(getErrorMessage(e));
      });
    if (reviewer)
      apiGet<PendingIdentity[]>('/portal/kyc/review')
        .then((r) => {
          if (active) queue(r);
        })
        .catch((e) => {
          if (active) notify(getErrorMessage(e));
        });
    return () => {
      active = false;
    };
  }, [year, reviewer]);
  async function generate() {
    if (!confirm('Create missing dues cycles for ' + year + ' using the approved settings?')) return;
    wait(true);
    notify('');
    try {
      set(await apiPost('/schedules/generate', { fiscal_year: year }));
      notify('Schedule saved. Existing cycles were retained.');
    } catch (e) {
      notify(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  async function decide(e: FormEvent<HTMLFormElement>, person: PendingIdentity) {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(e.currentTarget));
    if (!confirm(String(values.verification_status) + ' · ' + person.number + '?')) return;
    wait(true);
    notify('');
    try {
      await apiPost('/portal/kyc/' + person.member + '/verify', {
        ...values,
        revision: person.revision,
      });
      queue((old) => old.filter((x) => x.member !== person.member));
      notify('Decision recorded.');
    } catch (e) {
      notify(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  return (
    <>
      {message && <p role="status">{message}</p>}
      {reviewer ? (
        <section className="desk-panel">
          <h2>Identity submissions</h2>
          <p>
            Compare the original document with the member record before deciding. Only the last four
            characters are shown here.
          </p>
          {pending.map((person) => (
            <details key={person.member}>
              <summary>
                {person.number} · {person.name} · {person.kind} · ••••{person.suffix}
              </summary>
              <Link to={'/members/' + person.member}>Member record ↗</Link> · Expires{' '}
              {person.expiry || 'Unknown'}
              <IdentityEvidence member={person.member} />
              <form className="book-tools" onSubmit={(e) => decide(e, person)}>
                <select aria-label="Decision" name="verification_status" required defaultValue="">
                  <option value="">Choose decision</option>
                  <option>VERIFIED</option>
                  <option>REJECTED</option>
                </select>
                <input
                  required
                  aria-label="Review evidence"
                  name="verification_notes"
                  placeholder="Evidence or reason"
                  maxLength={250}
                />
                <button disabled={busy}>Record decision</button>
              </form>
            </details>
          ))}
        </section>
      ) : (
        <p>Only officers and administrators review identity submissions.</p>
      )}
      <div className="book-tools">
        <button disabled={busy || year <= 2000} onClick={() => choose(year - 1)}>
          Previous year
        </button>
        <strong>{year}</strong>
        <button disabled={busy || year >= 2100} onClick={() => choose(year + 1)}>
          Next year
        </button>
        {user?.role !== 'AUDITOR' && cycles && cycles.length < 12 && (
          <button disabled={busy} onClick={generate}>
            Generate missing cycles
          </button>
        )}
      </div>
      {cycles &&
        grid(
          'Contribution schedule',
          'Cycle|Due|Refundable|Operating|Grace days',
          cycles.map((c) => [
            c.cycle_label,
            c.due_date,
            c.equity_amount,
            c.operating_amount,
            c.grace_period_days,
          ]),
        )}
    </>
  );
}


type TraceNode = { id:string; parent?:string; via?:string; depth:number; kind:string; reference:string; amount:string; entry?:string; reversed:boolean };
type Network = { nodes: TraceNode[]; partial:boolean };

function TradeNetwork({graph, jump}: {graph: Network; jump:(id:string)=>void}) {
  const [depth, expand] = useState(2);
  const [selected, focus] = useState(graph.nodes[0].id);
  const max = Math.max(...graph.nodes.map(n => n.depth));
  const current = graph.nodes.find(n => n.id === selected) ?? graph.nodes[0];
  const path = new Set<string>();
  let node: TraceNode | undefined = current;
  while (node && !path.has(node.id)) {
    path.add(node.id);
    const via: string | undefined = node.via;
    node = graph.nodes.find(n => n.id === via);
  }
  return <section>
    <h3>Record relationships</h3>
    <p>Follow approved records from this posting. Select one to highlight the path and inspect its journal.</p>
    {max > 1 && <label>Links from this posting · {Math.min(depth,max)}
      <input type="range" min={1} max={max} value={Math.min(depth,max)} onChange={e => {
        const value = Number(e.target.value);
        expand(value);
        if (value < current.depth) focus(graph.nodes[0].id);
      }}/>
    </label>}
    <div className="book-scroll">
      {graph.nodes.filter(n => n.depth <= depth).map(n => {
        const previous = graph.nodes.find(other => other.id === n.via);
        return <div key={n.id} style={{paddingLeft: Math.min(n.depth,6) * 15}}>
          <button type="button" className="book-note" aria-pressed={selected===n.id}
            style={{textAlign:'left',borderLeft:path.has(n.id)?'3px solid var(--jade)':undefined}}
            onClick={() => focus(n.id)}>
            {previous && <small>{previous.reference} {n.parent === previous.id ? '→' : '←'} </small>}
            {n.kind} · {n.reference}{n.reversed ? ' · Reversed' : ''}
          </button>
        </div>;
      })}
    </div>
    <p>{current.reference} · ETB {current.amount} · {current.entry ? current.depth ?
      <button className="book-link" onClick={() => jump(current.entry!)}>Open journal ↗</button> : 'Current journal' : 'No journal posted'}</p>
    {graph.partial && <p>Large network. Showing the nearest {graph.nodes.length} approved records. Open a connected journal to explore further.</p>}
  </section>;
}
