import { useEffect, useState, FormEvent } from 'react';
import { apiGet, apiPost, getErrorMessage } from '../api/client';
import { Link } from 'react-router-dom';
import './executive.css';
function useList<T>(name: string) {
  const [data, set] = useState<T>();
  const [err, error] = useState('');
  const [busy, wait] = useState(false);
  const [revision, refresh] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    apiGet<T>('/onboarding/' + name, { signal: c.signal, timeout: 60000 })
      .then(set)
      .catch((e) => {
        if (!c.signal.aborted) error(getErrorMessage(e));
      });
    return () => c.abort();
  }, [name, revision]);
  async function post(e: FormEvent<HTMLFormElement>, path: string, doc = false) {
    e.preventDefault();
    const form = e.currentTarget;
    wait(true);
    error('');
    try {
      const f = new FormData(form);
      const body: Record<string, string> = {};
      f.forEach((v, k) => (body[k] = String(v)));
      await apiPost(
        path,
        doc ? f : body,
        doc ? { headers: { 'Content-Type': 'multipart/form-data' } } : undefined,
      );
      form.reset();
      refresh((x) => x + 1);
    } catch (e) {
      error(getErrorMessage(e));
    } finally {
      wait(false);
    }
  }
  return { data, err, post, busy };
}
type Inquiry = {
  member: string;
  arrears: string;
  cycles: number;
  documents: string[];
  items: { id: string; date: string; kind: string; message: string; member: string; reply?: string }[];
};
export function Inquiries({ personal = false }: { personal?: boolean }) {
  const { data, post, busy, err } = useList<Inquiry>('inquiry');
  return (
    <div className="board-book">
      <section className="desk-panel">
        <Appointments personal={personal} />
        <h2>{personal ? 'My service requests' : 'Member requests'}</h2>
        {err && <p role="alert">{err}</p>}
        {data && personal && (
          <>
            <p className="book-note">
              Scheduled shortfall · ETB {data.arrears} across {data.cycles} overdue cycles. Informational
              estimate only.
            </p>
            <details>
              <summary>Identity evidence · {data.documents.length}</summary>
              <p>{data.documents.join(' · ')}</p>
              <form className="book-tools" onSubmit={(e) => post(e, '/vault/upload', true)}>
                <input type="hidden" name="entity_type" value="MEMBER_KYC" />
                <input type="hidden" name="entity_id" value={data.member} />
                <input
                  type="file"
                  aria-label="Identity document"
                  name="file"
                  required
                  accept=".pdf,.jpg,.jpeg,.png"
                />
                <button disabled={busy}>Store in vault</button>
              </form>
            </details>
            <form onSubmit={(e) => post(e, '/onboarding/inquiry')}>
              <div className="book-fields">
                <label>
                  Request type
                  <select name="kind">
                    {[
                      'Payment dispute',
                      'Profile correction',
                      'Membership application',
                      'Statement request',
                      'Exit inquiry',
                    ].map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Details or receipt reference
                  <input required minLength={5} maxLength={400} name="message" />
                </label>
              </div>
              <div className="book-tools">
                <button disabled={busy}>Send to office</button>
              </div>
            </form>
          </>
        )}
        {!data?.items.length && <p>No requests to display.</p>}
        {data?.items.map((x) => (
          <article className="book-item" key={x.id}>
            <small>
              {x.date} · {x.kind} {!personal && <Link to={'/members/' + x.member}>Open member ↗</Link>}
            </small>
            <p>{x.message}</p>
            {x.reply ? (
              <strong>{x.reply}</strong>
            ) : personal ? (
              'Waiting for staff review'
            ) : (
              <form className="book-tools" onSubmit={(e) => post(e, '/onboarding/inquiry/' + x.id)}>
                <input
                  name="reason"
                  minLength={5}
                  required
                  maxLength={400}
                  placeholder="Response visible to member"
                />
                <button disabled={busy}>Respond</button>
              </form>
            )}
          </article>
        ))}
      </section>
    </div>
  );
}
type Org = {
  staff?: {person:string; name:string; position?: {id:string; title:string; manager:string; unit:string}}[];
  units: {
    id: string;
    name: string;
    kind: string;
    parent: string;
    budget: string;
    reserved: string;
    available: string;
  }[];
  decisions: { id: string; title: string; due: string; comparison?: {expected:string; alternative:string; alternative_impact:string; advantage:string; rationale:string; variance?:string}; result?: { result: string; actual: string } }[];
};
export function Organization({ role }: { role: string }) {
  const { data, err, post, busy } = useList<Org>('structure');
  return (
    <section className="desk-panel">
      <h2>Branches and departments</h2>
      <p>
        Current budget capacity includes direct costs, commitments and subscription reservations.
        Department figures roll up into the branch.
      </p>
      {err && <p role="alert">{err}</p>}
      {!data?.units.length && <p>Create a branch through the register to begin.</p>}
      {data?.units
        .filter((u) => u.kind === 'Branch')
        .map((u) => (
          <details key={u.id}>
            <summary>
              {u.name} · ETB {u.available} available
            </summary>
            {[u, ...data.units.filter((v) => v.parent === u.id)].map((v) => (
              <p key={v.id}>
                {v.name} · ETB {v.reserved} allocated of {v.budget}
              </p>
            ))}
          </details>
        ))}
      <h2>Positions and reporting lines</h2>
      <p>Assignments describe responsibilities and grant no permissions.</p>
      {data?.staff?.map(({person, name, position}) => (
        <details className="book-item" key={position?.id ?? person}>
          <summary>{name} · {position?.title ?? 'Unassigned'}</summary>
          {position && <p>{data.units.find(u => u.id === position.unit)?.name ?? 'Unit unavailable'} · {position.manager ? 'Reports to ' + (data.staff?.find(s => s.person === position.manager)?.name ?? 'inactive supervisor') : 'No supervisor'}</p>}
          {role === 'ADMIN' && <form className="book-fields" onSubmit={e => post(e,'/onboarding/position')}>
            <input type="hidden" name="person" value={person}/>
            <input type="hidden" name="previous" value={position?.id ?? ''}/>
            <label>Job title<input required minLength={2} maxLength={90} name="title" defaultValue={position?.title}/></label>
            <label>Unit<select required name="unit" defaultValue={position?.unit ?? ''}>
              <option value="">Select unit</option>
              {data.units.map(u => <option key={u.id} value={u.id}>{u.name}</option>)}
            </select></label>
            <label>Reports to<select name="manager" defaultValue={position?.manager ?? ''}>
              <option value="">No supervisor</option>
              {data.staff?.filter(x => x.position && x.person !== person).map(x => <option key={x.person} value={x.person}>{x.name}</option>)}
            </select></label>
            <button disabled={busy}>Save position</button>
          </form>}
        </details>
      ))}
      <h2>Management decisions</h2>
      {!data?.decisions.length && <p>No approved decisions yet.</p>}
      {data?.decisions.map((x) => (
        <article className="book-item" key={x.id}>
          {x.title} · Due {x.due}
          {x.comparison && <>
            <p>Projected net impact ETB {x.comparison.expected} · {x.comparison.alternative} ETB {x.comparison.alternative_impact} · Difference ETB {x.comparison.advantage}</p>
            <p>{x.comparison.rationale}</p>
            {x.comparison.variance != null && <strong>Actual less projected · ETB {x.comparison.variance}</strong>}
          </>}
          {x.result ? (
            <p>
              {x.result.result} · Actual ETB {x.result.actual}
            </p>
          ) : (
            role === 'TREASURER' && (
              <form className="book-tools" onSubmit={(e) => post(e, '/onboarding/result/' + x.id)}>
                <input name="result" required minLength={4} placeholder="Measured outcome" />
                <input type="number" name="actual" required step=".01" placeholder="ETB impact" />
                <button disabled={busy}>Record outcome</button>
              </form>
            )
          )}
        </article>
      ))}
    </section>
  );
}
type Health = {
  cycles?: {finished:string; stale:boolean; jobs:{name:string; state:string; milliseconds:number}[]}[];
  alerts_enabled: boolean;
  database: string;
  journals: number;
  audit: number;
  events: [string, string | null][];
  assurance: { day: string; checks: Record<string, string>; issues: Record<string, number> };
};
function DuplicateReview() {
  const {data,err} = useList<{groups: {reason:string; members:{id:string;number:string}[]}[]}>('duplicates');
  return <details>
    <summary>Current duplicate checks · {data?.groups?.length ?? '…'}</summary>
    <p>Shared contacts can be legitimate. Review each member before making any change. The daily audit count is a separate snapshot.</p>
    {err && <p role="alert">{err}</p>}
    {data?.groups?.map((g,i) => <p className="book-item" key={i}>
      Shared {g.reason.toLowerCase()} · {g.members.map(m => <Link className="book-link" key={m.id} to={'/members/' + m.id}>{m.number} ↗ </Link>)}
    </p>)}
  </details>;
}
export function Operations() {
  const [release, select] = useState('');
  const { data, err } = useList<Health>('health');
  return (
    <>
      {err && <p role="alert">{err}</p>}
      {data && (
        <div className="book-spread">
          <section className="desk-panel">
            <h2>Audit checks · {data.assurance.day}</h2>
            <DuplicateReview />
            {Object.entries({ ...data.assurance.checks, ...data.assurance.issues }).map(([k, v]) => (
              <div className="board-title book-item" key={k}>
                <span>{k.split('_').join(' ')}</span>
                <strong>{v}</strong>
              </div>
            ))}
            <Link className="book-link" to="/executive?tab=Exceptions">
              Review exceptions ↗
            </Link>
          </section>
          <section className="desk-panel">
            <h2>Release review</h2>
            <form className="book-tools" onSubmit={e => {
              e.preventDefault();
              select(String(new FormData(e.currentTarget).get('release')));
            }}>
              <label>Build and deployment ID
                <input name="release" required pattern="[a-zA-Z0-9][a-zA-Z0-9._\-]{2,63}" placeholder="pilot-1.0.0" />
              </label>
              <button>Open review</button>
            </form>
            {release && <ReleaseReview key={release} release={release} />}
            <h2>Scheduled jobs</h2>
            <p>Recent cycles across workers · status as of page load. A gap of more than 35 minutes needs review.</p>
            {!data.cycles?.length && <p>No recorded cycle yet.</p>}
            {data.cycles?.[0]?.stale && <p role="alert">No recent worker cycle. Check the deployment logs.</p>}
            {data.cycles?.map((cycle,i) => <details key={cycle.finished} open={i===0}>
              <summary>{new Date(cycle.finished).toLocaleString()} · {cycle.jobs.some(j => ['Retry pending','Failed'].includes(j.state)) ? 'Review' : 'Recorded'}</summary>
              {cycle.jobs.map(job => <div className="board-title book-item" key={job.name}>
                <span>{job.name}</span><strong>{job.state} · {job.milliseconds} ms</strong>
              </div>)}
            </details>)}
            <h2>Service activity</h2>
            <p>Daily HTTPS delivery · {data.alerts_enabled ? "Configured" : "Disabled"}</p>
            <p>
              {data.database} · {data.journals} journals · {data.audit} audit events
            </p>
            {data.events.map(([k, v]) => (
              <div className="board-title book-item" key={k}>
                {k}
                <small>{v ? new Date(v).toLocaleString() : 'No event'}</small>
              </div>
            ))}
            <a
              download="service-activity.json"
              href={
                'data:application/json;charset=utf-8,' +
                encodeURIComponent(JSON.stringify(data, null, 2))
              }
            >
              Export diagnostics
            </a>
          </section>
        </div>
      )}
    </>
  );
}


type ReviewEvent = { id: string; action: string; reference: string; actor: string; at: string };
function ReleaseReview({ release }: { release: string }) {
  const path = 'release/' + release;
  const { data, err, post, busy } = useList<{ gates: Record<string, ReviewEvent[]>; submitter: boolean }>(path);
  const entries = Object.entries(data?.gates ?? {});
  const count = entries.filter(([,history]) => history[0]?.action === 'Accept').length;
  return <section>
    <h3>{release} · {count} of {entries.length} accepted</h3>
    <p>Record signed evidence references only. Keep personal data and secrets out. This register does not validate documents or authorize deployment.</p>
    {err && <p role="alert">{err}</p>}
    {entries.map(([gate, history]) => {
      const last = history[0];
      const actions = data?.submitter
        ? [last && ['Submit','Accept'].includes(last.action) ? 'Withdraw' : 'Submit']
        : last?.action === 'Submit' ? ['Accept','Return'] : [];
      return <details key={gate} className="book-note">
        <summary>{gate} · {last ? ({Submit:'Pending review', Accept:'Accepted', Return:'Returned', Withdraw:'Withdrawn'} as Record<string,string>)[last.action] : 'Missing'}</summary>
        {history.map(event => <p key={event.id} style={{overflowWrap:'anywhere'}}>
          {event.action} · {event.reference}<br/><small>{new Date(event.at).toLocaleString()} · {event.actor}</small>
        </p>)}
        {actions.length > 0 && <form key={last?.id ?? gate} className="book-fields" onSubmit={e => post(e,'/onboarding/'+path)}>
          <input type="hidden" name="previous" value={last?.id ?? ''}/>
          <input type="hidden" name="gate" value={gate}/>
          <label>Evidence reference or review reason<input name="reference" required minLength={4} maxLength={240}/></label>
          <label>Action<select name="action" required defaultValue=""><option value="" disabled>Select action</option>{actions.map(a => <option key={a}>{a}</option>)}</select></label>
          <button disabled={busy}>Record decision</button>
        </form>}
      </details>;
    })}
  </section>;
}


type Visit = {id:string; previous:string; status:string; start:string; future:boolean; member?:string; location:string; available:boolean};
function Appointments({personal}:{personal:boolean}) {
  const {data,err,busy,post} = useList<{slots:Visit[]}>('appointments');
  return <details className="book-item">
    <summary>Office appointments · Addis Ababa time</summary>
    <p>Half-hour appointments. One upcoming booking per member. Cancellations close the slot. Staff can offer the time again.</p>
    {!personal && <form className="book-fields" onSubmit={e => post(e,'/onboarding/appointments')}>
      <label>Visit date<input type="date" required name="day"/></label>
      <label>Start time<input type="time" step={1800} required name="time"/></label>
      <label>Office location<input name="location" required minLength={3} maxLength={90}/></label>
      <button disabled={busy}>Publish time</button>
    </form>}
    {err && <p role="alert">{err}</p>}
    {data?.slots?.length === 0 && <p>No appointments to show.</p>}
    {data?.slots?.map(s => <article key={s.id} className="book-item">
      <strong>{s.start.replace('T',' ')} · {s.location}</strong>
      <p>{s.status}{!s.available && ' · Contact office'} {s.member && <Link to={'/members/'+s.member}>Open member ↗</Link>}</p>
      <div className="book-tools">
        {(personal ? s.future && ['Open','Booked'].includes(s.status) ? [s.status === 'Open' ? 'Book' : 'Cancel'] : []
          : s.status === 'Booked' && !s.future ? ['Complete','Cancel'] : ['Open','Booked'].includes(s.status) ? ['Cancel'] : []
        ).map(action => <form key={action} onSubmit={e => post(e,'/onboarding/appointments/'+s.id)}>
          <input type="hidden" name="previous" value={s.previous}/>
          <input type="hidden" name="action" value={action}/>
          <button disabled={busy}>{action} appointment</button>
        </form>)}
      </div>
    </article>)}
  </details>;
}
