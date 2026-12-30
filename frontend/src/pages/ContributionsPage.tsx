import { apiGet } from '../api/client';
import { useLanguage } from '../context/LanguageContext';
import React, { useEffect, useState, useCallback } from 'react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { contributionsApi, membersApi } from '../api';
import {
  ContributionCreate,
  ContributionResponse,
  ContributionStatus,
  MemberSummary,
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
  ContributionReceiptModal,
} from '../components/ui';
import { Coins, Plus, CheckCircle, RotateCcw, Printer, Table, PlusCircle, Trash2 } from 'lucide-react';
import { getErrorMessage } from '../api/client';

interface BatchRow {
  member_id: string;
  member_number?: string;
  member_name?: string;
  contribution_date: string;
  member_amount: string;
  operating_amount: string;
  bank_reference: string;
  period_label: string;
  status: 'PENDING' | 'SUCCESS' | 'ERROR';
  errorMessage?: string;
}

export const ContributionsPage: React.FC = () => {
  const { language } = useLanguage();
  const { user } = useAuth();
  const { toast } = useToast();
  const isAdminOrTreasurer = user?.role === 'ADMIN' || user?.role === 'TREASURER';
  const canVerify = user?.role === 'ADMIN' || user?.role === 'OFFICER' || user?.role === 'TREASURER';

  const [activeTab, setActiveTab] = useState<'list' | 'batch'>('list');

  // List State
  const [contributionsData, setContributionsData] = useState<PaginatedResult<ContributionResponse>>({
    items: [],
    total: 0,
    page: 1,
    per_page: 25,
    pages: 1,
  });

  const [kpis, setKpis] = useState({
    refundable:'',operating:'',totalInflow: '0',
    savingsPool: '0',
    operatingDues: '0',
    pendingCount: 0,
  });
  const [verify, setVerify] = useState<ContributionResponse>();
  const [posting, setPosting] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<ContributionStatus | ''>('');
  const [currentPage, setCurrentPage] = useState(1);

  // Members list for dropdowns
  const [members, setMembers] = useState<MemberSummary[]>([]);

  // Single Modal State
  const [isSingleModalOpen, setIsSingleModalOpen] = useState(false);
  const [singleSubmitting, setSingleSubmitting] = useState(false);
  const [singleError, setSingleError] = useState<string | null>(null);
  const [singleData, setSingleData] = useState<ContributionCreate>({
    member_id: '',
    contribution_date: new Date().toISOString().split('T')[0],
    member_amount: kpis.refundable,
    operating_amount: kpis.operating,
    bank_reference: '',
    period_label: new Date().toLocaleDateString('sv-SE', { timeZone: 'Africa/Addis_Ababa' }).slice(0, 7),
    notes: '',
  });

  // Receipt Modal State
  const [receiptModalOpen, setReceiptModalOpen] = useState(false);
  const [selectedContribution, setSelectedContribution] = useState<ContributionResponse | null>(null);

  // Reversal Modal State
  const [reversalModalOpen, setReversalModalOpen] = useState(false);
  const [reversalTarget, setReversalTarget] = useState<ContributionResponse | null>(null);
  const [reversalReason, setReversalReason] = useState('');
  const [reversalLoading, setReversalLoading] = useState(false);
  const [reversalError, setReversalError] = useState<string | null>(null);

  // Batch Workspace State
  const [batchRows, setBatchRows] = useState<BatchRow[]>([]);
  const [batchSubmitting, setBatchSubmitting] = useState(false);
  const [batchSummary, setBatchSummary] = useState<string | null>(null);

  // Load members directory
  useEffect(() => {
    async function fetchMembers() {
      try {
        const res = await membersApi.directory();
        setMembers(res.items);
      } catch (e) {
        toast.error(getErrorMessage(e));
      }
    }
    fetchMembers();
  }, [toast]);

  const loadContributions = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [res, summary] = await Promise.all([
        contributionsApi.listContributions({
          page: currentPage,
          per_page: 25,
          status: statusFilter || undefined,
        }),
        apiGet<typeof kpis>('/contributions/summary'),
      ]);
      setKpis(summary);
      setContributionsData(res);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [currentPage, statusFilter]);

  useEffect(() => {
    loadContributions();
  }, [loadContributions]);

  // Handle Verify Action
  const handleVerify = async (contributionId: string) => {
    setPosting(true);
    try {
      await contributionsApi.verifyContribution(contributionId, {
        notes: 'Verified against bank slip',
      });
      setVerify(undefined);
      toast.success('Contribution deposit verified and posted to double-entry general ledger.');
      loadContributions();
    } catch (err: unknown) {
      toast.error('Verification failed: ' + getErrorMessage(err));
    } finally {
      setPosting(false);
    }
  };

  // Handle Single Contribution Submit
  const handleSingleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSingleSubmitting(true);
    setSingleError(null);
    try {
      const recorded = await contributionsApi.recordContribution(singleData);
      setSingleData((prev) => ({ ...prev, member_id: '', bank_reference: '', notes: '' }));
      setIsSingleModalOpen(false);
      loadContributions();
      setSelectedContribution(recorded);
      setReceiptModalOpen(true);
    } catch (err: unknown) {
      setSingleError(getErrorMessage(err));
    } finally {
      setSingleSubmitting(false);
    }
  };

  // Handle Reversal Action
  const handleReversalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reversalTarget || !reversalReason.trim()) return;
    setReversalLoading(true);
    setReversalError(null);
    try {
      await contributionsApi.reverseContribution(reversalTarget.id, {
        reason: reversalReason,
      });
      setReversalModalOpen(false);
      setReversalTarget(null);
      setReversalReason('');
      loadContributions();
    } catch (err: unknown) {
      setReversalError(getErrorMessage(err));
    } finally {
      setReversalLoading(false);
    }
  };

  const addBatchRow = () => {
    const today = new Date().toISOString().split('T')[0];

    setBatchRows([
      ...batchRows,
      {
        member_id: '',
        member_number: '',
        member_name: '',
        contribution_date: today,
        member_amount: kpis.refundable,
        operating_amount: kpis.operating,
        bank_reference: '',
        period_label: new Date()
          .toLocaleDateString('sv-SE', { timeZone: 'Africa/Addis_Ababa' })
          .slice(0, 7),
        status: 'PENDING',
      },
    ]);
  };

  const removeBatchRow = (index: number) => {
    setBatchRows(batchRows.filter((_, i) => i !== index));
  };

  const applyDefaultsToAll = () => {
    setBatchRows(
      batchRows.map((r) =>
        r.status === 'SUCCESS'
          ? r
          : {
              ...r,
              member_amount: kpis.refundable,
              operating_amount: kpis.operating,
            },
      ),
    );
  };

  const submitBatchGrid = async () => {
    const pending = batchRows.filter((r) => r.status !== 'SUCCESS');
    if (!pending.length) return;
    if (pending.some((r) => !r.member_id || !r.bank_reference.trim() || !r.contribution_date)) {
      setBatchSummary('Choose a member, date and bank reference for each row. Nothing was submitted.');
      return;
    }
    if (new Set(pending.map((r) => r.bank_reference.trim().toUpperCase())).size !== pending.length) {
      setBatchSummary('Bank references must be distinct within the batch. Nothing was submitted.');
      return;
    }
    setBatchSubmitting(true);
    setBatchSummary(null);
    let successCount = 0;
    let failCount = 0;

    const updatedRows = [...batchRows];

    for (let i = 0; i < updatedRows.length; i++) {
      const row = updatedRows[i];
      if (row.status === 'SUCCESS') continue;

      try {
        await contributionsApi.recordContribution({
          member_id: row.member_id,
          contribution_date: row.contribution_date,
          member_amount: row.member_amount,
          operating_amount: row.operating_amount,
          bank_reference: row.bank_reference.trim(),
          period_label: row.period_label,
        });
        row.status = 'SUCCESS';
        row.errorMessage = undefined;
        successCount++;
      } catch (err: unknown) {
        row.status = 'ERROR';
        row.errorMessage = getErrorMessage(err);
        failCount++;
      }
    }

    setBatchRows(updatedRows);
    setBatchSubmitting(false);
    setBatchSummary(`Batch completed: ${successCount} successfully recorded, ${failCount} errors.`);
    loadContributions();
  };

  const columns = [
    {
      header: 'Receipt #',
      accessor: (c: ContributionResponse) => (
        <span className="font-mono text-xs font-semibold text-gray-800">
          {c.receipt_number || 'Not issued'}
        </span>
      ),
    },
    {
      header: 'Deposit Date',
      accessor: (c: ContributionResponse) => <DateDisplay date={c.contribution_date} />,
    },
    {
      header: 'Member',
      accessor: (c: ContributionResponse) => (
        <div>
          <div className="font-medium text-gray-900">{c.member_name || 'Member'}</div>
          <span className="font-mono text-[11px] text-gray-400">{c.member_number}</span>
        </div>
      ),
    },
    {
      header: 'Bank Reference',
      accessor: (c: ContributionResponse) => (
        <span className="font-mono text-xs text-gray-700 bg-gray-100 px-2 py-0.5 rounded">
          {c.bank_reference}
        </span>
      ),
    },
    {
      header: 'Savings (2010)',
      accessor: (c: ContributionResponse) => (
        <span className="font-mono text-xs font-semibold text-emerald-700">
          <MoneyDisplay amount={c.member_amount} />
        </span>
      ),
      align: 'right' as const,
    },
    {
      header: 'Operating (4010)',
      accessor: (c: ContributionResponse) => (
        <span className="font-mono text-xs text-gray-600">
          <MoneyDisplay amount={c.operating_amount} />
        </span>
      ),
      align: 'right' as const,
    },
    {
      header: 'Total (ETB)',
      accessor: (c: ContributionResponse) => (
        <span className="font-mono text-xs font-bold text-gray-900">
          <MoneyDisplay amount={c.total_amount} />
        </span>
      ),
      align: 'right' as const,
    },
    {
      header: 'Status',
      accessor: (c: ContributionResponse) => <Badge status={c.status} />,
      align: 'center' as const,
    },
    {
      header: 'Actions',
      accessor: (c: ContributionResponse) => (
        <div className="flex items-center justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
          <Button
            size="sm"
            variant="outline"
            className="p-1.5"
            title="View status or receipt"
            onClick={() => {
              setSelectedContribution(c);
              setReceiptModalOpen(true);
            }}
          >
            <Printer className="h-3.5 w-3.5" />
          </Button>

          {canVerify && c.status === 'RECORDED' && (
            <Button
              size="sm"
              variant="success"
              className="px-2 py-1 text-xs gap-1"
              title="Verify & Post to GL"
              onClick={() => setVerify(c)}
            >
              <CheckCircle className="h-3.5 w-3.5" />
              Verify
            </Button>
          )}

          {isAdminOrTreasurer && c.status === 'VERIFIED' && (
            <Button
              size="sm"
              variant="danger"
              className="p-1.5"
              title="Symmetrical Reversal"
              onClick={() => {
                setReversalTarget(c);
                setReversalModalOpen(true);
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </Button>
          )}
        </div>
      ),
      align: 'right' as const,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <Coins className="h-6 w-6 text-emerald-600" />
            {language === 'am' ? 'መዋጮዎች' : 'Contributions'}
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            {language === 'am'
              ? 'ወርሃዊ መዋጮን ይመዝግቡ፣ የባንክ ደረሰኞችን ያረጋግጡ።'
              : 'Record monthly dues and verify deposits against bank slips.'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* View Toggle */}
          <div className="bg-gray-100 p-1 rounded-xl flex items-center gap-1 border border-gray-200">
            <button
              onClick={() => setActiveTab('list')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === 'list'
                  ? 'bg-white text-gray-900 shadow-xs'
                  : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              Records Directory
            </button>
            <button
              onClick={() => {
                setActiveTab('batch');
                if (batchRows.length === 0) addBatchRow();
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1.5 ${
                activeTab === 'batch'
                  ? 'bg-white text-gray-900 shadow-xs'
                  : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              <Table className="h-3.5 w-3.5" />
              Batch Entry Grid
            </button>
          </div>

          <Button variant="primary" onClick={() => {setSingleData(old=>({...old,member_amount:old.member_amount||kpis.refundable,operating_amount:old.operating_amount||kpis.operating}));setIsSingleModalOpen(true)}} className="gap-2">
            <Plus className="h-4 w-4" />
            Single Contribution
          </Button>
        </div>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Institutional KPI Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Verified Inflow Total"
          value={`ETB ${parseFloat(kpis.totalInflow).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={Coins}
          variant="default"
          subtitle="All dual-allocated deposits"
        />
        <KpiCard
          title="Member Savings (GL 2010)"
          value={`ETB ${parseFloat(kpis.savingsPool).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={Coins}
          variant="primary"
          subtitle="Refundable contributions"
        />
        <KpiCard
          title="Operating Dues (GL 4010)"
          value={`ETB ${parseFloat(kpis.operatingDues).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={Coins}
          variant="default"
          subtitle="Operating contributions"
        />
        <KpiCard
          title="Pending Verification Queue"
          value={kpis.pendingCount}
          icon={CheckCircle}
          variant="warning"
          subtitle="Bank deposit slip cross-checks"
        />
      </div>

      {/* ================================================================= */}
      {/* TAB 1: LIST VIEW                                                  */}
      {/* ================================================================= */}
      {activeTab === 'list' && (
        <div className="space-y-4">
          {/* Status Filters */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider mr-2">
              Filter Status:
            </span>
            {(['', 'RECORDED', 'VERIFIED', 'DISPUTED'] as const).map((st) => (
              <button
                key={st || 'all'}
                onClick={() => {
                  setStatusFilter(st);
                  setCurrentPage(1);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                  statusFilter === st
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'bg-white border border-gray-300 text-gray-600 hover:bg-gray-50'
                }`}
              >
                {st ? st : 'ALL STATUSES'}
              </button>
            ))}
          </div>

          <DataTable
            columns={columns}
            data={contributionsData.items}
            keyExtractor={(c) => c.id}
            isLoading={isLoading}
            pagination={{
              currentPage: contributionsData.page,
              totalPages: contributionsData.pages,
              totalItems: contributionsData.total,
              onPageChange: (p) => setCurrentPage(p),
            }}
          />
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 2: BATCH ENTRY WORKSPACE GRID                                */}
      {/* ================================================================= */}
      {activeTab === 'batch' && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-emerald-50 p-4 rounded-xl border border-emerald-200">
            <div>
              <h3 className="font-bold text-sm text-emerald-950">Batch contributions</h3>
              <p className="text-xs text-emerald-800 mt-0.5">
                Check each bank slip. Successful rows are recorded for verification and skipped on retry.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                disabled={batchSubmitting}
                variant="outline"
                size="sm"
                onClick={applyDefaultsToAll}
                className="bg-white"
              >
                Apply {kpis.refundable} / {kpis.operating} to all
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={batchSubmitting}
                onClick={addBatchRow}
                className="gap-1 bg-white"
              >
                <PlusCircle className="h-3.5 w-3.5" />
                Add Row
              </Button>
              <Button
                variant="primary"
                size="sm"
                disabled={!batchRows.some((row) => row.status !== 'SUCCESS')}
                onClick={submitBatchGrid}
                isLoading={batchSubmitting}
                className="gap-1"
              >
                Record for review
              </Button>
            </div>
          </div>

          {batchSummary && (
            <Alert variant="info" onDismiss={() => setBatchSummary(null)}>
              {batchSummary}
            </Alert>
          )}

          <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-x-auto">
            <table className="w-full text-left text-xs text-gray-700">
              <thead className="bg-gray-50 border-b border-gray-200 font-semibold uppercase text-gray-600">
                <tr>
                  <th className="px-3 py-2.5 w-10">#</th>
                  <th className="px-3 py-2.5 min-w-[180px]">Member</th>
                  <th className="px-3 py-2.5 w-32">Date</th>
                  <th className="px-3 py-2.5 w-28">Savings (2010)</th>
                  <th className="px-3 py-2.5 w-28">Operating (4010)</th>
                  <th className="px-3 py-2.5 w-28">Total (ETB)</th>
                  <th className="px-3 py-2.5 min-w-[160px]">Bank Deposit Ref</th>
                  <th className="px-3 py-2.5 w-28">Status</th>
                  <th className="px-3 py-2.5 w-12 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 font-mono">
                {batchRows.map((row, idx) => {
                  const total = (
                    parseFloat(row.member_amount || '0') + parseFloat(row.operating_amount || '0')
                  ).toFixed(2);
                  return (
                    <tr
                      key={idx}
                      className={
                        row.status === 'ERROR'
                          ? 'bg-rose-50/50'
                          : row.status === 'SUCCESS'
                            ? 'bg-emerald-50/40'
                            : ''
                      }
                    >
                      <td className="px-3 py-2 text-gray-400 font-sans">{idx + 1}</td>
                      <td className="px-3 py-2 font-sans">
                        <select
                          value={row.member_id}
                          disabled={batchSubmitting || row.status === 'SUCCESS'}
                          onChange={(e) => {
                            const selected = members.find((m) => m.id === e.target.value);
                            const updated = [...batchRows];
                            updated[idx].member_id = e.target.value;
                            updated[idx].member_name = selected?.full_name;
                            updated[idx].member_number = selected?.member_number;
                            setBatchRows(updated);
                          }}
                          className="w-full rounded border border-gray-300 px-2 py-1 text-xs focus:border-emerald-500"
                        >
                          <option value="">Select member</option>
                          {members.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.member_number} - {m.full_name}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-3 py-2">
                        <input
                          type="date"
                          value={row.contribution_date}
                          disabled={batchSubmitting || row.status === 'SUCCESS'}
                          onChange={(e) => {
                            const updated = [...batchRows];
                            updated[idx].contribution_date = e.target.value;
                            setBatchRows(updated);
                          }}
                          className="w-full rounded border border-gray-300 px-2 py-1 text-xs"
                        />
                      </td>
                      <td className="px-3 py-2">
                        <input
                          type="text"
                          value={row.member_amount}
                          disabled={batchSubmitting || row.status === 'SUCCESS'}
                          onChange={(e) => {
                            const updated = [...batchRows];
                            updated[idx].member_amount = e.target.value;
                            setBatchRows(updated);
                          }}
                          className="w-full rounded border border-gray-300 px-2 py-1 text-xs font-mono text-right"
                        />
                      </td>
                      <td className="px-3 py-2">
                        <input
                          type="text"
                          value={row.operating_amount}
                          disabled={batchSubmitting || row.status === 'SUCCESS'}
                          onChange={(e) => {
                            const updated = [...batchRows];
                            updated[idx].operating_amount = e.target.value;
                            setBatchRows(updated);
                          }}
                          className="w-full rounded border border-gray-300 px-2 py-1 text-xs font-mono text-right"
                        />
                      </td>
                      <td className="px-3 py-2 text-right font-bold text-gray-900 font-mono">
                        ETB {total}
                      </td>
                      <td className="px-3 py-2">
                        <input
                          type="text"
                          value={row.bank_reference}
                          disabled={batchSubmitting || row.status === 'SUCCESS'}
                          onChange={(e) => {
                            const updated = [...batchRows];
                            updated[idx].bank_reference = e.target.value;
                            setBatchRows(updated);
                          }}
                          placeholder="e.g. CBE-DEP-001"
                          className="w-full rounded border border-gray-300 px-2 py-1 text-xs font-mono"
                        />
                      </td>
                      <td className="px-3 py-2 font-sans">
                        {row.status === 'SUCCESS' ? (
                          <span className="text-emerald-700 font-bold flex items-center gap-1 text-[11px]">
                            <CheckCircle className="h-3 w-3" /> Recorded
                          </span>
                        ) : row.status === 'ERROR' ? (
                          <span
                            className="text-rose-600 font-semibold text-[10px]"
                            title={row.errorMessage}
                          >
                            Error: {row.errorMessage?.substring(0, 15)}...
                          </span>
                        ) : (
                          <span className="text-gray-400 text-[11px]">Pending</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-center">
                        <button
                          type="button"
                          onClick={() => removeBatchRow(idx)}
                          disabled={batchSubmitting || row.status === 'SUCCESS'}
                          className="text-gray-400 hover:text-rose-600 disabled:opacity-20"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Single Contribution Entry Modal */}
      <Modal
        isOpen={isSingleModalOpen}
        onClose={() => setIsSingleModalOpen(false)}
        title="Record Single Member Contribution"
        maxWidth="lg"
      >
        {singleError && (
          <Alert variant="error" className="mb-4">
            {singleError}
          </Alert>
        )}

        <form onSubmit={handleSingleSubmit} className="space-y-4">
          <FormField label="Cooperative Member" required>
            <select
              value={singleData.member_id}
              onChange={(e) => setSingleData({ ...singleData, member_id: e.target.value })}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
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

          <FormField label="Deposit Date" required>
            <DualDatePicker
              value={singleData.contribution_date}
              onChange={(d) => setSingleData({ ...singleData, contribution_date: d })}
            />
          </FormField>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Member Savings (Account 2010)" required>
              <MoneyInput
                value={singleData.member_amount}
                onChange={(val) => setSingleData({ ...singleData, member_amount: val })}
                required
              />
            </FormField>

            <FormField label="Operating Fee (Account 4010)" required>
              <MoneyInput
                value={singleData.operating_amount}
                onChange={(val) => setSingleData({ ...singleData, operating_amount: val })}
                required
              />
            </FormField>
          </div>

          <FormField label="Bank Deposit Slip Reference" required>
            <input
              type="text"
              required
              value={singleData.bank_reference}
              onChange={(e) => setSingleData({ ...singleData, bank_reference: e.target.value })}
              placeholder="e.g. CBE-DEP-20261028-001"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
            />
          </FormField>

          <FormField label="Billing Period Label">
            <input
              type="text"
              value={singleData.period_label || ''}
              onChange={(e) => setSingleData({ ...singleData, period_label: e.target.value })}
              placeholder="e.g. Tikimt 2019 / October 2026"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg flex items-center justify-between text-xs">
            <span className="font-semibold text-gray-700 uppercase">Total Deposit Amount:</span>
            <span className="font-mono text-base font-bold text-emerald-800">
              ETB{' '}
              {(
                parseFloat(String(singleData.member_amount || 0)) +
                parseFloat(String(singleData.operating_amount || 0))
              ).toFixed(2)}
            </span>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setIsSingleModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={singleSubmitting}>
              Record contribution
            </Button>
          </div>
        </form>
      </Modal>

      {/* Symmetrical Reversal Modal */}
      <Modal
        isOpen={reversalModalOpen}
        onClose={() => setReversalModalOpen(false)}
        title="Execute Symmetrical Contribution Reversal"
        maxWidth="md"
      >
        {reversalError && (
          <Alert variant="error" className="mb-4">
            {reversalError}
          </Alert>
        )}

        <form onSubmit={handleReversalSubmit} className="space-y-4">
          <p className="text-xs text-gray-600">
            You are reversing verified contribution{' '}
            <strong className="font-mono">{reversalTarget?.bank_reference}</strong> for member{' '}
            <strong>{reversalTarget?.member_name}</strong>. A symmetrical balancing journal entry will
            restore equilibrium to the General Ledger.
          </p>

          <FormField label="Reversal Reason / Documented Audit Justification" required>
            <textarea
              rows={3}
              required
              value={reversalReason}
              onChange={(e) => setReversalReason(e.target.value)}
              placeholder="e.g. Bank slip duplicate entry or bounce confirmed by CBE branch manager"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setReversalModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="danger" isLoading={reversalLoading}>
              Execute Reversal
            </Button>
          </div>
        </form>
      </Modal>

      {/* Printable Receipt Preview Modal */}
      <ContributionReceiptModal
        isOpen={receiptModalOpen}
        onClose={() => setReceiptModalOpen(false)}
        contribution={selectedContribution}
      />
      <Modal
        isOpen={!!verify}
        title="Verify bank deposit"
        onClose={() => {
          if (!posting) setVerify(undefined);
        }}
      >
        {verify && (
          <form
            className="work-form"
            onSubmit={(e) => {
              e.preventDefault();
              handleVerify(verify.id);
            }}
          >
            <strong>
              {verify.bank_reference} · ETB {verify.total_amount}
            </strong>
            <p>
              {verify.contribution_date} · Savings {verify.member_amount} · Operating{' '}
              {verify.operating_amount}
            </p>
            <label>
              <span>
                <input type="checkbox" required /> I checked this deposit and its allocation against the
                bank slip.
              </span>
            </label>
            <Button type="submit" isLoading={posting}>
              Verify and post
            </Button>
          </form>
        )}
      </Modal>
    </div>
  );
};
