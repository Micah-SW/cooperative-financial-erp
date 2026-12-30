import { useEffect, useState } from 'react';
import { Wrench } from 'lucide-react';
import { maintenanceApi as api, type MaintenanceWorkOrder as Order } from '../api/maintenance';
import { bankApi } from '../api/bank';
import { getErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { RentalUnitResponse, BankAccountResponse } from '../types';
import { formatMoney } from '../utils/currency';
import { Modal, Button, Alert } from './ui';

export function WorkOrders({ propertyId, units }: { propertyId: string; units: RentalUnitResponse[] }) {
  const { user } = useAuth();
  const write = ['ADMIN', 'TREASURER', 'OFFICER'].includes(user?.role || '');
  const [rows, setRows] = useState<Order[]>();
  const [banks, setBanks] = useState<BankAccountResponse[]>([]);
  const [task, choose] = useState<'create' | Order>();
  const [busy, setBusy] = useState(false);
  const [revision, refresh] = useState(0);
  const [error, setError] = useState('');
  const [problem, setProblem] = useState('');
  const [all, showAll] = useState(false);
  useEffect(() => {
    let active = true;
    setError('');
    api
      .getWorkOrders(propertyId)
      .then((data) => {
        if (active) setRows(data);
      })
      .catch((e) => {
        if (active) setError(getErrorMessage(e));
      });
    return () => {
      active = false;
    };
  }, [propertyId, revision]);
  const open = (order: Order | 'create') => {
    setProblem('');
    choose(order);
    if (order !== 'create' && order.status !== 'REPORTED')
      bankApi
        .listBankAccounts()
        .then(setBanks)
        .catch((e) => setProblem(getErrorMessage(e)));
  };
  const visible = rows?.filter((r) => all || !['COMPLETED', 'CANCELLED'].includes(r.status));
  return (
    <section className="desk-panel">
      <div className="toolbar">
        <h2 className="flex items-center gap-2 font-semibold">
          <Wrench size={18} />
          Maintenance
        </h2>
        <div className="toolbar">
          <Button size="sm" variant="outline" onClick={() => showAll(!all)}>
            {all ? 'Open only' : 'Include closed'}
          </Button>
          {write && (
            <Button size="sm" onClick={() => open('create')}>
              New work order
            </Button>
          )}
        </div>
      </div>
      {error ? (
        <Alert variant="error">
          {error} <button onClick={() => refresh((v) => v + 1)}>Retry</button>
        </Alert>
      ) : !visible ? (
        <p role="status">Loading…</p>
      ) : !visible.length ? (
        <p className="mt-4 text-sm">No {all ? '' : 'open '}work orders for this property.</p>
      ) : (
        visible.map((r) => (
          <div key={r.id} className="toolbar border-t mt-4 pt-4 text-sm">
            <div>
              <p className="font-semibold">
                {r.work_order_number} · {r.title}
              </p>
              <p>
                {r.priority} · {r.status} · {r.contractor_name || r.category}
              </p>
              <details className="mt-1">
                <summary className="cursor-pointer">Details</summary>
                <p className="break-words">{r.description}</p>
                {r.contractor_phone}
              </details>
            </div>
            <span>
              {r.status === 'COMPLETED' ? 'Paid' : 'Estimate'}{' '}
              {formatMoney(r.status === 'COMPLETED' ? r.actual_cost : r.estimated_cost)}
            </span>
            {r.status === 'REPORTED' &&
              ['ADMIN', 'TREASURER'].includes(user?.role || '') &&
              user?.id !== r.created_by && (
                <Button size="sm" variant="outline" onClick={() => open(r)}>
                  Review
                </Button>
              )}
            {write && ['APPROVED', 'IN_PROGRESS'].includes(r.status) && (
              <Button size="sm" onClick={() => open(r)}>
                Complete work
              </Button>
            )}
          </div>
        ))
      )}
      <Modal
        isOpen={!!task}
        onClose={() => {
          if (!busy) choose(undefined);
        }}
        title={
          !task || task === 'create' ? 'New work order' : task.work_order_number + ' · ' + task.title
        }
      >
        {task && (
          <form
            className="work-form"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const val = (key: string) => String(f.get(key) || '').trim();
              setBusy(true);
              setProblem('');
              try {
                if (task === 'create')
                  await api.createWorkOrder({
                    property_id: propertyId,
                    title: val('title'),
                    description: val('description'),
                    category: val('category') as Order['category'],
                    priority: val('priority') as Order['priority'],
                    estimated_cost: val('estimate'),
                    rental_unit_id: val('unit') || undefined,
                    contractor_name: val('vendor') || undefined,
                    contractor_phone: val('phone') || undefined,
                  });
                else if (task.status === 'REPORTED') await api.approveWorkOrder(task.id);
                else
                  await api.completeWorkOrder(task.id, {
                    actual_cost: val('cost'),
                    bank_account_id: val('bank'),
                    notes: val('notes'),
                  });
                choose(undefined);
                refresh((v) => v + 1);
              } catch (e) {
                setProblem(getErrorMessage(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            {problem && <Alert variant="error">{problem}</Alert>}
            {task === 'create' ? (
              <>
                <label>
                  Work required
                  <input required minLength={2} name="title" maxLength={150} />
                </label>
                <label>
                  Location
                  <select name="unit">
                    <option value="">Whole property</option>
                    {units.map((u) => (
                      <option key={u.id} value={u.id}>
                        Unit {u.unit_number}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="grid sm:grid-cols-2 gap-3">
                  <label>
                    Category
                    <select name="category" required>
                      <option value="">Select category</option>
                      {[
                        'PLUMBING',
                        'ELECTRICAL',
                        'HVAC',
                        'STRUCTURAL',
                        'PAINTING',
                        'CLEANING',
                        'OTHER',
                      ].map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Priority
                    <select name="priority" defaultValue="MEDIUM">
                      {['LOW', 'MEDIUM', 'HIGH', 'EMERGENCY'].map((p) => (
                        <option key={p}>{p}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Contractor
                    <input name="vendor" maxLength={100} />
                  </label>
                  <label>
                    Phone
                    <input name="phone" type="tel" maxLength={20} />
                  </label>
                </div>
                <label>
                  Scope
                  <textarea required minLength={2} name="description" />
                </label>
                <label>
                  Estimated cost (ETB)
                  <input required type="number" min="0" step="0.01" name="estimate" />
                </label>
              </>
            ) : (
              <>
                <p>{task.description}</p>
                <strong>
                  Estimate {formatMoney(task.estimated_cost)} · {task.contractor_name}
                </strong>
                {task.status !== 'REPORTED' && (
                  <>
                    <label>
                      Actual cost (ETB)
                      <input required name="cost" type="number" min="0" step="0.01" />
                    </label>
                    <label>
                      Pay from
                      <select name="bank" required>
                        <option value="">Select bank</option>
                        {banks
                          .filter((b) => b.is_active)
                          .map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.bank_name} · {b.account_number.slice(-4)}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      Completion notes
                      <textarea name="notes" />
                    </label>
                    <label>
                      <span>
                        <input type="checkbox" required /> I verified the work and authorize posting the
                        expense and payment.
                      </span>
                    </label>
                  </>
                )}
              </>
            )}
            <Button isLoading={busy} type="submit">
              {task === 'create'
                ? 'Submit for approval'
                : task.status === 'REPORTED'
                  ? 'Approve work order'
                  : 'Complete and post'}
            </Button>
          </form>
        )}
      </Modal>
    </section>
  );
}
