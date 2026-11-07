import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { expensesApi, fundsApi, bankApi } from '../api';
import {
  BankAccountResponse,
  ExpenseCategory,
  ExpenseCreate,
  ExpenseResponse,
  FundResponse,
  PaginatedResult,
} from '../types';
import {
  Button,
  DataTable,
  Badge,
  Modal,
  KpiCard,
  FormField,
  MoneyInput,
  MoneyDisplay,
  DateDisplay,
  DualDatePicker,
  Alert,
  MakerCheckerBadge,
} from '../components/ui';
import {
  Receipt,
  Plus,
  CheckCircle,
  XCircle,
  CreditCard,
  ShieldAlert,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const ExpensesPage: React.FC = () => {
  const { user } = useAuth();
  const { toast } = useToast();
  const canApprove =
    user?.role === 'ADMIN' || user?.role === 'OFFICER' || user?.role === 'TREASURER';
  const canDisburse =
    user?.role === 'ADMIN' || user?.role === 'CASHIER' || user?.role === 'TREASURER';

  const [expensesData, setExpensesData] = useState<PaginatedResult<ExpenseResponse>>({
    items: [],
    total: 0,
    page: 1,
    per_page: 25,
    pages: 1,
  });

  const kpis = useMemo(() => {
    const pending = expensesData.items.filter((e) => e.status === 'SUBMITTED');
    const approved = expensesData.items.filter((e) => e.status === 'APPROVED');
    const disbursed = expensesData.items.filter((e) => e.status === 'DISBURSED');
    const totalDisbursedAmt = disbursed.reduce((acc, curr) => acc + (parseFloat(curr.amount) || 0), 0);

    return {
      pendingCount: pending.length,
      approvedCount: approved.length,
      disbursedCount: disbursed.length,
      totalDisbursed: totalDisbursedAmt.toFixed(2),
    };
  }, [expensesData.items]);
  const [funds, setFunds] = useState<FundResponse[]>([]);
  const [bankAccounts, setBankAccounts] = useState<BankAccountResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [categoryFilter, setCategoryFilter] = useState<ExpenseCategory | ''>('');
  const [currentPage, setCurrentPage] = useState(1);

  // Create Modal State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createForm, setCreateForm] = useState<ExpenseCreate>({
    category: 'ADMINISTRATIVE',
    vendor: '',
    amount: '',
    expense_date: new Date().toISOString().split('T')[0],
    description: '',
    receipt_reference: '',
    fund_id: '',
  });

  // Reject Modal State
  const [isRejectModalOpen, setIsRejectModalOpen] = useState(false);
  const [rejectTarget, setRejectTarget] = useState<ExpenseResponse | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [rejectSubmitting, setRejectSubmitting] = useState(false);
  const [rejectError, setRejectError] = useState<string | null>(null);

  // Disburse Modal State
  const [isDisburseModalOpen, setIsDisburseModalOpen] = useState(false);
  const [disburseTarget, setDisburseTarget] = useState<ExpenseResponse | null>(null);
  const [disburseBankId, setDisburseBankId] = useState('');
  const [disburseRef, setDisburseRef] = useState('');
  const [disburseDate, setDisburseDate] = useState(new Date().toISOString().split('T')[0]);
  const [disburseSubmitting, setDisburseSubmitting] = useState(false);
  const [disburseError, setDisburseError] = useState<string | null>(null);

  const loadExpenses = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [expRes, fundsRes, bankRes] = await Promise.all([
        expensesApi.listExpenses({
          page: currentPage,
          per_page: 25,
          category: categoryFilter || undefined,
        }),
        fundsApi.listFunds(),
        bankApi.listBankAccounts(),
      ]);
      setExpensesData(expRes);
      setFunds(fundsRes);
      setBankAccounts(bankRes);
      if (fundsRes.length > 0 && !createForm.fund_id) {
        setCreateForm((prev) => ({ ...prev, fund_id: fundsRes[0].id }));
      }
      if (bankRes.length > 0 && !disburseBankId) {
        setDisburseBankId(bankRes[0].id);
      }
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [currentPage, categoryFilter, createForm.fund_id, disburseBankId]);

  useEffect(() => {
    loadExpenses();
  }, [loadExpenses]);

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateSubmitting(true);
    setCreateError(null);
    try {
      await expensesApi.createExpense(createForm);
      setIsCreateModalOpen(false);
      setCreateForm({
        category: 'ADMINISTRATIVE',
        vendor: '',
        amount: '',
        expense_date: new Date().toISOString().split('T')[0],
        description: '',
        receipt_reference: '',
        fund_id: funds[0]?.id || '',
      });
      loadExpenses();
    } catch (err: unknown) {
      setCreateError(getErrorMessage(err));
    } finally {
      setCreateSubmitting(false);
    }
  };

  const handleApprove = async (expense: ExpenseResponse) => {
    if (expense.created_by === user?.id) {
      toast.error('Maker-Checker Violation: You cannot approve an expense voucher created by yourself.');
      return;
    }
    try {
      await expensesApi.approveExpense(expense.id, { notes: 'Approved by authorized officer' });
      toast.success('Expense voucher approved.');
      loadExpenses();
    } catch (err: unknown) {
      toast.error('Approval failed: ' + getErrorMessage(err));
    }
  };

  const handleRejectSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectTarget || !rejectReason.trim()) return;
    setRejectSubmitting(true);
    setRejectError(null);
    try {
      await expensesApi.rejectExpense(rejectTarget.id, { reason: rejectReason });
      setIsRejectModalOpen(false);
      setRejectTarget(null);
      setRejectReason('');
      loadExpenses();
    } catch (err: unknown) {
      setRejectError(getErrorMessage(err));
    } finally {
      setRejectSubmitting(false);
    }
  };

  const handleDisburseSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!disburseTarget) return;
    setDisburseSubmitting(true);
    setDisburseError(null);
    try {
      await expensesApi.disburseExpense(disburseTarget.id, {
        bank_account_id: disburseBankId,
        bank_reference: disburseRef || `CHK-EXP-${disburseTarget.id.substring(0, 6)}`,
        disbursement_date: disburseDate,
      });
      setIsDisburseModalOpen(false);
      setDisburseTarget(null);
      loadExpenses();
    } catch (err: unknown) {
      setDisburseError(getErrorMessage(err));
    } finally {
      setDisburseSubmitting(false);
    }
  };

  const openDisburseModal = (exp: ExpenseResponse) => {
    setDisburseTarget(exp);
    setDisburseRef(`CHK-EXP-${exp.id.substring(0, 6)}`);
    setDisburseDate(new Date().toISOString().split('T')[0]);
    setIsDisburseModalOpen(true);
  };

  const openRejectModal = (exp: ExpenseResponse) => {
    setRejectTarget(exp);
    setRejectReason('');
    setIsRejectModalOpen(true);
  };

  const columns = [
    {
      header: 'Voucher #',
      accessor: (e: ExpenseResponse) => (
        <span className="font-mono text-xs font-semibold text-gray-800">
          {e.voucher_number || `EXP-${e.id.substring(0, 6).toUpperCase()}`}
        </span>
      ),
    },
    {
      header: 'Date',
      accessor: (e: ExpenseResponse) => <DateDisplay date={e.expense_date} />,
    },
    {
      header: 'Category & Vendor',
      accessor: (e: ExpenseResponse) => (
        <div>
          <span className="font-semibold text-gray-900 block">{e.vendor}</span>
          <span className="text-gray-400 text-[11px] uppercase tracking-wider">{e.category}</span>
        </div>
      ),
    },
    {
      header: 'Amount (ETB)',
      accessor: (e: ExpenseResponse) => (
        <span className="font-mono font-bold text-xs text-rose-700">
          <MoneyDisplay amount={e.amount} />
        </span>
      ),
      align: 'right' as const,
    },
    {
      header: 'Status',
      accessor: (e: ExpenseResponse) => <Badge status={e.status} />,
      align: 'center' as const,
    },
    {
      header: 'Maker-Checker Guard',
      accessor: (e: ExpenseResponse) => (
        <MakerCheckerBadge createdBy={e.created_by} />
      ),
    },
    {
      header: 'Actions',
      accessor: (e: ExpenseResponse) => {
        const isCreator = user?.id === e.created_by;

        return (
          <div className="flex items-center justify-end gap-1.5" onClick={(evt) => evt.stopPropagation()}>
            {e.status === 'SUBMITTED' && (
              <>
                {canApprove && (
                  <Button
                    size="sm"
                    variant={isCreator ? 'secondary' : 'success'}
                    disabled={isCreator}
                    className="px-2 py-1 text-xs gap-1"
                    title={isCreator ? 'Self-approval forbidden by Maker-Checker policy' : 'Approve Expense Voucher'}
                    onClick={() => handleApprove(e)}
                  >
                    <CheckCircle className="h-3.5 w-3.5" />
                    Approve
                  </Button>
                )}
                {canApprove && !isCreator && (
                  <Button
                    size="sm"
                    variant="danger"
                    className="px-2 py-1 text-xs gap-1"
                    onClick={() => openRejectModal(e)}
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject
                  </Button>
                )}
              </>
            )}

            {e.status === 'APPROVED' && canDisburse && (
              <Button
                size="sm"
                variant="primary"
                className="px-2.5 py-1 text-xs gap-1"
                onClick={() => openDisburseModal(e)}
              >
                <CreditCard className="h-3.5 w-3.5" />
                Disburse
              </Button>
            )}
          </div>
        );
      },
      align: 'right' as const,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <Receipt className="h-6 w-6 text-emerald-600" />
            Operating & Capital Expense Vouchers
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Maker-Checker segregation of duties enforced: creators cannot approve their own vouchers
          </p>
        </div>

        <Button
          variant="primary"
          onClick={() => setIsCreateModalOpen(true)}
          className="gap-2"
        >
          <Plus className="h-4 w-4" />
          Create Expense Voucher
        </Button>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* KPI Overview Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Awaiting Authorization"
          value={kpis.pendingCount}
          icon={Receipt}
          variant="default"
          subtitle="Submitted vouchers in queue"
        />
        <KpiCard
          title="Approved Vouchers"
          value={kpis.approvedCount}
          icon={CheckCircle}
          variant="primary"
          subtitle="Ready for cashier disbursement"
        />
        <KpiCard
          title="Disbursed Vouchers"
          value={kpis.disbursedCount}
          icon={CreditCard}
          variant="default"
          subtitle="Finalized & journalized to GL"
        />
        <KpiCard
          title="Total Disbursed Volume"
          value={`ETB ${parseFloat(kpis.totalDisbursed).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={Receipt}
          variant="success"
          subtitle="Net expenditure outflow"
        />
      </div>


      {/* Maker-Checker Segregation Notice */}
      <div className="p-4 bg-amber-50 border border-amber-200 rounded-xl flex items-start gap-3 text-xs text-amber-950">
        <ShieldAlert className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
        <div>
          <p className="font-bold text-sm text-amber-900">
            Segregation of Duties (Maker-Checker Invariant):
          </p>
          <p className="mt-0.5 leading-relaxed">
            Cooperative bylaws strictly prohibit self-approval of financial disbursements.
            Any user who drafts or submits an expense voucher is barred from executing its approval.
            Approval must be granted by an independent authorized officer before disbursement from Account 1010.
          </p>
        </div>
      </div>

      {/* Categories Filter */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider mr-2">
          Category:
        </span>
        {(['', 'ADMINISTRATIVE', 'MAINTENANCE', 'UTILITIES', 'SALARY', 'CONSTRUCTION', 'OTHER'] as const).map((cat) => (
          <button
            key={cat || 'all'}
            onClick={() => {
              setCategoryFilter(cat);
              setCurrentPage(1);
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
              categoryFilter === cat
                ? 'bg-emerald-600 text-white shadow-xs'
                : 'bg-white border border-gray-300 text-gray-600 hover:bg-gray-50'
            }`}
          >
            {cat ? cat : 'ALL CATEGORIES'}
          </button>
        ))}
      </div>

      {/* Main Table */}
      <DataTable
        columns={columns}
        data={expensesData.items}
        keyExtractor={(e) => e.id}
        isLoading={isLoading}
        pagination={{
          currentPage: expensesData.page,
          totalPages: expensesData.pages,
          totalItems: expensesData.total,
          onPageChange: (p) => setCurrentPage(p),
        }}
      />

      {/* Create Expense Modal */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title="Draft New Expense Payment Voucher"
        maxWidth="lg"
      >
        {createError && <Alert variant="error" className="mb-4">{createError}</Alert>}

        <form onSubmit={handleCreateSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <FormField label="Expense Category" required>
              <select
                value={createForm.category}
                onChange={(e) => setCreateForm({ ...createForm, category: e.target.value as ExpenseCategory })}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                required
              >
                <option value="ADMINISTRATIVE">ADMINISTRATIVE</option>
                <option value="MAINTENANCE">MAINTENANCE</option>
                <option value="UTILITIES">UTILITIES</option>
                <option value="SALARY">SALARY</option>
                <option value="TAX">TAX</option>
                <option value="LEGAL">LEGAL</option>
                <option value="CONSTRUCTION">CONSTRUCTION</option>
                <option value="OTHER">OTHER</option>
              </select>
            </FormField>

            <FormField label="Restricted Funding Source" required>
              <select
                value={createForm.fund_id}
                onChange={(e) => setCreateForm({ ...createForm, fund_id: e.target.value })}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                required
              >
                {funds.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({f.fund_type})
                  </option>
                ))}
              </select>
            </FormField>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Vendor / Payee Name" required>
              <input
                type="text"
                required
                value={createForm.vendor}
                onChange={(e) => setCreateForm({ ...createForm, vendor: e.target.value })}
                placeholder="e.g. Ethiopian Electric Utility / Nile Stationery"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              />
            </FormField>

            <FormField label="Disbursement Amount (ETB)" required>
              <MoneyInput
                value={createForm.amount}
                onChange={(val) => setCreateForm({ ...createForm, amount: val })}
                required
              />
            </FormField>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Invoice / Expense Date" required>
              <DualDatePicker
                value={createForm.expense_date}
                onChange={(d) => setCreateForm({ ...createForm, expense_date: d })}
              />
            </FormField>

            <FormField label="Receipt / Invoice Reference #">
              <input
                type="text"
                value={createForm.receipt_reference || ''}
                onChange={(e) => setCreateForm({ ...createForm, receipt_reference: e.target.value })}
                placeholder="e.g. INV-2026-9901"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
              />
            </FormField>
          </div>

          <FormField label="Description of Expenditure" required>
            <textarea
              rows={2}
              required
              value={createForm.description}
              onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
              placeholder="e.g. Monthly electricity bill for cooperative headquarters and commercial units"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsCreateModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={createSubmitting}>
              Submit for Maker-Checker Review
            </Button>
          </div>
        </form>
      </Modal>

      {/* Rejection Modal */}
      <Modal
        isOpen={isRejectModalOpen}
        onClose={() => setIsRejectModalOpen(false)}
        title="Reject Expense Payment Voucher"
        maxWidth="md"
      >
        {rejectError && <Alert variant="error" className="mb-4">{rejectError}</Alert>}

        <form onSubmit={handleRejectSubmit} className="space-y-4">
          <p className="text-xs text-gray-600">
            Rejecting voucher for <strong>{rejectTarget?.vendor}</strong> ({rejectTarget?.amount} ETB).
            Please document the audit reason for refusal.
          </p>

          <FormField label="Rejection Reason" required>
            <textarea
              rows={3}
              required
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="e.g. Missing tax invoice or exceeds approved budget allocation"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsRejectModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="danger" isLoading={rejectSubmitting}>
              Confirm Rejection
            </Button>
          </div>
        </form>
      </Modal>

      {/* Disburse Modal */}
      <Modal
        isOpen={isDisburseModalOpen}
        onClose={() => setIsDisburseModalOpen(false)}
        title="Disburse Approved Expense Voucher"
        maxWidth="md"
      >
        {disburseError && <Alert variant="error" className="mb-4">{disburseError}</Alert>}

        <form onSubmit={handleDisburseSubmit} className="space-y-4">
          <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-xs">
            <span className="font-bold text-emerald-950 block">Payee: {disburseTarget?.vendor}</span>
            <span className="font-mono text-emerald-800 text-sm font-bold">
              Amount to Disburse: {disburseTarget?.amount} ETB
            </span>
          </div>

          <FormField label="Disbursing Bank Account (GL 1010)" required>
            <select
              value={disburseBankId}
              onChange={(e) => setDisburseBankId(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              required
            >
              {bankAccounts.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.bank_name} - {b.account_number} ({b.account_holder})
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Check / Bank Reference #" required>
            <input
              type="text"
              required
              value={disburseRef}
              onChange={(e) => setDisburseRef(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
            />
          </FormField>

          <FormField label="Disbursement Date" required>
            <DualDatePicker
              value={disburseDate}
              onChange={(d) => setDisburseDate(d)}
            />
          </FormField>

          <div className="p-3 bg-slate-50 rounded-lg text-xs text-gray-600">
            <strong>Ledger Posting:</strong> Debit 5010 (Operating Expense) or 1050 (Capital Asset) / Credit 1010 (Bank Control).
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsDisburseModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={disburseSubmitting}>
              Post Disbursement to Ledger
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
