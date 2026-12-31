import { useEffect, useState, FormEvent } from 'react';
import { apiGet, apiPost, getErrorMessage } from '../api/client';
import './field.css';

type Form = FormEvent<HTMLFormElement>;
const form = (e: Form) => {
  e.preventDefault();
  const v: Record<string, string> = {};
  new FormData(e.currentTarget).forEach((x, k) => (v[k] = String(x)));
  return v;
};
const amt = (x: string) =>
  Number(x).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const number = (key: string, title: string, v: number, max?: number, step = '1', min = 0) => (
  <label>
    {title}
    <input type="number" required name={key} min={min} step={step} max={max} defaultValue={v} />
  </label>
);
function useDesk<T>(path: string) {
  const [data, set] = useState<T>();
  const [err, error] = useState('');
  const [busy, wait] = useState(false);
  const [revision, bump] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    apiGet<T>('/field/' + path, { signal: c.signal })
      .then((d) => {
        if (!c.signal.aborted) set(d);
      })
      .catch((e) => {
        if (!c.signal.aborted) error(getErrorMessage(e));
      });
    return () => c.abort();
  }, [revision, path]);
  async function submit(endpoint: string, body: unknown = {}) {
    wait(true);
    error('');
    try {
      const r = await apiPost<{ token?: string }>('/field/' + endpoint, body);
      bump((x) => x + 1);
      return r;
    } catch (e) {
      error(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  return { data, submit, busy, err };
}
type Ticket = {
  id: string;
  kind: string;
  reference: string;
  status: string;
  subject: string;
  expires?: string;
  detailed?: boolean;
  inspection?: string;
  reply?: string;
  outcome?: string;
};
export function FieldDesk({ role }: { role: string }) {
  const { data, submit, busy, err } = useDesk<{
    items: Ticket[];
    options: { kind: string; target: string; label: string }[];
  }>('requests');
  const [link, share] = useState('');
  const [kind, select] = useState('Technician');
  return (
    <section className="desk-panel">
      <h2>Field requests</h2>
      <p>
        Office staff select one record. Treasury issues a private link that expires after 48 hours or one
        reply. Verify the recipient before sharing. Anyone with the link can read that request.
      </p>
      {err && <p role="alert">{err}</p>}
      {['ADMIN', 'OFFICER'].includes(role) && (
        <form
          onSubmit={(e) => {
            const f = e.currentTarget;
            void submit('requests', { ...form(e), kind }).then((r) => {
              if (r) f.reset();
            });
          }}
        >
          <div className="book-fields">
            <label>
              Recipient
              <select value={kind} onChange={(e) => select(e.target.value)}>
                {['Technician', 'Tenant', 'Contractor'].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <label>
              Active record
              <select key={kind} name="target" required>
                <option value="">Select a record</option>
                {data?.options
                  .filter((x) => x.kind === kind)
                  .map((x) => (
                    <option key={x.target} value={x.target}>
                      {x.label}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Message shared with recipient
              <input required minLength={4} maxLength={150} name="subject" />
            </label>
            {kind !== 'Technician' && <label key={kind + '-detail'}>
              <input type="checkbox" name="detailed" value="true" />
              Include {kind === 'Tenant' ? 'full lease invoice and payment history' : 'certificates, payment and retention details'}
            </label>}
          </div>
          <div className="book-tools">
            <button disabled={busy}>Request link</button>
          </div>
        </form>
      )}
      {link && (
        <div className="book-note">
          <p>This link is displayed once. Deliver it privately.</p>
          <input
            style={{ width: '100%' }}
            aria-label="Private link"
            readOnly
            value={link}
            onFocus={(e) => e.target.select()}
          />
          <div className="book-tools">
            <button onClick={() => share('')}>Dismiss</button>
          </div>
        </div>
      )}
      {data?.items.map((x) => (
        <article key={x.id} className="book-item">
          <small>
            {x.status} · {x.kind} · {x.reference}{' '}
            {x.expires && ' · ' + new Date(x.expires).toLocaleString()}
          </small>
          <h3>{x.subject}</h3>
          {x.detailed && <strong>Includes detailed financial statement</strong>}
          {x.inspection && <p>Inspection · {x.inspection}</p>}
          {x.reply && <p>External reply · {x.reply}</p>}
          {x.outcome && <p>Outcome · {x.outcome}</p>}
          {role !== 'AUDITOR' && ['Pending', 'Issued', 'Replied'].includes(x.status) && (
            <form className="book-tools" onSubmit={(e) => submit('resolve/' + x.id, form(e))}>
              {role === 'TREASURER' && x.status === 'Pending' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    share('');
                    const r = await submit('issue/' + x.id);
                    if (r?.token) share(location.origin + '/field#' + x.id + '.' + r.token);
                  }}
                >
                  Issue private link
                </button>
              )}
              <input
                required
                name="text"
                minLength={3}
                maxLength={500}
                placeholder="Reason or outcome"
              />
              <button disabled={busy}>{x.reply ? 'Close request' : 'Revoke'}</button>
            </form>
          )}
        </article>
      ))}
      {!data?.items.length && <p>No field requests yet.</p>}
    </section>
  );
}

type Unit = {
  id: string;
  siteId: string;
  inspection?: string;
  invoiced?: string;
  collected?: string;
  overdue?: string;
  site: string;
  unit: string;
  area: string;
  open: number;
  occupied: boolean;
  rent: string;
};
type Plan = {
  column: number;
  row: number;
  width: number;
  height: number;
  floor: string;
  version: string;
};
type Survey = {
  project: string;
  percent: string;
  certificate: string;
  earned: string;
  headroom: string;
  cpi?: string;
  planned?: string;
  schedule?: string;
  spi?: string;
  variance: string;
  forecast: string;
  date: string;
};
export function Plans({
  sites,
  edit,
}: {
  sites: { units: Unit[]; projects: { id: string; name: string }[] };
  edit: boolean;
}) {
  const { data, submit, busy, err } = useDesk<{ layout: Record<string, Plan>; surveys: Survey[] }>(
    'plans',
  );
  const [id, pick] = useState('');
  const u = sites.units.find((x) => x.id === id) || sites.units[0];
  const pos = data?.layout || {};
  const p = u && pos[u.id];
  const peers = u
    ? sites.units.filter(
        (x) => x.siteId === u.siteId && pos[x.id]?.floor === (p?.floor || '1') && pos[x.id],
      )
    : [];
  return (
    <>
      <div className="board-title">
        <h2>Floor plan</h2>
        {u && (
          <select aria-label="Select unit" value={u.id} onChange={(e) => pick(e.target.value)}>
            {sites.units.map((x) => (
              <option value={x.id} key={x.id}>
                {x.site} · {x.unit}
              </option>
            ))}
          </select>
        )}
      </div>
      {err && <p role="alert">{err}</p>}
      {u && (
        <>
          <p>
            {u.site} · {p ? 'Floor ' + p.floor : 'Unplaced unit'} · schematic layout
          </p>
          {peers.length > 0 && (
            <div className="floor-canvas">
              {peers.map((x) => (
                <button
                  type="button"
                  key={x.id}
                  aria-pressed={x.id === u.id}
                  className={x.open ? 'repair' : x.occupied ? 'leased' : 'vacant'}
                  style={{
                    gridColumn: pos[x.id].column + ' / span ' + pos[x.id].width,
                    gridRow: pos[x.id].row + ' / span ' + pos[x.id].height,
                  }}
                  onClick={() => pick(x.id)}
                >
                  {x.unit}
                  <small>
                    {x.open
                      ? x.open + (x.open === 1 ? ' repair' : ' repairs')
                      : x.occupied
                        ? 'Leased'
                        : 'Vacant'}
                  </small>
                </button>
              ))}
            </div>
          )}
          <p className="book-note">
            {u.unit} · {u.area} m² · ETB {amt(u.rent)} / month · {u.open} open work orders
          </p>
          {u.invoiced && <div className="book-stats">
            <article className="book-note">All invoiced · ETB<strong>{amt(u.invoiced)}</strong></article>
            <article className="book-note">Paid against invoices<strong>{amt(u.collected ?? '0')}</strong></article>
            <article className="book-note">Past due · ETB<strong>{amt(u.overdue ?? '0')}</strong></article>
            <article className="book-note">Inspection estimate<strong>{u.inspection ?? 'Awaiting history'}</strong></article>
          </div>}
          {edit && (
            <details key={u.id + p?.version}>
              <summary>Place unit on the 12 × 20 grid</summary>
              <form onSubmit={(e) => submit('units/' + u.id, { ...form(e), version: p?.version })}>
                <div className="book-fields">
                  <label>
                    Floor
                    <input required name="floor" defaultValue={p?.floor || '1'} maxLength={24} />
                  </label>
                  {number('column', 'Column', p?.column || 1, 12, '1', 1)}
                  {number('row', 'Row', p?.row || 1, 20, '1', 1)}
                  {number('width', 'Width', p?.width || 3, 12, '1', 1)}
                  {number('height', 'Height', p?.height || 2, 20, '1', 1)}
                </div>
                <div className="book-tools">
                  <button disabled={busy}>Save placement</button>
                </div>
              </form>
            </details>
          )}
        </>
      )}
      {sites.projects.map((x) => (
        <details key={x.id}>
          <summary>{x.name} · Progress surveys</summary>
          <p>Schedule assumes uniform spending from start to target. An index below 1 indicates slower progress or higher cost than planned. Each survey keeps its original dates and budget.</p>
          {data?.surveys
            .filter((a) => a.project === x.id)
            .map((a, i) => (
              <p key={i}>
                {a.date} · {a.certificate} · {a.percent}% complete · Earned value less cost{' '}
                {amt(a.variance)} ETB · Forecast total {amt(a.forecast)} ETB
                <br/>Earned ETB {amt(a.earned)} · Cost index {a.cpi ?? '—'} · Forecast budget remaining ETB {amt(a.headroom)}
                <br/>{a.planned && a.schedule ? <>Planned ETB {amt(a.planned)} · Schedule variance ETB {amt(a.schedule)} · Schedule index {a.spi ?? '—'}</> : 'No dated schedule baseline'}
              </p>
            ))}
          {edit && (
            <form onSubmit={(e) => submit('survey/' + x.id, form(e))}>
              <div className="book-fields">
                {number('percent', 'Physical progress %', 0, 100, '.01')}
                {number('remaining', 'Cost to finish', 0, undefined, '.01')}
                <label>
                  Certificate
                  <input name="certificate" minLength={3} required />
                </label>
              </div>
              <div className="book-tools">
                <button disabled={busy}>Record survey</button>
              </div>
            </form>
          )}
        </details>
      ))}
    </>
  );
}

type Week = {
  start: string;
  inflow: string;
  outflow: string;
  available: string;
  closing: string;
  items: string[][];
};
type LiquidityData = {
  cash: string;
  restricted: Record<string, string>;
  weeks: Week[];
  performance?: Record<string, {months:number; recent_gaps:string[]; points: {months:number; change:string; tests:number; mae?:string; range?:string[]}[]}>;
  horizons: { months: number; change: string; tests: number; mae?: string }[];
  actuals: string[][];
  gaps?: string[];
};
export function Liquidity() {
  const [v, show] = useState<LiquidityData>();
  const [err, error] = useState('');
  const [busy, save] = useState(false);
  async function run(args: unknown) {
    error('');
    save(true);
    try {
      show(await apiPost<LiquidityData>('/field/liquidity', args));
    } catch (e) {
      error(getErrorMessage(e));
    } finally {
      save(false);
    }
  }
  useEffect(() => {
    void run({});
  }, []);
  const max = Math.max(1, ...(v?.weeks || []).flatMap((x) => [+x.inflow, +x.outflow]));
  return (
    <>
      {err && <p role="alert">{err}</p>}
      <section className="desk-panel">
        <h2>13-week cash plan</h2>
        <p>
          Scheduled trade items, approved vouchers, settlements, retained amounts, rent invoices and
          future lease estimates. Add a reserve for obligations missing from this schedule. Check for
          overlap before combining restrictions.
        </p>
        {v && (
          <div className="book-note">
            Opening cash ETB {amt(v.cash)}
            <p>
              {Object.entries(v.restricted)
                .map(([k, x]) => k + ' ' + amt(x))
                .join(' · ')}
            </p>
          </div>
        )}
        <form onSubmit={(e) => run(form(e))}>
          <div className="book-fields">
            {number('collection', 'Collections %', 95, 100)}
            {number('delay', 'Days delayed', 0, 90)}
            {number('vacancy', 'Vacancy %', 0, 100)}
            {number('extra', 'Immediate spend', 0, undefined, '.01')}
            {number('buffer', 'Protected cash', 0, undefined, '.01')}
          </div>
          <div className="book-tools">
            <button disabled={busy}>Recalculate plan</button>
          </div>
        </form>
        {v && (
          <>
            <p>Weekly receipts in emerald and payments in copper. Expand a week to see its sources.</p>
            {v.weeks.map((w) => (
              <details key={w.start}>
                <summary className="cash-week">
                  <span>{w.start}</span>
                  <span>
                    <i style={{ width: (+w.inflow / max) * 100 + '%', background: 'var(--jade)' }} />
                    <i style={{ width: (+w.outflow / max) * 100 + '%', background: 'var(--copper)' }} />
                  </span>
                  <b>{amt(w.available)}</b>
                </summary>
                <p>
                  In {amt(w.inflow)} · Out {amt(w.outflow)} · Closing ETB {amt(w.closing)} before reserve
                </p>
                {w.items.map((a, i) => (
                  <p key={i}>{a.join(' · ')}</p>
                ))}
              </details>
            ))}
          </>
        )}
      </section>
      {v && (
        <>
          <section className="desk-panel">
            <h2>Projected net movement</h2>
              {!!v.gaps?.length && <p className="book-note">No recorded cash activity in {v.gaps.join(', ')}. Forecasts using those months are withheld.</p>}
            <p>
              Trailing three-month average extrapolated over each horizon. Error measures prior rolling
              forecasts across completed months.
            </p>
            <div className="book-stats">
              {v.horizons.map((h) => (
                <article key={h.months} className="book-note">
                  {h.months} months<strong>{amt(h.change)}</strong>
                  <small>
                    {h.mae
                      ? 'Mean absolute error ' + amt(h.mae) + ' · ' + h.tests + ' tests'
                      : 'More history required'}
                  </small>
                </article>
              ))}
            </div>
            <h2>Operating outlook · ETB</h2>
            <p>Each estimate uses the last three completed months. The range applies the largest absolute error from up to 12 historical comparisons, with six required. Future results can fall outside it. Surplus requires both revenue and expense activity.</p>
            {Object.entries(v.performance ?? {}).map(([name, series]) => <details key={name} className="book-item" open>
              <summary>{name} · {series.months} observed months in five years</summary>
              {series.recent_gaps.length > 0 && <p>Estimate withheld · missing activity in {series.recent_gaps.join(', ')}</p>}
              {!!series.points.length && <div className="book-scroll"><table>
                <thead><tr><th>Months ahead</th><th>Estimate</th><th>Historical range</th><th>Mean absolute error</th><th>Checks</th></tr></thead>
                <tbody>{series.points.map(p => <tr key={p.months}><td>{p.months}</td><td>{amt(p.change)}</td>
                  <td>{p.range?.map(amt).join(' to ') ?? 'Insufficient history'}</td><td>{p.mae ? amt(p.mae) : '—'}</td><td>{p.tests}</td></tr>)}</tbody>
              </table></div>}
            </details>)}
            {v.actuals.length > 0 && (
              <>
                <h2>Recorded forecasts</h2>
                <p>First observation · model · months · estimate · current ledger actual · absolute error</p>
                {v.actuals.map((r) => (
                  <p key={r.slice(0,3).join("/")}>{r.join(' · ')}</p>
                ))}
              </>
            )}
          </section>
        </>
      )}
    </>
  );
}

type Book = { from: string; to: string; summary: string; lines: string[][]; balanced: boolean };
type Month = {
  period: string;
  narrative: string;
  operations: string[][];
  movements: string[][];
  decisions: string[][];
  'Cash movement': string;
  'Net result': string;
  'Closing cash': string;
};
function Table({ rows }: { rows: string[][] }) {
  return (
    <div className="book-scroll">
      <table>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((x, j) => (
                <td key={j}>{x}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function Questions() {
  const [text, set] = useState('Show income statement last month');
  const [answer, result] = useState<Book>();
  const [querying, pending] = useState(false);
  const [err, error] = useState('');
  const { data, err: problem } = useDesk<Month[]>('timeline');
  const [idx, select] = useState(0);
  const x = data?.[idx];
  async function ask(e: Form) {
    e.preventDefault();
    error('');
    result(undefined);
    try {
      pending(true);
      result(await apiPost<Book>('/field/report', { text }));
    } catch (e) {
      error(getErrorMessage(e));
    } finally {
      pending(false);
    }
  }
  return (
    <>
      <section className="desk-panel">
        <h2>Ask the ledger</h2>
        <p>
          Choose revenue, expenses, cash flow, closing cash, surplus, net result, assets, liabilities,
          income statement or balance sheet. Specify this month, last month, last quarter, this year,
          last year or YYYY-MM. For account differences, try “Explain expenses last month” or “Compare revenue 2026-03 with 2026-01”.
        </p>
        <div className="book-tools">{['Explain expenses last month','Compare revenue last month','Explain surplus last month'].map(q =>
            <button key={q} disabled={querying} onClick={() => { set(q); result(undefined); error(''); }}>{q}</button>)}</div>
          <form className="book-tools" onSubmit={ask}>
          <input
            disabled={querying} aria-label="Report question"
            style={{ flex: 1 }}
            required
            value={text}
            onChange={(e) => {
              set(e.target.value);
              result(undefined);
            }}
          />
          <button disabled={querying}>Run report</button>
        </form>
        <div className="book-tools mt-3">
          {['What was revenue last year?', 'Show balance sheet last quarter', 'Expenses this month'].map(
            (t) => (
              <button
                key={t}
                onClick={() => {
                  set(t);
                  result(undefined);
                }}
              >
                {t}
              </button>
            ),
          )}
        </div>
        {err && <p role="alert">{err}</p>}
        {answer && (
          <>
            <p className="book-note">
              {answer.from} — {answer.to} · ETB · {answer.balanced ? 'Balanced' : 'Review required'}
            </p>
            <Table rows={answer.lines} />
            <p>{answer.summary}</p>
            <div className="book-tools">
              <button onClick={() => window.print()}>Print</button>
              <a
                download={'report-' + answer.to + '.json'}
                href={
                  'data:application/json;charset=utf-8,' +
                  encodeURIComponent(JSON.stringify(answer, null, 2))
                }
              >
                Export JSON
              </a>
            </div>
          </>
        )}
      </section>
      <section className="desk-panel">
        <h2>Monthly replay</h2>
        {problem && <p role="alert">{problem}</p>}
        {x && data ? (
          <>
            <div className="book-tools">
              <select
                value={idx}
                aria-label="Snapshot month"
                onChange={(e) => select(Number(e.target.value))}
              >
                {data.map((a, i) => (
                  <option value={i} key={a.period}>
                    {a.period}
                  </option>
                ))}
              </select>
              <button disabled={idx >= data.length - 1} onClick={() => select(idx + 1)}>
                Earlier
              </button>
              <button disabled={idx === 0} onClick={() => select(idx - 1)}>
                Later
              </button>
            </div>
            <p>{x.narrative}</p>
            <h2>Operational indicators</h2>
            <Table rows={x.operations} />
            <h2>Fund movements</h2>
            <Table rows={x.movements} />
            {x.decisions.length > 0 && (
              <>
                <h2>Board decisions</h2>
                <Table rows={x.decisions} />
              </>
            )}
          </>
        ) : (
          <p>Waiting for an archived month.</p>
        )}
      </section>
    </>
  );
}


export function Findings({auditor}:{auditor:boolean}) {
  const {data, submit, busy, err} = useDesk<{owners:Record<string,string>; items:{
    id:string; subject:string; evidence:string; assignee:string; severity:string; due:string;
    previous:string; status:string; overdue:boolean; actions:string[];
    steps:{day:string; action:string; text:string; actor:string}[]
  }[]}>('findings');
  return <section className="desk-panel">
    <h2>{auditor?'Audit findings':'My corrective actions'}</h2>
    {err && <p role="alert">{err}</p>}
    {data && <>
      <p>{data.items.filter(x=>x.status!=='Verified').length} open · {data.items.filter(x=>x.overdue).length} overdue</p>
      {auditor && <details className="book-note"><summary>Record a finding</summary>
        <form onSubmit={async e=>{const el=e.currentTarget;if(await submit('findings',form(e)))el.reset()}}>
          <div className="book-fields">
            <label>Finding<input name="subject" required minLength={5} maxLength={160}/></label>
            <label>Severity<select name="severity"><option>Medium</option><option>High</option><option>Critical</option></select></label>
            <label>Owner<select name="owner" required defaultValue=""><option value="" disabled>Choose an owner</option>
              {Object.entries(data.owners).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
            <label>Deadline<input type="date" name="due" required/></label>
            <label>Evidence reference<input name="evidence" required minLength={5} maxLength={500}/></label>
          </div>
          <div className="book-tools"><button disabled={busy}>Assign finding</button></div>
        </form>
      </details>}
      {data.items.map(x=><details key={x.id} className="book-item">
        <summary>{x.severity} · {x.subject} · {x.status}{x.overdue?' · Overdue':''}</summary>
        <p>{x.assignee} · Due {x.due} · Evidence {x.evidence}</p>
        {x.steps.map((v,i)=><p key={i}>{v.day} · {v.action} · {v.text} · {v.actor}</p>)}
        {!!x.actions.length && <form className="book-tools" key={x.previous} onSubmit={e=>void submit('findings/'+x.id,{...form(e),previous:x.previous})}>
          <select name="action" aria-label="Action">{x.actions.map(a=><option key={a}>{a}</option>)}</select>
          <input name="text" aria-label="Corrective action or verification evidence" placeholder="Action and evidence" minLength={3} required maxLength={500}/>
          <button disabled={busy}>Record action</button>
        </form>}
      </details>)}
    </>}
  </section>
}


type Comparison = { earliest: number | null; path: string[][]; first: string | null; p05: string; median: string; breach: number };
export function Compare() {
  const [result, set] = useState<Comparison>();
  const [err, error] = useState('');
  const [busy, wait] = useState(false);
  async function submit(e: Form) {
    const input = form(e);
    wait(true);
    error('');
    set(undefined);
    try { set(await apiPost<Comparison>('/field/compare', input)); }
    catch (ex) { error(getErrorMessage(ex)); }
    finally { wait(false); }
  }
  return <section className="desk-panel">
    <h2>Construction impact · 13 weeks</h2>
    <p>Compare existing obligations with one additional project payment. Both paths assume 95% collection and zero vacancy. Include restricted cash in your buffer.</p>
    <form onSubmit={submit} onChange={() => set(undefined)}>
      <fieldset className="book-fields" disabled={busy}>
        {number('spend','New payment · ETB',10000,undefined,'0.01',0.01)}
        {number('week','Payment week',1,13,'1',1)}
        {number('overrun','Maximum overrun · %',20,200)}
        {number('delay','Maximum receipt delay · weeks',2,13)}
        {number('buffer','Cash buffer · ETB',0,undefined,'0.01')}
        <button type="submit">{busy ? 'Calculating…' : 'Compare cash paths'}</button>
      </fieldset>
    </form>
    {err && <p role="alert">{err}</p>}
    {result && <>
      <p role="status"><strong>{result.breach}%</strong> of 1,000 trials end a week below buffer. Lowest weekly headroom · ETB {amt(result.median)} median and {amt(result.p05)} at the 5th percentile.</p>
      <p>{result.earliest ? 'Earliest payment with every week-end buffer intact under maximum stress · week ' + result.earliest : 'No payment week preserves every week-end buffer under maximum stress.'} Check intraweek obligations before scheduling.</p>
      <p>Each trial pairs longer delays with higher overruns using uniform assumptions. Receipts after week 13 fall outside this view. These scenarios have no effect on the books.</p>
      <div className="book-scroll"><table>
        <caption>Week-end cash above buffer · ETB · {result.first ? 'First stressed shortfall in week of ' + result.first : 'No stressed shortfall'}</caption>
        <thead><tr><th>Week of</th><th>Existing</th><th>Maximum stress + payment</th><th>Change</th></tr></thead>
        <tbody>{result.path.map(([day,a,b,d]) => <tr key={day}><th scope="row">{day}</th><td>{amt(a)}</td><td>{amt(b)}</td><td>{amt(d)}</td></tr>)}</tbody>
      </table></div>
    </>}
  </section>;
}


type ReplayResult = { rows: string[][]; start: string; end: string; basis: string; differences: string[] };
export function LedgerReplay({today}: {today:string}) {
  const [snapshot, set] = useState<ReplayResult>();
  const [busy, wait] = useState(false);
  const [err, error] = useState('');
  async function compare(e: Form) {
    const values = form(e);
    wait(true);
    error('');
    set(undefined);
    try { set(await apiPost<ReplayResult>('/field/replay',values)); }
    catch(ex) { error(getErrorMessage(ex)); }
    finally { wait(false); }
  }
  return <section className="desk-panel">
    <h2>Compare ledger balances</h2>
    <p>Recorded balances include entries posted by each day-end in Addis Ababa. Restated balances include later entries effective by that date. Current account names are used throughout.</p>
    <form onSubmit={compare} onChange={() => set(undefined)}>
      <fieldset className="book-fields" disabled={busy}>
        <label>First day-end<input type="date" required name="start" max={today} min="1900-01-01" /></label>
        <label>Second day-end<input type="date" required name="end" defaultValue={today} max={today} min="1900-01-01" /></label>
        <label>Basis<select name="basis"><option value="recorded">Recorded at the time</option><option value="restated">Restated today</option></select></label>
        <button disabled={busy}>Compare balances</button>
      </fieldset>
    </form>
    {err && <p role="alert">{err}</p>}
    {snapshot && (snapshot.rows.length ? <div className="book-scroll">
      <table><caption>{snapshot.basis} · ETB · Debits positive, credits negative</caption>
        <thead><tr><th>Code</th><th>Account</th><th>Class</th><th>{snapshot.start}</th><th>{snapshot.end}</th><th>Change</th></tr></thead>
        <tbody>{snapshot.rows.map(([code,name,kind,a,b,delta]) => <tr key={code}>
          <th scope="row">{code}</th><td>{name}</td><td>{kind}</td><td>{amt(a)}</td><td>{amt(b)}</td><td>{amt(delta)}</td>
        </tr>)}</tbody>
        <tfoot><tr><th colSpan={3}>Debit less credit</th>{snapshot.differences.map((v,i)=><td key={i}>{amt(v)}</td>)}<td/></tr></tfoot>
      </table>
    </div> : <p>No postings on this basis through {snapshot.end}.</p>)}
  </section>;
}


type Statement = {side:string; party?:string; reference:string; charged:string; paid:string; balance:string; aging:string[];
  items:{reference:string; date:string; due:string; amount:string; paid:string; balance:string; settlements:string[][]}[]};
export function Statements() {
  const [open, setOpen] = useState(false);
  return <details className="desk-panel" onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary>Customer and supplier statements</summary>
    {open && <StatementList/>}
  </details>;
}

function StatementList() {
  const {data,err} = useDesk<{day:string;groups:Statement[]}>('statements');
  const [choice, select] = useState('');
  const current = data?.groups.find(g => g.reference === choice);
  return <>
    <p>Approved trade records in ETB. Exact party labels are grouped separately for customers and suppliers. Unassigned items stay separate.</p>
    {err && <p role="alert">{err}</p>}
    <label>Statement for <select value={choice} onChange={e => select(e.target.value)}>
      <option value="">Choose a trading party</option>
      {data?.groups.map(g => <option key={g.reference} value={g.reference}>
        {g.side} · {g.party ?? 'Unassigned ' + g.reference} · {amt(g.balance)}
      </option>)}
    </select></label>
    {current && <>
      <h3>{current.party ?? current.reference} · {data?.day}</h3>
      <p>Charged {amt(current.charged)} · Paid {amt(current.paid)} · Outstanding {amt(current.balance)}</p>
      <div className="book-stats">{['Current','1–30 days','31–60 days','61–90 days','Over 90 days'].map((v,i)=>
        <div className="book-note" key={v}>{v}<strong>{amt(current.aging[i])}</strong></div>)}</div>
      <div className="book-scroll"><table>
        <thead><tr><th>Reference</th><th>Effective</th><th>Due</th><th>Amount</th><th>Paid</th><th>Balance</th><th>Payments</th></tr></thead>
        <tbody>{current.items.map(r=><tr key={r.reference}><th scope="row">{r.reference}</th><td>{r.date}</td><td>{r.due}</td>
          <td>{amt(r.amount)}</td><td>{amt(r.paid)}</td><td>{amt(r.balance)}</td>
          <td>{r.settlements.map(([ref,day,value])=><p key={ref}>{ref} · {day} · {amt(value)}</p>)}</td></tr>)}</tbody>
      </table></div>
      <a className="book-link" download={'statement-'+data?.day+'.json'}
        href={'data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify({day:data?.day,currency:'ETB',...current},null,2))}>Download statement</a>
    </>}
  </>;
}


type Step = {owner:string;title:string;days:number};
type Workflow = {id:string;title:string;stages:Step[]};
type ReviewCase = Workflow & {subject:string;author:string;actions:string[];index:number;deadline?:string;late:boolean;owner?:string;previous:string;status:string;
  history:{actor:string;day:string;action:string;note:string}[]};
export function ReviewStages({role}:{role:string}) {
  const {data,submit,err,busy} = useDesk<{templates:Workflow[];items:ReviewCase[];names:Record<string,string>}>('stages');
  const [count, pick] = useState(2);
  const [active, open] = useState(false);
  const [notice, tell] = useState('');
  async function send(e:Form, path:string) {
    const element = e.currentTarget;
    const values = form(e);
    tell('');
    const body = path === 'template' ? {title:values.name, stages:Array.from({length:count},(_,i)=>({
      owner:values['owner'+i],title:values['title'+i],days:values['days'+i]
    }))} : values;
    if (await submit('stages/'+path,body)) {
      element.reset();
      tell('Review register updated.');
    }
  }
  return <details className="desk-panel" onToggle={e=>open(e.currentTarget.open)}>
    <summary>Operational review workflows</summary>
    {active && <>
      <p>Each stage needs a different reviewer. The submitter can withdraw a request. Decisions here cannot change permissions, post money or authorize spending.</p>
      {err && <p role="alert">{err}</p>}{notice && <p role="status">{notice}</p>}
      {role==='ADMIN' && <form onSubmit={e=>send(e,'template')}>
        <div className="book-fields">
          <label>Workflow name<input name="name" minLength={3} maxLength={100} required/></label>
          <label>Stages<select value={count} onChange={e=>pick(Number(e.target.value))}>
            {[2,3,4,5,6].map(i=><option key={i}>{i}</option>)}
          </select></label>
        </div>
        {Array.from({length:count},(_,i)=><div key={i} className="book-fields">
          <label>Stage {i+1}<input required minLength={3} maxLength={80} name={'title'+i}/></label>
          <label>Reviewer {i+1}<select required name={'owner'+i}>
            <option value="">Choose reviewer</option>
            {Object.entries(data?.names ?? {}).map(([id,name])=><option key={id} value={id}>{name}</option>)}
          </select></label>
          {number('days'+i,'Calendar days',3,90,'1',1)}
        </div>)}
        <button disabled={busy}>Save workflow</button>
      </form>}
      {data?.templates?.map(t=><article key={t.id} className="book-item">
        <h3>{t.title}</h3>
        <ol>{t.stages.map((s,i)=><li key={i}>{i+1}. {s.title} · {data.names[s.owner] ?? 'Inactive'} · {s.days} days</li>)}</ol>
        {['ADMIN','OFFICER'].includes(role) && <form className="book-tools" onSubmit={e=>send(e,'start')}>
          <input type="hidden" name="template" value={t.id}/>
          <input required name="subject" aria-label="Review subject" placeholder="Review subject" minLength={5} maxLength={200}/>
          <button disabled={busy}>Start review</button>
        </form>}
        {role==='ADMIN' && <button disabled={busy} onClick={()=>{
          if(window.confirm('Retire this workflow for new cases? Existing reviews keep their original stages.')) void submit('stages/retire/'+t.id);
        }}>Retire workflow</button>}
      </article>)}
      <h3>Review cases</h3>
      {!data?.items?.length && <p>No cases in your queue.</p>}
      {data?.items?.map(c=><details key={c.previous} className="book-item">
        <summary>{c.subject} · {c.status}{c.deadline && ' · '+(c.owner ?? 'Reviewer inactive')+' · '+c.deadline}{c.late && ' · Overdue'}</summary>
        <p>{c.title} · Submitted by {c.author}</p>
        {c.stages.map((s,i)=><p key={i}>{i+1}. {s.title} · {data.names[s.owner] ?? 'Inactive'}</p>)}
        {c.history.map((h,i)=><p key={i}>{h.day} · {h.actor} · {h.action} · {h.note}</p>)}
        {c.actions.length>0 && <form className="book-fields" onSubmit={e=>send(e,'review/'+c.id)}>
          <input type="hidden" name="previous" value={c.previous}/>
          <label>Decision<select required name="action" defaultValue="">
            <option value="">Select decision</option>{c.actions.map(a=><option key={a}>{a}</option>)}
          </select></label>
          <label>Decision note<input name="note" required minLength={5} maxLength={300}/></label>
          <button disabled={busy}>Record review</button>
        </form>}
      </details>)}
    </>}
  </details>;
}
