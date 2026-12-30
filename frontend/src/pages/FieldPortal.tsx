import { useState, useEffect } from 'react';
import './executive.css';

type Item = { kind: string; subject: string; reference: string; lines: string[][] };
export default function FieldPortal() {
  const [access] = useState(() => {
    const [id, token] = location.hash.slice(1).split('.');
    return { id, token };
  });
  const [item, show] = useState<Item>();
  const [message, set] = useState('Opening request…');
  const [busy, update] = useState(false);
  async function send(text?: string) {
    update(true);
    try {
      const r = await fetch('/api/v1/field/access', {
        method: 'POST',
        credentials: 'omit',
        cache: 'no-store',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...access, reply: text ? { text } : undefined }),
      });
      if (!r.ok) {
        show(undefined);
        set('Request unavailable. Ask the office for a new link.');
        return;
      }
      if (text) {
        show(undefined);
        set('Reply received. This request is now closed to further replies.');
      } else {
        show(await r.json());
        set('');
      }
    } catch {
      set('Connection interrupted. Check with the office before retrying.');
    } finally {
      update(false);
    }
  }
  useEffect(() => {
    history.replaceState(null, '', location.pathname);
    void send();
  }, []);
  return (
    <div className="workspace min-h-dvh p-5" data-finish="marble">
      <main className="board-book mx-auto max-w-xl py-8">
        <div className="board-title">
          <div>
            <small>COOPERATIVE / FIELD SERVICES</small>
            <h1>{item?.kind || 'Service'} request</h1>
          </div>
        </div>
        <section className="desk-panel">
          {message && <p role="status">{message}</p>}
          {item && (
            <>
              <small>{item.reference}</small>
              <h2>{item.subject}</h2>
              <p>
                {item.kind === 'Tenant'
                  ? 'Open invoices · due date · balance in ETB'
                  : item.kind === 'Contractor'
                    ? 'Milestones · status · net payable in ETB'
                    : 'Unit · service · priority · status'}
              </p>
              {item.lines.map((line, i) => (
                <p className="book-note" key={i}>
                  {line.join(' · ')}
                </p>
              ))}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void send(String(new FormData(e.currentTarget).get('text')).trim());
                }}
              >
                <div className="book-fields">
                  <label>
                    {item.kind === 'Technician'
                      ? 'Work completed or materials needed'
                      : item.kind === 'Tenant'
                        ? 'Payment reference or repair request'
                        : 'Progress or delivery update'}
                    <textarea
                      className="p-3 rounded-lg bg-transparent border"
                      required
                      name="text"
                      minLength={3}
                      maxLength={500}
                      rows={5}
                    />
                  </label>
                </div>
                <p>One reply per link. Avoid passwords, bank details and ID numbers.</p>
                <div className="book-tools">
                  <button disabled={busy}>Send reply</button>
                </div>
              </form>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
