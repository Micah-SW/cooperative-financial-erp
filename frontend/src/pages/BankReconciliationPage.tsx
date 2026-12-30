import { useLanguage } from '../context/LanguageContext';
import { BankImport } from '../components/BankImport';
import { useAuth } from '../context/AuthContext';
import React, { useEffect, useState, useCallback } from 'react';
import { bankApi, membersApi, propertiesApi } from '../api';
import {
  BankAccountResponse,
  MemberSummary,
  PropertyResponse,
  RentalUnitResponse,
  SuspenseDepositCreate,
  SuspenseDepositResponse,
  SuspenseReconcileRequest,
} from '../types';
import { useToast } from '../context/ToastContext';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  Modal,
  KpiCard,
  FormField,
  MoneyInput,
  MoneyDisplay,
  DateDisplay,
  DualDatePicker,
  Alert,
  LoadingSpinner,
} from '../components/ui';
import { Landmark, Plus, ArrowRight, ShieldCheck, CheckCircle2, Building2, User } from 'lucide-react';
import { apiGet,getErrorMessage } from '../api/client';

export const BankReconciliationPage: React.FC = () => {
  const { language } = useLanguage();
  const { user } = useAuth();
  const { toast } = useToast();
  const [bankAccounts, setBankAccounts] = useState<BankAccountResponse[]>([]);
  const [suspenseLines, setSuspenseLines] = useState<SuspenseDepositResponse[]>([]);
  const [members, setMembers] = useState<MemberSummary[]>([]);
  const [properties, setProperties] = useState<PropertyResponse[]>([]);

  const kpis = React.useMemo(() => {
    const parked = suspenseLines.filter((line) => line.status === 'SUSPENSE');
    const totalSuspenseAmt = parked.reduce((acc, curr) => acc + (parseFloat(curr.amount) || 0), 0);
    return {
      suspenseTotal: totalSuspenseAmt.toFixed(2),
      suspenseCount: parked.length,
      accountsCount: bankAccounts.length,
    };
  }, [suspenseLines, bankAccounts]);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Park Suspense Deposit Modal
  const [parkModalOpen, setParkModalOpen] = useState(false);
  const [parkSubmitting, setParkSubmitting] = useState(false);
  const [parkError, setParkError] = useState<string | null>(null);
  const [parkData, setParkData] = useState<SuspenseDepositCreate>({
    bank_reference: '',
    amount: '',
    statement_date: new Date().toISOString().split('T')[0],
    narrative: '',
  });

  // Reconcile Modal State
  const [reconcileModalOpen, setReconcileModalOpen] = useState(false);
  const [reconcileTarget, setReconcileTarget] = useState<SuspenseDepositResponse | null>(null);
  const [reconcileType, setReconcileType] = useState<'MEMBER' | 'PROPERTY'>('MEMBER');
  const [reconcileSubmitting, setReconcileSubmitting] = useState(false);
  const [reconcileError, setReconcileError] = useState<string | null>(null);

  // Reconcile Form State
  const [selectedMemberId, setSelectedMemberId] = useState('');
  const [splitMember, setSplitMember] = useState('');
  const [dues,setDues]=useState<{refundable:string,operating:string}>()
  useEffect(()=>{apiGet<{refundable:string,operating:string}>('/contributions/summary').then(setDues).catch(()=>setDues(undefined))},[])
  const [splitOperating, setSplitOperating] = useState('');
  const [selectedPropertyId, setSelectedPropertyId] = useState('');
  const [units, setUnits] = useState<RentalUnitResponse[]>([]);
  const [selectedUnitId, setSelectedUnitId] = useState('');
  const [tenantName, setTenantName] = useState('');
  const [slipNumber, setSlipNumber] = useState('');
  const [reconcileNotes, setReconcileNotes] = useState('');

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [accs, susp, mems, props] = await Promise.all([
        bankApi.listBankAccounts(),
        bankApi.listSuspense(),
        membersApi.directory(),
        propertiesApi.listProperties({ per_page: 50 }),
      ]);
      setBankAccounts(accs);
      setSuspenseLines(susp);
      setMembers(mems.items);
      setProperties(props.items);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Load units when property changes in modal
  useEffect(() => {
    let active = true;
    setUnits([]);
    setSelectedUnitId('');
    setTenantName('');
    if (selectedPropertyId)
      propertiesApi
        .listUnits(selectedPropertyId)
        .then((data) => {
          if (active) setUnits(data);
        })
        .catch((error) => {
          if (active) setReconcileError(getErrorMessage(error));
        });
    return () => {
      active = false;
    };
  }, [selectedPropertyId]);

  const handleParkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setParkSubmitting(true);
    setParkError(null);
    try {
      await bankApi.parkSuspenseDeposit(parkData);
      setParkModalOpen(false);
      setParkData({
        bank_reference: '',
        amount: '',
        statement_date: new Date().toISOString().split('T')[0],
        narrative: '',
      });
      loadData();
    } catch (err: unknown) {
      setParkError(getErrorMessage(err));
    } finally {
      setParkSubmitting(false);
    }
  };

  const openReconcileModal = (line: SuspenseDepositResponse) => {
    setReconcileTarget(line);
    const cents=(value:string)=>{const [n,part='']=value.split('.');return Number(n+part.padEnd(2,'0'))}
    const standard=dues?.refundable && dues?.operating && cents(line.amount)===cents(dues.refundable)+cents(dues.operating)
    setSplitMember(standard?dues.refundable:'')
    setSplitOperating(standard?dues.operating:'')
    setSlipNumber('');
    setReconcileError(null);
    setReconcileNotes('');
    setSelectedMemberId('');
    setSelectedPropertyId('');
    setSelectedUnitId('');
    setTenantName('');
    setReconcileModalOpen(true);
  };

  const handleReconcileSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reconcileTarget) return;
    setReconcileSubmitting(true);
    setReconcileError(null);

    const payload: SuspenseReconcileRequest = {
      resolved_by_slip: slipNumber,
      notes: reconcileNotes,
    };

    if (reconcileType === 'MEMBER') {
      payload.member_id = selectedMemberId;
      payload.split_member_amount = splitMember;
      payload.split_operating_amount = splitOperating;
    } else {
      payload.property_id = selectedPropertyId;
      payload.unit_id = selectedUnitId;
      payload.tenant_name = tenantName;
    }

    try {
      await bankApi.reconcileSuspense(reconcileTarget.id, payload);
      toast.success('Suspense transaction cleared and posted successfully.');
      setReconcileModalOpen(false);
      setReconcileTarget(null);
      loadData();
    } catch (err: unknown) {
      const msg = getErrorMessage(err);
      setReconcileError(msg);
      toast.error(msg);
    } finally {
      setReconcileSubmitting(false);
    }
  };

  if (isLoading) {
    return (
      <LoadingSpinner size="lg" text="Loading bank statement lines and suspense holding ledger..." />
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <Landmark className="h-6 w-6 text-emerald-600" />
            {language === 'am' ? 'የባንክ ማስታረቂያ' : 'Bank reconciliation'}
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            {language === 'am'
              ? 'የባንክ ገቢዎችን ይጫኑና ያልተለዩ ተቀማጮችን ይመርምሩ።'
              : 'Import credits and investigate unmatched deposits.'}
          </p>
        </div>

        {user?.role !== 'AUDITOR' && (
          <div className="flex gap-2 flex-wrap">
            <BankImport accounts={bankAccounts} reload={loadData} />
            <Button variant="primary" onClick={() => setParkModalOpen(true)} className="gap-2">
              <Plus className="h-4 w-4" />
              Park deposit
            </Button>
          </div>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Institutional KPI Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Active Bank Accounts"
          value={kpis.accountsCount}
          icon={Landmark}
          variant="default"
          subtitle="Registered bank accounts"
        />
        <KpiCard
          title="Suspense Holding (GL 2090)"
          value={`ETB ${parseFloat(kpis.suspenseTotal).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={Landmark}
          variant="warning"
          subtitle="Unidentified inflows parked"
        />
        <KpiCard
          title="Unreferenced Items Count"
          value={kpis.suspenseCount}
          icon={ShieldCheck}
          variant="default"
          subtitle="Awaiting slip deposit matching"
        />
        <KpiCard
          title="Reconciliation Protocol"
          value="Phase 1 & 2"
          icon={CheckCircle2}
          variant="success"
          subtitle="Double-entry clearing active"
        />
      </div>

      {/* Active Bank Accounts Summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {bankAccounts.map((acc) => (
          <Card key={acc.id} className="bg-slate-900 text-white border-slate-800">
            <CardContent className="p-5">
              <div className="flex items-center justify-between text-xs font-semibold text-emerald-400">
                <span>
                  {acc.bank_name} ({acc.branch})
                </span>
                <span className="h-2 w-2 rounded-full bg-emerald-400"></span>
              </div>
              <div className="text-lg font-bold font-mono tracking-wider mt-2">{acc.account_number}</div>
              <p className="text-xs text-slate-400 mt-1">Holder: {acc.account_holder}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Suspense Records Table */}
      <Card>
        <CardHeader>
          <CardTitle>Statement activity ({suspenseLines.length} Inflows)</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-gray-700">
              <thead className="bg-gray-50 border-b border-gray-200 uppercase font-semibold text-gray-600">
                <tr>
                  <th className="px-5 py-3">Statement Date</th>
                  <th className="px-5 py-3 font-mono">Bank Reference</th>
                  <th className="px-5 py-3 text-right">Inflow Amount</th>
                  <th className="px-5 py-3">Bank Narrative</th>
                  <th className="px-5 py-3 text-center">Status</th>
                  <th className="px-5 py-3">Resolution Detail</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 font-mono">
                {suspenseLines.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-5 py-8 text-center text-gray-400 font-sans">
                      No statement lines to show.
                    </td>
                  </tr>
                ) : (
                  suspenseLines.map((line) => (
                    <tr key={line.id} className="hover:bg-gray-50 font-sans">
                      <td className="px-5 py-3.5">
                        <DateDisplay date={line.statement_date} />
                      </td>
                      <td className="px-5 py-3.5 font-mono font-semibold text-gray-900">
                        {line.bank_reference}
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono font-bold text-gray-900">
                        <MoneyDisplay amount={line.amount} />
                      </td>
                      <td className="px-5 py-3.5 text-xs text-gray-500 truncate max-w-xs">
                        {line.narrative || '—'}
                      </td>
                      <td className="px-5 py-3.5 text-center">
                        <Badge status={line.status} />
                      </td>
                      <td className="px-5 py-3.5 text-xs text-gray-600">
                        {line.status === 'RECONCILED' ? (
                          <div className="flex items-center gap-1 text-emerald-700 font-medium">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            To {line.reconciled_to_type || 'Account'} (Slip:{' '}
                            {line.resolved_by_slip || 'N/A'})
                          </div>
                        ) : (
                          <span className="text-amber-700 font-medium">
                            {line.status === 'SUSPENSE'
                              ? 'Parked in 2090'
                              : line.status === 'MATCHED'
                                ? 'Allocated'
                                : 'Awaiting match'}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        {line.status === 'SUSPENSE' &&
                        ['ADMIN', 'OFFICER', 'TREASURER'].includes(user?.role || '') ? (
                          <Button
                            size="sm"
                            variant="primary"
                            className="px-2.5 py-1 text-xs gap-1"
                            onClick={() => openReconcileModal(line)}
                          >
                            Reconcile <ArrowRight className="h-3 w-3" />
                          </Button>
                        ) : (
                          <span className="text-gray-400 text-xs">—</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Park Suspense Deposit Modal */}
      <Modal
        isOpen={parkModalOpen}
        onClose={() => setParkModalOpen(false)}
        title="Park Unidentified Bank Inflow (Account 2090)"
        maxWidth="md"
      >
        {parkError && (
          <Alert variant="error" className="mb-4">
            {parkError}
          </Alert>
        )}

        <form onSubmit={handleParkSubmit} className="space-y-4">
          <FormField label="Bank Reference # (Deposit / Check / Telebirr)" required>
            <input
              type="text"
              required
              value={parkData.bank_reference}
              onChange={(e) => setParkData({ ...parkData, bank_reference: e.target.value })}
              placeholder="e.g. CBE-TXN-99882211"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
            />
          </FormField>

          <FormField label="Deposit Amount (ETB)" required>
            <MoneyInput
              value={parkData.amount}
              onChange={(val) => setParkData({ ...parkData, amount: val })}
              placeholder="0.00"
              required
            />
          </FormField>

          <FormField label="Statement Effective Date" required>
            <DualDatePicker
              value={parkData.statement_date || ''}
              onChange={(d) => setParkData({ ...parkData, statement_date: d })}
            />
          </FormField>

          <FormField label="Bank Statement Narrative / Remarks">
            <input
              type="text"
              value={parkData.narrative || ''}
              onChange={(e) => setParkData({ ...parkData, narrative: e.target.value })}
              placeholder="e.g. Inflow from ATM / Branch 102 deposit without member ID"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs text-gray-700">
            <strong>Ledger Posting:</strong> Debit 1010 (Bank Control) / Credit 2090 (Suspense Account).
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setParkModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={parkSubmitting}>
              Park in Suspense Queue
            </Button>
          </div>
        </form>
      </Modal>

      {/* Reconcile Suspense Modal */}
      <Modal
        isOpen={reconcileModalOpen}
        onClose={() => setReconcileModalOpen(false)}
        title="Resolve & Reconcile Suspense Inflow"
        maxWidth="lg"
      >
        {reconcileError && (
          <Alert variant="error" className="mb-4">
            {reconcileError}
          </Alert>
        )}

        {reconcileTarget && (
          <form onSubmit={handleReconcileSubmit} className="space-y-4">
            <div className="p-3 bg-gray-50 border border-gray-200 rounded-xl flex items-center justify-between text-xs">
              <div>
                <span className="text-gray-500 block">Bank Reference:</span>
                <span className="font-mono font-bold text-gray-900">
                  {reconcileTarget.bank_reference}
                </span>
              </div>
              <div className="text-right">
                <span className="text-gray-500 block">Inflow Amount:</span>
                <span className="font-mono font-bold text-emerald-700 text-sm">
                  <MoneyDisplay amount={reconcileTarget.amount} />
                </span>
              </div>
            </div>

            {/* Target Type Selector */}
            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-gray-700 uppercase">
                Reconciliation Target
              </label>
              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => setReconcileType('MEMBER')}
                  className={`p-3 rounded-xl border text-left flex items-center gap-3 transition-colors ${
                    reconcileType === 'MEMBER'
                      ? 'border-emerald-600 bg-emerald-50 text-emerald-950 font-semibold'
                      : 'border-gray-200 hover:bg-gray-50 text-gray-700'
                  }`}
                >
                  <User className="h-5 w-5 text-emerald-600 shrink-0" />
                  <div>
                    <p className="text-xs font-bold">Member Monthly Contribution</p>
                    <p className="text-[11px] text-gray-500 font-normal">
                      Splits to 2010 Savings & 4010 Operating
                    </p>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => setReconcileType('PROPERTY')}
                  className={`p-3 rounded-xl border text-left flex items-center gap-3 transition-colors ${
                    reconcileType === 'PROPERTY'
                      ? 'border-emerald-600 bg-emerald-50 text-emerald-950 font-semibold'
                      : 'border-gray-200 hover:bg-gray-50 text-gray-700'
                  }`}
                >
                  <Building2 className="h-5 w-5 text-emerald-600 shrink-0" />
                  <div>
                    <p className="text-xs font-bold">Commercial Property Tenant</p>
                    <p className="text-[11px] text-gray-500 font-normal">
                      Credits 100% to 4020 Rental Revenue
                    </p>
                  </div>
                </button>
              </div>
            </div>

            {/* Target Specific Fields */}
            {reconcileType === 'MEMBER' ? (
              <div className="space-y-4 p-4 bg-emerald-50/50 rounded-xl border border-emerald-100">
                <FormField label="Select Member" required>
                  <select
                    value={selectedMemberId}
                    onChange={(e) => setSelectedMemberId(e.target.value)}
                    className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                    required
                  >
                    <option value="">Select member</option>
                    {members.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.member_number} - {m.full_name} ({m.phone})
                      </option>
                    ))}
                  </select>
                </FormField>

                <div className="grid grid-cols-2 gap-4">
                  <FormField label="Member Savings (Account 2010)" required>
                    <MoneyInput value={splitMember} onChange={(val) => setSplitMember(val)} required />
                  </FormField>
                  <FormField label="Operating Fee (Account 4010)" required>
                    <MoneyInput
                      value={splitOperating}
                      onChange={(val) => setSplitOperating(val)}
                      required
                    />
                  </FormField>
                </div>
              </div>
            ) : (
              <div className="space-y-4 p-4 bg-sky-50/50 rounded-xl border border-sky-100">
                <div className="grid grid-cols-2 gap-4">
                  <FormField label="Commercial Property" required>
                    <select
                      value={selectedPropertyId}
                      onChange={(e) => setSelectedPropertyId(e.target.value)}
                      className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                      required
                    >
                      <option value="">Select property</option>
                      {properties.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </FormField>

                  <FormField label="Rental Unit" required>
                    <select
                      value={selectedUnitId}
                      onChange={(e) => {
                        setSelectedUnitId(e.target.value);
                        setTenantName(units.find((u) => u.id === e.target.value)?.tenant_name || '');
                      }}
                      className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                      required
                    >
                      <option value="">Select unit</option>
                      {units.map((u) => (
                        <option key={u.id} value={u.id}>
                          Unit {u.unit_number} (Rent: {u.monthly_rent} ETB)
                        </option>
                      ))}
                    </select>
                  </FormField>
                </div>

                <FormField label="Tenant Name" required>
                  <input
                    type="text"
                    required
                    value={tenantName}
                    onChange={(e) => setTenantName(e.target.value)}
                    placeholder="e.g. Birtukan Mideksa - Shop 102"
                    className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                  />
                </FormField>
              </div>
            )}

            <FormField label="Physical Verified Deposit Slip Reference" required>
              <input
                type="text"
                required
                value={slipNumber}
                onChange={(e) => setSlipNumber(e.target.value)}
                placeholder="e.g. SLIP-CBE-20261028-091"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
              />
            </FormField>

            <FormField label="Reconciliation Notes">
              <input
                type="text"
                value={reconcileNotes}
                onChange={(e) => setReconcileNotes(e.target.value)}
                placeholder="Physical slip checked and cross-referenced with bank statement"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              />
            </FormField>

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
              <Button type="button" variant="outline" onClick={() => setReconcileModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" isLoading={reconcileSubmitting}>
                Clear Account 2090 & Post Journal
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
