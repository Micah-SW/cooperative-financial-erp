import { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import {
  projectPhasesApi as api,
  type ProjectPhase,
  type ContractorContract,
  type ContractorRetention,
  type ProjectMilestone,
} from '../api/projectPhases';
import { bankApi } from '../api/bank';
import { getErrorMessage } from '../api/client';
import type { BankAccountResponse } from '../types';
import { formatMoney } from '../utils/currency';
import { Modal, Alert, Button } from './ui';
type Action = 'Phase' | 'Contract' | 'Milestone' | 'Certify' | 'Disburse' | 'Release';
export function ProjectDelivery({ id, name, reload }: { id: string; name: string; reload: () => void }) {
  const { user } = useAuth();
  const pay = ['ADMIN', 'TREASURER'].includes(user?.role || '');
  const write = pay || user?.role === 'OFFICER';
  const [open, toggle] = useState(false);
  const [phases, setPhases] = useState<ProjectPhase[]>([]);
  const [contracts, setContracts] = useState<ContractorContract[]>([]);
  const [contract, pick] = useState('');
  const [milestones, setMilestones] = useState<ProjectMilestone[]>([]);
  const [holds, setHolds] = useState<ContractorRetention[]>([]);
  const [banks, setBanks] = useState<BankAccountResponse[]>([]);
  const [action, choose] = useState<Action>();
  const [target, setTarget] = useState('');
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [revision, refresh] = useState(0);
  const [posted, setPosted] = useState(false);
  const selected = contracts.find((c) => c.id === contract);
  const close = () => {
    if (!working) {
      toggle(false);
      choose(undefined);
      setError('');
      if (posted) {
        setPosted(false);
        reload();
      }
    }
  };
  useEffect(() => {
    if (!open) return;
    let current = true;
    setBusy(true);
    setError('');
    Promise.all([
      api.getPhases(id),
      api.getContracts(id),
      contract ? api.getMilestones(contract) : [],
      contract && (write || user?.role === 'AUDITOR') ? api.getRetentions(contract) : [],
      pay ? bankApi.listBankAccounts() : [],
    ])
      .then(([p, c, m, h, b]) => {
        if (current) {
          setPhases(p);
          setContracts(c);
          setMilestones(m);
          setHolds(h.filter((v) => v.contract_id === contract));
          setBanks(b.filter((a) => a.is_active));
        }
      })
      .catch((e) => {
        if (current) setError(getErrorMessage(e));
      })
      .finally(() => {
        if (current) setBusy(false);
      });
    return () => {
      current = false;
    };
  }, [open, id, revision, contract, pay, write, user?.role]);
  const start = (a: Action, t = '') => {
    setTarget(t);
    choose(a);
    setError('');
  };
  const today = new Date().toISOString().slice(0, 10);
  const field = (label: string, key: string, type = 'text', min = '0.01') => (
    <label>
      {label}
      <input
        name={key}
        required
        type={type}
        min={type === 'number' ? min : undefined}
        step={type === 'number' ? (key === 'sequence' ? '1' : '0.01') : undefined}
        maxLength={type === 'text' ? 150 : undefined}
      />
    </label>
  );
  const payRow = milestones.find((m) => m.id === target);
  const hold = holds.find((h) => h.id === target);
  return (
    <>
      <Button size="sm" variant="outline" onClick={() => toggle(true)}>
        Contracts
      </Button>
      <Modal isOpen={open} onClose={close} title={name + ' · ' + (action || 'Delivery')} maxWidth="2xl">
        {error && (
          <Alert variant="error">
            {error} {!action && <button onClick={() => refresh((n) => n + 1)}>Retry</button>}
          </Alert>
        )}
        {busy ? (
          <p role="status">Loading project…</p>
        ) : action ? (
          <form
            className="work-form"
            onSubmit={async (e) => {
              e.preventDefault();
              setWorking(true);
              setError('');
              const f = new FormData(e.currentTarget);
              const v = (key: string) => String(f.get(key) || '').trim();
              try {
                switch (action) {
                  case 'Phase':
                    await api.createPhase(id, {
                      phase_number: Number(v('sequence')),
                      name: v('name'),
                      budget: v('amount'),
                      start_date: v('date'),
                    });
                    break;
                  case 'Contract': {
                    const row = await api.createContract(id, {
                      contract_number: v('number'),
                      contractor_name: v('name'),
                      contractor_tin: v('tin'),
                      contractor_phone: v('phone'),
                      scope_of_work: v('scope'),
                      total_contract_value: v('amount'),
                      retention_pct: v('rate'),
                      signed_date: v('date'),
                      phase_id: v('phase') || undefined,
                    });
                    pick(row.id);
                    break;
                  }
                  case 'Milestone':
                    await api.createMilestone(contract, {
                      milestone_number: Number(v('sequence')),
                      title: v('name'),
                      deliverable_description: v('scope'),
                      gross_amount: v('amount'),
                    });
                    break;
                  case 'Certify':
                    await api.certifyMilestone(target, {
                      engineer_certificate_ref: v('ref'),
                      certified_by: v('name'),
                    });
                    break;
                  case 'Disburse':
                    await api.disburseMilestone(target, v('bank'));
                    setPosted(true);
                    break;
                  case 'Release':
                    await api.releaseRetention(target, v('bank'), v('notes'));
                    setPosted(true);
                    break;
                }
                choose(undefined);
                refresh((n) => n + 1);
              } catch (e) {
                setError(getErrorMessage(e));
              } finally {
                setWorking(false);
              }
            }}
          >
            {action === 'Phase' && (
              <>
                {field('Phase number', 'sequence', 'number', '1')}
                {field('Phase name', 'name')}
                {field('Budget (ETB)', 'amount', 'number')}
                {field('Start date', 'date', 'date')}
              </>
            )}
            {action === 'Contract' && (
              <>
                <label>
                  Phase
                  <select name="phase">
                    <option value="">Project-wide</option>
                    {phases.map((p) => (
                      <option value={p.id} key={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="grid sm:grid-cols-2 gap-3">
                  {field('Contract number', 'number')}
                  {field('Contractor', 'name')}
                  {field('Tax ID', 'tin')}
                  {field('Phone', 'phone', 'tel')}
                  {field('Contract value (ETB)', 'amount', 'number')}
                  {field('Retention (%)', 'rate', 'number', '0')}
                </div>
                {field('Date signed', 'date', 'date')}
                <label>
                  Scope of work
                  <textarea required name="scope" />
                </label>
              </>
            )}
            {action === 'Milestone' && (
              <>
                {field('Milestone number', 'sequence', 'number', '1')}
                {field('Title', 'name')}
                <label>
                  Deliverable
                  <textarea required name="scope" />
                </label>
                {field('Gross value (ETB)', 'amount', 'number')}
              </>
            )}
            {action === 'Certify' && (
              <>
                <strong>
                  {payRow?.title} · {formatMoney(payRow?.gross_amount || '0')}
                </strong>
                <p>{payRow?.deliverable_description}</p>
                {field('Engineer', 'name')}
                {field('Certificate reference', 'ref')}
              </>
            )}
            {(action === 'Disburse' || action === 'Release') && (
              <>
                <strong>
                  {selected?.contractor_name} ·{' '}
                  {formatMoney(payRow?.net_payable_amount || hold?.retention_amount || '0')}
                </strong>
                {payRow && (
                  <p>
                    {payRow.title} · {payRow.engineer_certificate_ref} · Retain{' '}
                    {formatMoney(payRow.retention_amount)}
                  </p>
                )}
                {hold && field('Release authorization', 'notes')}
                <label>
                  Pay from
                  <select required name="bank">
                    <option value="">Select account</option>
                    {banks.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.bank_name} · {b.account_number.slice(-4)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>
                    <input type="checkbox" required /> I verified the supporting records and authorize
                    posting this payment.
                  </span>
                </label>
              </>
            )}
            <div className="toolbar">
              <Button
                type="button"
                disabled={working}
                variant="outline"
                onClick={() => {
                  choose(undefined);
                  setError('');
                }}
              >
                Back
              </Button>
              <Button type="submit" isLoading={working}>
                {['Phase', 'Contract', 'Milestone'].includes(action)
                  ? 'Save ' + action.toLowerCase()
                  : action}
              </Button>
            </div>
          </form>
        ) : (
          !error && (
            <div className="work-form">
              <div className="toolbar">
                <strong>Phases</strong>
                {write && (
                  <Button variant="outline" size="sm" onClick={() => start('Phase')}>
                    New phase
                  </Button>
                )}
              </div>
              {phases.map((p) => (
                <div className="toolbar" key={p.id}>
                  <span>
                    {p.phase_number} · {p.name}
                  </span>
                  <span>
                    {formatMoney(p.spent)} of {formatMoney(p.budget)}
                  </span>
                </div>
              ))}
              <div className="toolbar">
                <strong>Contracts</strong>
                {write && (
                  <Button size="sm" variant="outline" onClick={() => start('Contract')}>
                    New contract
                  </Button>
                )}
              </div>
              <select aria-label="Contract" value={contract} onChange={(e) => pick(e.target.value)}>
                <option value="">{contracts.length ? 'Choose a contract' : 'No contracts yet'}</option>
                {contracts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.contract_number} · {c.contractor_name}
                  </option>
                ))}
              </select>
              {selected && (
                <>
                  <p>{selected.scope_of_work}</p>
                  <p>
                    {formatMoney(selected.total_contract_value)} · {selected.retention_pct}% retention
                  </p>
                  <div className="toolbar">
                    <strong>Milestones</strong>
                    {write && (
                      <Button size="sm" onClick={() => start('Milestone')}>
                        New milestone
                      </Button>
                    )}
                  </div>
                  {milestones.map((m) => (
                    <div key={m.id} className="toolbar border-t pt-3">
                      <span>
                        {m.title} · {formatMoney(m.gross_amount)} · {m.status}
                      </span>
                      {write && m.status === 'PENDING' && (
                        <Button size="sm" variant="outline" onClick={() => start('Certify', m.id)}>
                          Certify
                        </Button>
                      )}
                      {pay && m.status === 'CERTIFIED' && (
                        <Button size="sm" onClick={() => start('Disburse', m.id)}>
                          Pay contractor
                        </Button>
                      )}
                    </div>
                  ))}
                  {holds.map((h) => (
                    <div className="toolbar" key={h.id}>
                      Retention {formatMoney(h.retention_amount)} · {h.status} · {h.release_due_date}
                      {pay && h.status === 'HELD' && h.release_due_date <= today && (
                        <Button size="sm" onClick={() => start('Release', h.id)}>
                          Release
                        </Button>
                      )}
                    </div>
                  ))}
                </>
              )}
            </div>
          )
        )}
      </Modal>
    </>
  );
}
