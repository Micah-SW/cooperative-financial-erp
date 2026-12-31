import { useEffect, useState, FormEvent } from 'react';
import { apiGet, apiPost, getErrorMessage } from '../api/client';
import { Link } from 'react-router-dom';
type Batch = {
  mode?: string;
  id: string;
  reference: string;
  rows: string[][];
  bank?: string;
  total: string;
  decision?: { approve: boolean; reason: string; entries: string[] };
};
type Data = {
  guide?: {
    profile?: { id: string; legal_name: string; legal_form: string; registration: string; fiscal_start: string };
    checks: { name: string; observed: boolean; instruction: string }[];
  };
  permissions: {
    target: string;
    username: string;
    capability: string;
    restriction?: {
      id: string;
      action: string;
      reason: string;
      restriction_reason?: string;
      changed: string;
    };
  }[];
  requests: { id: string; username: string; request: Record<string, string> }[];
  review_access: boolean;
  batches: Batch[];
  owners: Record<string, string>;
  categories: string[];
  routes: Record<string, { owner?: string; days: number }>;
};
const journalTemplate = 'reference,date,description,account,debit,credit';
const template = 'member,date,refundable,operating,reference';
const header = (mode?: string) =>
  mode === 'journal'
    ? journalTemplate
    : mode === 'Bill' || mode === 'Invoice'
      ? 'reference,date,due,description,amount,budget,party'
      : template;
const fields = (e: FormEvent<HTMLFormElement>) => {
  e.preventDefault();
  const f: Record<string, string> = {};
  new FormData(e.currentTarget).forEach((v, k) => (f[k] = String(v)));
  return f;
};
export default function Onboarding({
  role,
  banks,
}: {
  role: string;
  banks: { id: string; label: string }[];
}) {
  const [data, set] = useState<Data>();
  const [busy, wait] = useState(false);
  const [err, error] = useState('');
  const [msg, say] = useState('');
  const [revision, bump] = useState(0);
  const [preview, check] = useState(false);
  const [mode, changeMode] = useState('contribution');
  const [content, paste] = useState(template + '\n');
  useEffect(() => {
    const c = new AbortController();
    apiGet<Data>('/onboarding', { signal: c.signal })
      .then(set)
      .catch((e) => {
        if (!c.signal.aborted) error(getErrorMessage(e));
      });
    return () => c.abort();
  }, [revision]);
  async function send(path: string, body: unknown, dry = false) {
    wait(true);
    error('');
    say('');
    try {
      const r = await apiPost<{
        assigned?: number;
        count?: number;
        total?: string;
        posted?: number;
      }>('/onboarding/' + path, body, { timeout: 120000 });
      check(dry);
      say(
        dry
          ? 'Verified ' +
              r.count +
              ' records totalling ETB ' +
              r.total +
              '. Check the source and submit for treasury review.'
          : path === 'profile' ? 'Organization details recorded.' : r.assigned != null
            ? r.assigned + ' new exceptions assigned.'
            : r.posted != null
              ? r.posted + ' records posted.'
              : path === 'permission'
                ? 'Access control updated.'
                : 'Saved for review.',
      );
      if (!dry) bump((i) => i + 1);
    } catch (e) {
      check(false);
      error(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  const decide = (url: string) => (
    <form className="book-tools" onSubmit={(e) => send(url, fields(e))}>
      <select required name="approve" defaultValue="">
        <option value="">Select decision</option>
        <option value="false">Decline</option>
        <option value="true">Approve</option>
      </select>
      <input required minLength={3} name="reason" placeholder="Review evidence" />
      <button disabled={busy}>Record decision</button>
    </form>
  );
  return (
    <>
      {err && <p role="alert">{err}</p>}
      {msg && (
        <div className="book-note" role="status">
          {msg}
        </div>
      )}
      {data && (
        <>
          <section className="desk-panel">
            <h2>Organization setup</h2>
            {data.guide && <>
              <h3>{data.guide.profile?.legal_name ?? 'New organization'}</h3>
              <p>{data.guide.checks.filter(c => c.observed).length} of {data.guide.checks.length} setup checks met. These checks look for records. Confirm the details with the cooperative and document acceptance in Operations.</p>
              <progress aria-label="Setup checks met" max={data.guide.checks.length} value={data.guide.checks.filter(c => c.observed).length}/>
              <ol>{data.guide.checks.map((c,i) => <li key={c.name} className="book-item">
                <strong>{i+1}. {c.name} · {c.observed ? 'Met' : 'Review'}</strong>
                {!c.observed && <p>{c.instruction}</p>}
              </li>)}</ol>
              {data.guide.profile && <p>{data.guide.profile.legal_form} · {data.guide.profile.registration} · Fiscal start {data.guide.profile.fiscal_start}</p>}
              {role === 'ADMIN' && <details key={data.guide.profile?.id ?? 'new'} open={!data.guide.profile}>
                <summary>Record organization details</summary>
                <p>For onboarding records only. Changes here keep existing report calendars, accounting policies and permissions intact.</p>
                <form className="book-fields" onSubmit={e => send('profile', fields(e))}>
                  <input type="hidden" name="previous" value={data.guide.profile?.id ?? ''}/>
                  <label>Registered name<input name="legal_name" required minLength={3} maxLength={120} defaultValue={data.guide.profile?.legal_name}/></label>
                  <label>Legal form<input name="legal_form" required minLength={3} maxLength={80} defaultValue={data.guide.profile?.legal_form}/></label>
                  <label>Registration reference<input name="registration" required minLength={3} maxLength={60} defaultValue={data.guide.profile?.registration}/></label>
                  <label>Fiscal year start<input name="fiscal_start" type="date" required defaultValue={data.guide.profile?.fiscal_start}/></label>
                  <button disabled={busy}>Record details</button>
                </form>
              </details>}
            </>}
            <p>
              Review the{' '}
              <Link className="book-link" to="/executive?tab=Rules">
                business rules
              </Link>{' '}
              and confirm account access. Set up branches and departments in the register before
              assigning budgets. Reconcile opening payments with the bank before cutover.
            </p>
            <div className="book-note">
              Independent privileged account review · {data.review_access ? 'Enabled' : 'Disabled'}
            </div>
            {data.requests.map((r) => (
              <article className="book-item" key={r.id}>
                <h3>{r.username}</h3>
                <p>
                  {Object.entries(r.request)
                    .map(([k, v]) => k + ' · ' + String(v))
                    .join(' / ')}
                </p>
                {role === 'TREASURER' && decide('access/' + r.id)}
              </article>
            ))}
          </section>
          {data.permissions?.length > 0 && (
            <section className="desk-panel">
              <h2>Individual permissions</h2>
              <p>
                Restrictions take effect immediately. Restoring access requires a request by an
                administrator and approval by another administrator or treasurer. Existing role
                limits still apply.
              </p>
              {Array.from(new Set(data.permissions.map((x) => x.username))).map((name) => (
                <details key={name} className="book-item">
                  <summary>
                    {name} ·{' '}
                    {data.permissions.filter((p) => p.username === name && p.restriction).length}{' '}
                    restricted
                  </summary>
                  {data.permissions
                    .filter((p) => p.username === name)
                    .map((p) => {
                      const r = p.restriction;
                      const pending = r?.action === 'request';
                      const action = pending ? 'restore' : r ? 'request' : 'restrict';
                      return (
                        <article key={p.capability + r?.id}>
                          <strong>
                            {p.capability} ·{' '}
                            {pending ? 'Restoration pending' : r ? 'Restricted' : 'Available'}
                          </strong>
                          {r && (
                            <p>
                              {r.changed} · {r.restriction_reason} {r.reason}
                            </p>
                          )}
                          {(role === 'ADMIN' || (role === 'TREASURER' && pending)) && (
                            <form
                              className="book-tools"
                              onSubmit={(e) => {
                                const f = fields(e);
                                void send('permission', {
                                  ...f,
                                  target: p.target,
                                  capability: p.capability,
                                  action: f.action || action,
                                  previous: r?.id,
                                });
                              }}
                            >
                              <input
                                required
                                minLength={5}
                                maxLength={240}
                                name="reason"
                                aria-label={'Reason for ' + p.capability}
                                placeholder="Reason or ticket"
                              />
                              {pending && role === 'ADMIN' && (
                                <select aria-label="Decision" name="action">
                                  <option value="restore">Approve restoration</option>
                                  <option value="restrict">Keep restricted</option>
                                </select>
                              )}
                              <button disabled={busy}>
                                {pending
                                  ? 'Confirm decision'
                                  : r
                                    ? 'Request restoration'
                                    : 'Restrict'}
                              </button>
                            </form>
                          )}
                        </article>
                      );
                    })}
                </details>
              ))}
            </section>
          )}
          <section className="desk-panel">
            <h2>Automatic exception ownership</h2>
            <p>
              Apply a route to unassigned items now and on each 15-minute worker cycle. Previously
              reviewed assignments stay in place.
            </p>
            {Object.entries(data.routes).map(([k, r]) => (
              <p key={k}>
                {k} ·{' '}
                {r.owner
                  ? (data.owners[r.owner] || 'Inactive reviewer') + ' · ' + r.days + ' days'
                  : 'Disabled'}
              </p>
            ))}
            {role === 'ADMIN' && (
              <form
                onSubmit={(e) => {
                  const f = fields(e);
                  void send('route', { ...f, owner: f.owner || null });
                }}
              >
                <div className="book-fields">
                  <label>
                    Trigger
                    <select name="category">
                      {data.categories.map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Owner
                    <select name="owner">
                      <option value="">Disable routing</option>
                      {Object.entries(data.owners).map(([id, name]) => (
                        <option key={id} value={id}>
                          {name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Due in days
                    <input required name="days" type="number" min={0} max={90} defaultValue="3" />
                  </label>
                </div>
                <div className="book-tools">
                  <button disabled={busy}>Save and apply</button>
                </div>
              </form>
            )}
            <Link className="book-link mt-3" to="/executive?tab=Exceptions">
              Inspect work queue ↗
            </Link>
          </section>
          <section className="desk-panel">
            <h2>Historical financial records</h2>
            <p>
              Import up to 100 payments for existing members in an open period. Approved entries
              post to cash, member liabilities and operating income. Exclude payments already
              included in opening cash or a bank import.
            </p>
            <p>
              Journal imports support up to 100 lines on 1010, 2090, 4010, 4020 and 5010. Repeat the
              reference, date and description for each line. Use zero on the unused side and enter
              total debits as the source total. Journal imports do not create receipts or member and
              rental records.
            </p>
            {role === 'OFFICER' && (
              <form
                onChange={() => check(false)}
                onSubmit={(e) =>
                  send('history', { ...fields(e), content, preview: !preview }, !preview)
                }
              >
                <div className="book-fields">
                  <label>
                    Record type
                    <select
                      name="mode"
                      value={mode}
                      onChange={(e) => {
                        changeMode(e.target.value);
                        paste(header(e.target.value) + '\n');
                      }}
                    >
                      <option value="contribution">Member contributions</option>
                      <option value="journal">Balanced journals</option>
                      <option value="Bill">Unpaid supplier bills</option>
                      <option value="Invoice">Unpaid customer invoices</option>
                    </select>
                  </label>
                  <label>
                    Batch reference
                    <input required name="reference" />
                  </label>
                  {mode === 'Bill' || mode === 'Invoice' ? (
                    <p>
                      Import original unpaid items only. Include the approved budget reference for
                      budgeted bills. Leave budget empty for invoices. Use the same party code and name for every row from a supplier or customer. Approval posts
                      costs or income and an outstanding balance.
                    </p>
                  ) : (
                    <label>
                      Bank
                      <select required name="bank">
                        <option value="">Select account</option>
                        {banks.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <label>
                    Source total · ETB
                    <input required type="number" min=".01" step=".01" name="control_total" />
                  </label>
                  <label>
                    CSV file
                    <input
                      type="file"
                      accept=".csv"
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        if (f) {
                          if (f.size > 50000) {
                            error('Choose a CSV below 50 KB');
                            paste('');
                            return;
                          }
                          paste(await f.text());
                          check(false);
                        }
                      }}
                    />
                  </label>
                </div>
                <textarea
                  aria-label={mode === 'journal' ? 'Journal data' : 'Contribution data'}
                  required
                  rows={6}
                  className="w-full border p-3 rounded-lg bg-transparent"
                  value={content}
                  onChange={(e) => paste(e.target.value)}
                />
                <div className="book-tools">
                  <button disabled={busy}>
                    {preview ? 'Submit for review' : 'Validate batch'}
                  </button>
                  <a
                    download={mode + '.csv'}
                    href={'data:text/csv,' + encodeURIComponent(header(mode) + '\n')}
                  >
                    CSV template
                  </a>
                </div>
              </form>
            )}
            {data.batches.map((b) => (
              <details key={b.id}>
                <summary>
                  {b.mode || 'contribution'} · {b.reference} · {b.rows.length} records · ETB{' '}
                  {b.total} ·{' '}
                  {b.decision ? (b.decision.approve ? 'Posted' : 'Declined') : 'Pending'}
                </summary>
                <p>{banks.find((x) => x.id === b.bank)?.label || b.bank}</p>
                <div className="book-scroll">
                  <table>
                    <thead>
                      <tr>
                        {header(b.mode)
                          .split(',')
                          .slice(0,b.rows[0]?.length)
                          .map((x) => (
                            <th key={x}>{x}</th>
                          ))}
                      </tr>
                    </thead>
                    <tbody>
                      {b.rows.map((r, i) => (
                        <tr key={i}>
                          {r.map((x, k) => (
                            <td key={k}>{x}</td>
                          ))}
                          {b.mode !== 'journal' && b.decision?.entries[i] && (
                            <td>
                              <Link to={'/executive?tab=Trace&entry=' + b.decision.entries[i]}>
                                Trace ↗
                              </Link>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {b.mode === 'journal' &&
                  b.decision?.entries.map((id, i) => (
                    <Link className="book-link" key={id} to={'/executive?tab=Trace&entry=' + id}>
                      Trace {Array.from(new Set(b.rows.map((r) => r[0].toUpperCase())))[i]} ↗
                    </Link>
                  ))}
                {b.decision ? (
                  <p>{b.decision.reason}</p>
                ) : (
                  role === 'TREASURER' && decide('history/' + b.id)
                )}
              </details>
            ))}
          </section>
        </>
      )}
    </>
  );
}
