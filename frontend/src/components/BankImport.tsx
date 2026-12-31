import { useState } from 'react';
import { Upload } from 'lucide-react';
import { apiGet, apiPost, getErrorMessage } from '../api/client';
import { BankAccountResponse } from '../types';
import { Button, Modal, Alert } from './ui';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { bankApi } from '../api/bank';
import { useToast } from '../context/ToastContext';

const fields = ['date', 'reference', 'amount', 'narrative', 'balance'] as const;
type Row = Record<(typeof fields)[number], string> & { errors: string[] };
export function BankImport({
  accounts,
  reload,
}: {
  accounts: BankAccountResponse[];
  reload: () => void;
}) {
  const { language } = useLanguage();
  const am = language === 'am';
  const { user } = useAuth();
  const { toast } = useToast();
  const [mode, setMode] = useState<'account' | 'import'>();
  const [account, choose] = useState('');
  const [rows, setRows] = useState<Row[]>([]);
  const [file, setFile] = useState<File>();
  const [dirty, flag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [page, setPage] = useState(0);
  const invalid = rows.filter((r) => r.errors.length).length;
  function close() {
    setMode(undefined);
    setRows([]);
    setFile(undefined);
    setPage(0);
    setError('');
    flag(false);
    choose('');
  }
  async function run(action: 'preview' | 'upload', source: File | undefined = file) {
    if (!source) return;
    setError('');
    setBusy(true);
    const form = new FormData();
    if (account) form.append('bank_account_id', account);
    form.append('file', source);
    try {
      const result = await apiPost<Row[]>('/bank/batches/' + action, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      if (action === 'preview') {
        setRows(result);
        setFile(source);
        flag(false);
        setPage(
          Math.floor(
            Math.max(
              0,
              result.findIndex((r) => r.errors.length),
            ) / 15,
          ),
        );
      } else {
        toast.success(am ? 'ተጭኗል' : 'Statement imported for review. No ledger postings made.');
        close();
        reload();
      }
    } catch (e) {
      setError(getErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  function check() {
    const csv = [
      fields.join(','),
      ...rows.map((r) => fields.map((k) => '"' + r[k].replace(/"/g, '""') + '"').join(',')),
    ].join('\r\n');
    run('preview', new File([csv], file?.name || 'credits.csv', { type: 'text/csv' }));
  }
  return (
    <>
      {['ADMIN', 'TREASURER'].includes(user?.role || '') && (
        <Button variant="outline" onClick={() => setMode('account')}>
          {am ? 'ሂሳብ ጨምር' : 'Add account'}
        </Button>
      )}
      {['ADMIN', 'TREASURER', 'OFFICER'].includes(user?.role || '') && <MatchReview reload={reload} />}
      <Button variant="outline" className="gap-2" onClick={() => setMode('import')}>
        <Upload size={16} />
        {am ? 'መግለጫ ጫን' : 'Import statement'}
      </Button>
      <Modal
        maxWidth={mode === 'account' ? 'lg' : '4xl'}
        title={mode === 'account' ? 'Bank account' : am ? 'የባንክ መግለጫ' : 'Import bank credits'}
        isOpen={!!mode}
        onClose={() => {
          if (!busy) close();
        }}
      >
        {error && <Alert variant="error">{error}</Alert>}
        {mode === 'account' ? (
          <form
            className="work-form"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              setBusy(true);
              try {
                await bankApi.createBankAccount({
                  bank_name: String(f.get('bank_name')),
                  account_number: String(f.get('account_number')),
                  account_holder: String(f.get('account_holder')),
                  branch: String(f.get('branch')),
                });
                close();
                reload();
              } catch (e) {
                setError(getErrorMessage(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            {['bank_name', 'account_number', 'account_holder', 'branch'].map((k) => (
              <label key={k} className="capitalize">
                {k.replace('_', ' ')}
                <input name={k} required />
              </label>
            ))}
            <Button type="submit" isLoading={busy}>
              Save account
            </Button>
          </form>
        ) : (
          <div className="work-form">
            <label>
              {am ? 'የባንክ ሂሳብ' : 'Bank account'}
              <select disabled={busy} value={account} onChange={(e) => {choose(e.target.value);setRows([]);setFile(undefined);}}>
                <option value="">Select account</option>
                {accounts
                  .filter((a) => a.is_active)
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.bank_name} · {a.account_number.slice(-4)}
                    </option>
                  ))}
              </select>
            </label>
            <p>
              UTF-8 CSV · 2 MB · 2,000 credits maximum. Include date (YYYY-MM-DD), reference and amount.
              Narrative and balance are optional. For camt.053 XML, select the matching account first.
              Use a single ETB statement with booked credits only and opening and closing booked balances.
              Importing creates review records only.
            </p>
            <input
              type="file"
              aria-label="Credit CSV"
              disabled={busy}
              accept=".csv,text/csv,.xml,application/xml"
              onChange={(e) => {
                setRows([]);
                setFile(undefined);
                run('preview', e.target.files?.[0]);
              }}
            />
            {!!rows.length && (
              <>
                <div role="status">
                  {rows.length} rows ·{' '}
                  {dirty ? 'Recheck edits before importing' : invalid + ' need correction'}
                </div>
                <div className="overflow-auto max-h-[42vh]">
                  <table className="w-full">
                    <thead>
                      <tr>
                        <th>#</th>
                        {fields.map((k) => (
                          <th key={k}>{k}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.slice(page * 15, page * 15 + 15).map((r, i) => {
                        const index = page * 15 + i;
                        return (
                          <tr key={index}>
                            <td>{index + 2}</td>
                            {fields.map((k) => (
                              <td key={k}>
                                <input
                                  aria-label={k + ' row ' + (index + 2)}
                                  disabled={busy || file?.name.toLowerCase().endsWith('.xml')}
                                  className="min-w-32"
                                  value={r[k]}
                                  onChange={(e) => {
                                    const next = [...rows];
                                    next[index] = { ...r, [k]: e.target.value };
                                    setRows(next);
                                    flag(true);
                                  }}
                                />
                                {k === 'reference' && (
                                  <small className="text-rose-700 dark:text-rose-300">
                                    {r.errors.join(' · ')}
                                  </small>
                                )}
                              </td>
                            ))}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <div className="toolbar">
                  <Button variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>
                    Previous
                  </Button>
                  <span>
                    {page + 1} / {Math.ceil(rows.length / 15)}
                  </span>
                  <Button
                    variant="outline"
                    disabled={(page + 1) * 15 >= rows.length}
                    onClick={() => setPage(page + 1)}
                  >
                    Next
                  </Button>
                  {dirty ? (
                    <Button isLoading={busy} onClick={check}>
                      Recheck rows
                    </Button>
                  ) : (
                    <Button
                      isLoading={busy}
                      disabled={!account || !!invalid}
                      onClick={() => run('upload')}
                    >
                      Import {rows.length} credits
                    </Button>
                  )}
                </div>
              </>
            )}
          </div>
        )}
      </Modal>
    </>
  );
}

type Batch = { id: string; filename: string; statement_start_date: string; total_lines: number };
type Match = {
  line_id: string;
  match_rule_applied?: string;
  suggested_entity_id?: string;
  bank_reference: string;
  amount: string;
  suggested_entity_label?: string;
  match_confidence?: string;
  narrative?: string;
};
function MatchReview({ reload }: { reload: () => void }) {
  const [open, setOpen] = useState(false);
  const [files, setFiles] = useState<Batch[]>([]);
  const [rows, setRows] = useState<Match[]>();
  const [query, search] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [page, setPage] = useState(0);
  async function load(id?: string) {
    setOpen(true);
    setBusy(true);
    setRows(undefined);
    setError('');
    search('');
    setPage(0);
    try {
      if (id) setRows(await apiPost<Match[]>('/bank/batches/' + id + '/match'));
      else setFiles(await apiGet<Batch[]>('/bank/batches'));
    } catch (e) {
      setError(getErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  const filtered =
    rows?.filter((r) =>
      [r.bank_reference, r.narrative, r.suggested_entity_label]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    ) || [];
  return (
    <>
      <Button variant="outline" onClick={() => load()}>
        Review imports
      </Button>
      <Modal
        isOpen={open}
        title="Review bank credits"
        onClose={() => {
          if (!busy) setOpen(false);
        }}
      >
        <div className="work-form">
          {error && <Alert variant="error">{error}</Alert>}
          <label>
            Statement
            <select disabled={busy} defaultValue="" onChange={(e) => load(e.target.value)}>
              <option value="" disabled>
                {files.length ? 'Select statement' : 'No statements'}
              </option>
              {files.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.statement_start_date} · {f.filename} ({f.total_lines})
                </option>
              ))}
            </select>
          </label>
          {busy && <p role="status">Checking records…</p>}
          {rows && (
            <>
              <p>
                Suggestions do not post. Only park a credit after confirming it is absent from the
                ledger. Clear it in Suspense.
              </p>
              <label>
                Find a deposit
                <input
                  type="search"
                  value={query}
                  onChange={(e) => {
                    search(e.target.value);
                    setPage(0);
                  }}
                />
              </label>
              {filtered.slice(page * 10, page * 10 + 10).map((r) => (
                <div key={r.line_id} className="border-b pb-3 break-words">
                  <div className="toolbar">
                    <strong>{r.bank_reference}</strong>
                    <span>ETB {r.amount}</span>
                  </div>
                  <p>{r.narrative}</p>
                  <p className="mt-1 font-medium">
                    {r.suggested_entity_label || 'No candidate'}{' '}
                    {r.match_confidence && ' · score ' + Number(r.match_confidence) + '/100'}
                  </p>
                  <Button
                    disabled={busy}
                    variant="outline"
                    onClick={async () => {
                      const exact = r.match_rule_applied === 'TIER_1_EXACT_REFERENCE';
                      if (
                        !confirm(
                          exact
                            ? 'Link this credit to the existing cash entry without posting again?'
                            : 'Post ETB ' +
                                r.amount +
                                ' for ' +
                                r.bank_reference +
                                ' to cash and suspense?',
                        )
                      )
                        return;
                      setBusy(true);
                      setError('');
                      try {
                        await apiPost(
                          '/bank/imports/' +
                            r.line_id +
                            (exact ? '/link/' + r.suggested_entity_id : '/park'),
                        );
                        setOpen(false);
                        reload();
                      } catch (e) {
                        setError(getErrorMessage(e));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {r.match_rule_applied === 'TIER_1_EXACT_REFERENCE'
                      ? 'Link existing payment'
                      : 'Post to suspense'}
                  </Button>
                </div>
              ))}
              <div className="toolbar">
                <Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>
                  Previous
                </Button>
                {filtered.length} results
                <Button
                  variant="outline"
                  disabled={(page + 1) * 10 >= filtered.length}
                  onClick={() => setPage(page + 1)}
                >
                  Next
                </Button>
              </div>
            </>
          )}
        </div>
      </Modal>
    </>
  );
}
