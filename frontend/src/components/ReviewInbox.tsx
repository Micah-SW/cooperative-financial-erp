import { vaultApi, type DocumentVaultItem } from '../api/vault';
import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight, CheckCircle2, ClipboardList, CalendarCheck } from 'lucide-react';
import { apiGet, apiPut, getErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { Button, Modal, Alert } from './ui';

type Task = {
  key: string;
  title: string;
  path: string;
  owner?: string;
  due?: string;
  evidence?: string;
  version: number;
  completed_by?: string;
};
type Inbox = { items: Task[]; owners: Record<string, string> };

export function ReviewInbox() {
  const { user } = useAuth();
  const { language } = useLanguage();
  const am = language === 'am';
  const today = new Date().toLocaleDateString('sv-SE', { timeZone: 'Africa/Addis_Ababa' });
  const [period, setPeriod] = useState(today.slice(0, 7));
  const [mode, setMode] = useState<'pending' | 'close'>('pending');
  const [filter, setFilter] = useState('all');
  const [inbox, setInbox] = useState<Inbox>();
  const [edit, setEdit] = useState<Task>();
  const [documents, setDocuments] = useState<DocumentVaultItem[]>([]);
  useEffect(() => {
    if (!edit) return;
    let active = true;
    vaultApi
      .register()
      .then((rows) => {
        if (active) setDocuments(rows);
      })
      .catch(() => {
        if (active) setSaveError('Unable to load vault. Enter a reference manually.');
      });
    return () => {
      active = false;
    };
  }, [edit]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [revision, refresh] = useState(0);
  const url = '/reviews?period=' + period;
  const reload = useCallback(() => refresh((v) => v + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    setInbox(undefined);
    setError('');
    apiGet<Inbox>(url, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setInbox(data);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(getErrorMessage(e));
      });
    return () => controller.abort();
  }, [url, revision]);
  const tasks = (inbox?.items || []).filter((t) => t.key.startsWith('close/') === (mode === 'close'));
  const visible = tasks
    .filter(
      (t) =>
        filter === 'all' ||
        (filter === 'mine' && t.owner === user?.id) ||
        (filter === 'late' && t.due && t.due < today && !t.completed_by) ||
        (filter === 'unassigned' && !t.owner),
    )
    .sort((a, b) => (a.due || 'z').localeCompare(b.due || 'z'));
  const labels: Record<string, string> = {
    bank: 'የባንክ ሂሳብ ማስታረቅ',
    dues: 'የመዋጮ ግምገማ',
    expenses: 'የወጪ ማስረጃዎች',
    trial: 'የሙከራ ሚዛን',
    audit: 'የቦርድ ግምገማ',
  };
  const name = (t: Task) => (am && t.key.startsWith('close/') ? labels[t.key.split('/')[2]] : t.title);
  return (
    <section className="desk-panel review">
      <div className="toolbar">
        <div className="segments">
          <button
            aria-pressed={mode === 'pending'}
            onClick={() => {
              setMode('pending');
              setFilter('all');
            }}
          >
            <ClipboardList size={16} />
            {am ? 'የሚጠበቁ ሥራዎች' : 'Review inbox'}
          </button>
          <button
            aria-pressed={mode === 'close'}
            onClick={() => {
              setMode('close');
              setFilter('all');
            }}
          >
            <CalendarCheck size={16} />
            {am ? 'የወር መጨረሻ' : 'Month end'}
          </button>
        </div>
        <div className="flex gap-2 flex-wrap">
          {mode === 'close' && (
            <input
              type="month"
              aria-label="Checklist month"
              value={period}
              onChange={(e) => {
                if (e.target.value) setPeriod(e.target.value);
              }}
            />
          )}
          <select aria-label="Filter reviews" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">{am ? 'ሁሉም' : 'All tasks'}</option>
            <option value="mine">{am ? 'የእኔ' : 'Assigned to me'}</option>
            <option value="late">{am ? 'ያለፈባቸው' : 'Overdue'}</option>
            <option value="unassigned">{am ? 'ያልተመደቡ' : 'Unassigned'}</option>
          </select>
        </div>
      </div>
      {mode === 'close' && (
        <p className="my-4 text-sm">
          {tasks.filter((t) => t.completed_by).length} / {tasks.length} ·{' '}
          {am ? 'የግምገማ ዝርዝር ብቻ። የሒሳብ መዝገቡ ክፍት ነው።' : 'Evidence checklist only. The ledger remains open.'}
        </p>
      )}
      {error ? (
        <Alert variant="error">
          {error} <button onClick={reload}>Retry</button>
        </Alert>
      ) : !inbox ? (
        <p role="status">Loading…</p>
      ) : visible.length === 0 ? (
        <p className="py-6 text-sm">{am ? 'ምንም ሥራ የለም' : 'No tasks in this view.'}</p>
      ) : (
        <ul className="mt-4 divide-y divide-slate-200 dark:divide-slate-700">
          {visible.map((t) => (
            <li key={t.key}>
              <div className="min-w-0">
                <Link className="inline-flex items-center gap-2 font-semibold" to={t.path}>
                  {name(t)}
                  <ArrowUpRight size={15} />
                </Link>
                {t.evidence && (
                  <p className="text-xs break-words">
                    {t.evidence.startsWith('vault/') ? (
                      <button
                        type="button"
                        className="underline"
                        onClick={async () => {
                          try {
                            const doc = await vaultApi.getMetadata(t.evidence!.slice(6));
                            await vaultApi.downloadDocument(doc.id, doc.filename);
                          } catch {
                            setError('Evidence unavailable or access denied.');
                          }
                        }}
                      >
                        Download evidence
                      </button>
                    ) : (
                      t.evidence
                    )}{' '}
                    {t.completed_by && ' · ' + (inbox.owners[t.completed_by] || 'Reviewed')}
                  </p>
                )}
              </div>
              <span>{t.owner ? inbox.owners[t.owner] || 'Inactive' : am ? 'ያልተመደበ' : 'Unassigned'}</span>
              <span
                className={
                  t.due && t.due < today && !t.completed_by ? 'text-rose-700 dark:text-rose-300' : ''
                }
              >
                {t.completed_by ? <CheckCircle2 size={18} className="text-emerald-600" /> : t.due || '—'}
              </span>
              {user?.role !== 'AUDITOR' && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setSaveError('');
                    setEdit(t);
                  }}
                >
                  {am ? 'አስተካክል' : t.version ? 'Edit' : 'Assign'}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      <Modal
        title={edit ? name(edit) : ''}
        isOpen={!!edit}
        onClose={() => {
          if (!busy) setEdit(undefined);
        }}
      >
        {edit && (
          <form
            className="work-form"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              setBusy(true);
              try {
                await apiPut(url, {
                  key: edit.key,
                  version: edit.version,
                  owner: f.get('owner') || null,
                  due: f.get('due') || null,
                  evidence: f.get('evidence'),
                  complete: f.has('complete'),
                });
                setEdit(undefined);
                reload();
              } catch (e) {
                setSaveError(getErrorMessage(e));
                reload();
              } finally {
                setBusy(false);
              }
            }}
          >
            {saveError && <Alert variant="error">{saveError}</Alert>}
            <label>
              {am ? 'ተመዳቢ' : 'Assignee'}
              <select name="owner" defaultValue={edit.owner || ''}>
                <option value="">—</option>
                {Object.entries(inbox?.owners || {}).map(([id, n]) => (
                  <option key={id} value={id}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {am ? 'የመጨረሻ ቀን' : 'Due date'}
              <input type="date" name="due" defaultValue={edit.due || ''} />
            </label>
            <label>
              {am ? 'የማስረጃ ቁጥር' : 'Evidence reference'}
              <input
                name="evidence"
                list="vault-evidence"
                maxLength={160}
                defaultValue={edit.evidence || ''}
                placeholder="Document or journal reference"
              />
              <datalist id="vault-evidence">
                {documents.map((doc) => (
                  <option key={doc.id} value={'vault/' + doc.id}>
                    {doc.filename}
                  </option>
                ))}
              </datalist>
            </label>
            {mode === 'close' && (
              <label>
                <input type="checkbox" name="complete" defaultChecked={!!edit.completed_by} />{' '}
                {am ? 'ተገምግሟል' : 'I reviewed the evidence'}
              </label>
            )}
            <Button type="submit" isLoading={busy}>
              {am ? 'አስቀምጥ' : 'Save changes'}
            </Button>
          </form>
        )}
      </Modal>
    </section>
  );
}
