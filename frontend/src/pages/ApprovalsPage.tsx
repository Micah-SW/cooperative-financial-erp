import {ReviewInbox} from '../components/ReviewInbox';
import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Clock,
  Coins,
  FileCheck2,
  AlertTriangle,
  RotateCcw,
  Receipt,
  Users,
  Building,
  ArrowRightLeft,
  FileText,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../context/LanguageContext';
import {
  approvalsApi,
  ApprovalRequest,
  ApprovalCategory,
  ApprovalStatus,
} from '../api/approvals';
import {
  KpiCard,
  DataTable,
  Column,
  Badge,
  Button,
  Modal,
  FormField,
} from '../components/ui';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

type TabKey = 'ALL' | 'EXPENSE' | 'SETTLEMENT' | 'FUND_TRANSFER' | 'CONTRACT_MILESTONE' | 'HISTORY';

export const ApprovalsPage: React.FC = () => {
  const { user } = useAuth();
  const { toast } = useToast();
  const { language } = useLanguage();

  const [requests, setRequests] = useState<ApprovalRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<TabKey>('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  // Modals state
  const [selectedRequest, setSelectedRequest] = useState<ApprovalRequest | null>(null);
  const [isApproveModalOpen, setIsApproveModalOpen] = useState(false);
  const [approvalNotes, setApprovalNotes] = useState('');
  const [isRejectModalOpen, setIsRejectModalOpen] = useState(false);
  const [rejectionReason, setRejectionReason] = useState('');
  const [actionInProgress, setActionInProgress] = useState(false);

  // Load data
  const loadRequests = useCallback(async () => {
    setLoading(true);
    try {
      const data = await approvalsApi.listRequests();
      setRequests(data);
    } catch {
      toast.error(
        language === 'am' ? 'የውሳኔ ወረፋዎችን ማምጣት አልተቻለም' : 'Failed to fetch approval requests.'
      );
    } finally {
      setLoading(false);
    }
  }, [toast, language]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  // Maker-checker self-approval guard logic
  const isMaker = (req: ApprovalRequest): boolean => {
    if (!user) return false;
    return req.created_by === user.id || req.created_by === user.username;
  };

  // KPIs
  const kpis = useMemo(() => {
    const pendingL1 = requests.filter((r) => r.current_status === 'PENDING_L1');
    const pendingL2 = requests.filter((r) => r.current_status === 'PENDING_L2');
    const allPending = requests.filter((r) => r.current_status.startsWith('PENDING'));
    const approved = requests.filter((r) => r.current_status === 'APPROVED');

    const pendingTotalAmount = allPending.reduce((acc, curr) => {
      const val = parseFloat(curr.amount) || 0;
      return acc + val;
    }, 0);

    return {
      l1Count: pendingL1.length,
      l2Count: pendingL2.length,
      totalPending: allPending.length,
      approvedCount: approved.length,
      pendingTotalAmount: pendingTotalAmount.toFixed(2),
    };
  }, [requests]);

  // Tab Filtering
  const filteredRequests = useMemo(() => {
    let list = requests;

    if (activeTab === 'HISTORY') {
      list = list.filter((r) => r.current_status === 'APPROVED' || r.current_status === 'REJECTED');
    } else if (activeTab === 'ALL') {
      list = list.filter((r) => r.current_status.startsWith('PENDING'));
    } else {
      list = list.filter(
        (r) => ((r.category || r.entity_type) as string) === activeTab && r.current_status.startsWith('PENDING')
      );
    }

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter(
        (r) =>
          r.entity_type.toLowerCase().includes(q) ||
          r.id.toLowerCase().includes(q) ||
          (r.category && r.category.toLowerCase().includes(q)) ||
          (r.rejection_reason && r.rejection_reason.toLowerCase().includes(q))
      );
    }

    return list;
  }, [requests, activeTab, searchQuery]);

  // Handlers
  const handleApprove = async () => {
    if (!selectedRequest) return;
    if (isMaker(selectedRequest)) {
      toast.error(
        language === 'am'
          ? 'ራስዎ ያዘጋጁትን ጥያቄ ማጽደቅ አይችሉም (Maker-Checker Guard)'
          : 'Maker Cannot Approve: You cannot authorize a request you created.'
      );
      return;
    }

    setActionInProgress(true);
    try {
      await approvalsApi.approveRequest(selectedRequest.id, approvalNotes.trim() || undefined);
      toast.success(
        language === 'am' ? 'ጥያቄው በተሳካ ሁኔታ ጸድቋል' : 'Request approved successfully.'
      );
      setIsApproveModalOpen(false);
      setSelectedRequest(null);
      setApprovalNotes('');
      await loadRequests();
    } catch {
      toast.error(language === 'am' ? 'ማጽደቅ አልተቻለም' : 'Failed to approve request.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handleReject = async () => {
    if (!selectedRequest) return;
    if (!rejectionReason.trim()) {
      toast.warning(
        language === 'am'
          ? 'እባክዎ ውድቅ የተደረገበትን ምክንያት ያስገቡ'
          : 'Please provide a justification for rejection.'
      );
      return;
    }

    setActionInProgress(true);
    try {
      await approvalsApi.rejectRequest(selectedRequest.id, rejectionReason.trim());
      toast.success(
        language === 'am' ? 'ጥያቄው ውድቅ ተደርጓል' : 'Request rejected with reason logged.'
      );
      setIsRejectModalOpen(false);
      setSelectedRequest(null);
      setRejectionReason('');
      await loadRequests();
    } catch {
      toast.error(language === 'am' ? 'ጥያቄውን ውድቅ ማድረግ አልተቻለም' : 'Failed to reject request.');
    } finally {
      setActionInProgress(false);
    }
  };

  const getStatusBadge = (status: ApprovalStatus) => {
    switch (status) {
      case 'PENDING_L1':
        return <Badge variant="warning" dot>{language === 'am' ? 'ደረጃ 1 በመጠባበቅ ላይ' : 'Pending Level 1'}</Badge>;
      case 'PENDING_L2':
        return <Badge variant="info" dot>{language === 'am' ? 'ደረጃ 2 (ሁለተኛ ፊርማ)' : 'Pending Level 2'}</Badge>;
      case 'APPROVED':
        return <Badge variant="success" dot>{language === 'am' ? 'ጸድቋል' : 'Approved'}</Badge>;
      case 'REJECTED':
        return <Badge variant="danger" dot>{language === 'am' ? 'ውድቅ ተደርጓል' : 'Rejected'}</Badge>;
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  const getCategoryIcon = (category: ApprovalCategory) => {
    switch (category) {
      case 'EXPENSE':
        return <Receipt className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />;
      case 'SETTLEMENT':
        return <Users className="w-4 h-4 text-amber-600 dark:text-amber-400" />;
      case 'FUND_TRANSFER':
        return <ArrowRightLeft className="w-4 h-4 text-sky-600 dark:text-sky-400" />;
      case 'CONTRACT_MILESTONE':
        return <Building className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />;
      default:
        return <FileText className="w-4 h-4 text-slate-500" />;
    }
  };

  const columns: Column<ApprovalRequest>[] = [
    {
      header: language === 'am' ? 'ዓይነት' : 'Category',
      accessor: (req: ApprovalRequest) => {
        const cat = (req.category || req.entity_type) as ApprovalCategory;
        return (
          <div className="flex items-center space-x-2">
            {getCategoryIcon(cat)}
            <span className="font-medium text-slate-900 dark:text-slate-100">
              {String(cat).replace('_', ' ')}
            </span>
          </div>
        );
      },
    },
    {
      header: language === 'am' ? 'የመዝገብ መለያ' : 'Reference & Entity',
      accessor: (req: ApprovalRequest) => (
        <div>
          <span className="font-mono text-xs text-slate-700 dark:text-slate-300">
            {req.entity_type}
          </span>
          <p className="text-[11px] text-slate-400 font-mono truncate max-w-[140px]">
            {req.entity_id}
          </p>
        </div>
      ),
    },
    {
      header: language === 'am' ? 'መጠን (ብር)' : 'Amount (ETB)',
      accessor: (req: ApprovalRequest) => (
        <span className="font-tabular tnum font-semibold text-slate-900 dark:text-slate-100">
          {formatMoney(req.amount)}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ቀን' : 'Submitted Date',
      accessor: (req: ApprovalRequest) => (
        <span className="text-xs text-slate-600 dark:text-slate-400">
          {formatDualDate(req.created_at, language === 'am' ? 'am' : 'en')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'አቅራቢ (Maker)' : 'Submitted By',
      accessor: (req: ApprovalRequest) => {
        const selfMaker = isMaker(req);
        return (
          <div className="flex flex-col gap-0.5">
            <span className="font-mono text-xs text-slate-700 dark:text-slate-300">
              {req.created_by.slice(0, 8)}...
            </span>
            {selfMaker && (
              <Badge variant="warning">
                {language === 'am' ? 'ራስዎ ያዘጋጁት' : 'Self (Maker)'}
              </Badge>
            )}
          </div>
        );
      },
    },
    {
      header: language === 'am' ? 'ሁኔታ' : 'Status',
      accessor: (req: ApprovalRequest) => getStatusBadge(req.current_status),
    },
    {
      header: language === 'am' ? 'እርምጃ' : 'Authorization',
      accessor: (req: ApprovalRequest) => {
        const isPending = req.current_status.startsWith('PENDING');
        const self = isMaker(req);

        if (!isPending) {
          return (
            <span className="text-xs text-slate-400 italic">
              {req.current_status === 'APPROVED' ? 'Authorized' : 'Closed'}
            </span>
          );
        }

        if (self) {
          return (
            <div className="flex items-center space-x-1.5 text-xs text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40 px-2 py-1 rounded border border-amber-200 dark:border-amber-800/50">
              <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
              <span>{language === 'am' ? 'አቅራቢ ማጽደቅ አይችልም' : 'Maker Guard Active'}</span>
            </div>
          );
        }

        return (
          <div className="flex items-center space-x-2">
            <Button
              size="sm"
              variant="outline"
              className="text-emerald-700 hover:text-emerald-800 border-emerald-300 hover:bg-emerald-50 dark:text-emerald-400 dark:border-emerald-800"
              onClick={() => {
                setSelectedRequest(req);
                setIsApproveModalOpen(true);
              }}
            >
              <CheckCircle2 className="w-3.5 h-3.5 mr-1 text-emerald-600" />
              {language === 'am' ? 'አጽድቅ' : 'Approve'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="text-rose-700 hover:text-rose-800 border-rose-300 hover:bg-rose-50 dark:text-rose-400 dark:border-rose-800"
              onClick={() => {
                setSelectedRequest(req);
                setIsRejectModalOpen(true);
              }}
            >
              <XCircle className="w-3.5 h-3.5 mr-1 text-rose-600" />
              {language === 'am' ? 'ውድቅ አድርግ' : 'Reject'}
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-5">
        <div>
          <h1 className="text-2xl font-serif font-bold text-slate-900 dark:text-white flex items-center gap-2.5">
            <FileCheck2 className="w-7 h-7 text-emerald-700 dark:text-emerald-500" />
            {language === 'am' ? 'የውሳኔ እና የማጽደቂያ ዴስክ' : 'Approvals'}
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            {language === 'am'
              ? 'የፋይናንስ ወጪዎችን፣ የአባላት ስምምነቶችን እና የፈንድ ዝውውሮችን በባለ ሁለት ደረጃ ማጽደቂያ ሥርዓት መቆጣጠሪያ'
              : 'Assign follow-ups, track month-end reviews and decide pending requests.'}
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <Button
            variant="outline"
            size="sm"
            onClick={loadRequests}
            disabled={loading}
          >
            <RotateCcw className={`w-4 h-4 mr-1.5 ${loading ? 'animate-spin' : ''}`} />
            {language === 'am' ? 'አድስ' : 'Refresh Queue'}
          </Button>
        </div>
      </div>

      <ReviewInbox key={String(loading)}/>
      {/* KPI Overview Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title={language === 'am' ? 'ደረጃ 1 በመጠባበቅ ላይ' : 'Pending Level 1'}
          value={kpis.l1Count}
          icon={Clock}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'የመጀመሪያ ደረጃ ግምገማ' : 'Initial authorization stage'}
        />
        <KpiCard
          title={language === 'am' ? 'ደረጃ 2 (ሁለተኛ ፊርማ)' : 'Pending Level 2 (Dual)'}
          value={kpis.l2Count}
          icon={AlertTriangle}
          isLoading={loading}
          variant="warning"
          subtitle={language === 'am' ? 'ከ50,000 ብር በላይ ወጪዎች' : 'Spends > ETB 50,000'}
        />
        <KpiCard
          title={language === 'am' ? 'በግምገማ ላይ ያለ ጠቅላላ ገንዘብ' : 'Total Value in Review'}
          value={formatMoney(kpis.pendingTotalAmount)}
          icon={Coins}
          isLoading={loading}
          variant="primary"
          subtitle={`${kpis.totalPending} ${language === 'am' ? 'የሚጠባበቁ ጥያቄዎች' : 'pending requests'}`}
        />
        <KpiCard
          title={language === 'am' ? 'የጸደቁ ጥያቄዎች' : 'Total Authorized'}
          value={kpis.approvedCount}
          icon={CheckCircle2}
          isLoading={loading}
          variant="success"
          subtitle={language === 'am' ? 'የተፈጸሙ ውሳኔዎች' : 'Successfully completed'}
        />
      </div>


      {/* Tab Navigation & Search */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pt-2">
        <div className="flex flex-wrap gap-1 bg-slate-100 dark:bg-slate-900/60 p-1 rounded-lg border border-slate-200 dark:border-slate-800 text-xs font-medium">
          <button
            onClick={() => setActiveTab('ALL')}
            className={`px-3 py-1.5 rounded-md transition-colors ${
              activeTab === 'ALL'
                ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-xs font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            {language === 'am' ? 'ሁሉም የሚጠባበቁ' : 'All Pending'} ({kpis.totalPending})
          </button>
          <button
            onClick={() => setActiveTab('EXPENSE')}
            className={`px-3 py-1.5 rounded-md transition-colors ${
              activeTab === 'EXPENSE'
                ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-xs font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            {language === 'am' ? 'የወጪ ቫውቸሮች' : 'Expense Vouchers'}
          </button>
          <button
            onClick={() => setActiveTab('SETTLEMENT')}
            className={`px-3 py-1.5 rounded-md transition-colors ${
              activeTab === 'SETTLEMENT'
                ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-xs font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            {language === 'am' ? 'የአባላት ስንብት' : 'Member Settlements'}
          </button>
          <button
            onClick={() => setActiveTab('FUND_TRANSFER')}
            className={`px-3 py-1.5 rounded-md transition-colors ${
              activeTab === 'FUND_TRANSFER'
                ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-xs font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            {language === 'am' ? 'የፈንድ ዝውውር' : 'Capital Transfers'}
          </button>
          <button
            onClick={() => setActiveTab('CONTRACT_MILESTONE')}
            className={`px-3 py-1.5 rounded-md transition-colors ${
              activeTab === 'CONTRACT_MILESTONE'
                ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-xs font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            {language === 'am' ? 'የኮንትራት ምዕራፍ' : 'Contract Milestones'}
          </button>
          <button
            onClick={() => setActiveTab('HISTORY')}
            className={`px-3 py-1.5 rounded-md transition-colors ${
              activeTab === 'HISTORY'
                ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-xs font-semibold'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
            }`}
          >
            {language === 'am' ? 'የቀድሞ መዝገብ' : 'Audit History'}
          </button>
        </div>

        <div className="w-full sm:w-64">
          <input
            type="text"
            placeholder={language === 'am' ? 'በመለያ ወይም በዓይነት ፈልግ...' : 'Search approvals...'}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full text-xs px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-hidden focus:ring-2 focus:ring-emerald-600"
          />
        </div>
      </div>

      {/* Main Approval Table */}
      <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
        <DataTable
          columns={columns}
          data={filteredRequests}
          keyExtractor={(item) => item.id}
          isLoading={loading}
        />
      </div>

      {/* Approve Modal */}
      <Modal
        isOpen={isApproveModalOpen}
        onClose={() => {
          if (!actionInProgress) {
            setIsApproveModalOpen(false);
            setSelectedRequest(null);
          }
        }}
        title={language === 'am' ? 'የውሳኔ ማጽደቂያ ማረጋገጫ' : 'Authorize Transaction Approval'}
      >
        {selectedRequest && (
          <div className="space-y-4">
            <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/50 rounded-lg text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'ዓይነት' : 'Category'}:</span>
                <span className="font-semibold text-slate-800 dark:text-slate-200">
                  {selectedRequest.category || selectedRequest.entity_type}
                </span>

              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'የገንዘብ መጠን' : 'Amount'}:</span>
                <span className="font-bold text-emerald-700 dark:text-emerald-400 font-tabular">
                  {formatMoney(selectedRequest.amount)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'ሁኔታ' : 'Stage'}:</span>
                <span className="font-mono text-slate-700 dark:text-slate-300">
                  {selectedRequest.current_status}
                </span>
              </div>
            </div>

            <FormField
              label={language === 'am' ? 'የማጽደቂያ አስተያየት (አማራጭ)' : 'Approval Notes & Business Rationale (Optional)'}
              helperText={
                language === 'am'
                  ? 'ይህ ውሳኔ በኦዲት መዝገብ ላይ በቋሚነት ይመዘገባል'
                  : 'Recorded permanently into the immutable audit trail with your digital credential.'
              }
            >
              <textarea
                rows={3}
                value={approvalNotes}
                onChange={(e) => setApprovalNotes(e.target.value)}
                placeholder={
                  language === 'am'
                    ? 'የማጽደቅ ማብራሪያ ወይም የሰነድ ማመሳከሪያ ያስገቡ...'
                    : 'Enter verification notes or reference document confirmation...'
                }
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <div className="flex justify-end space-x-3 pt-3">
              <Button
                variant="outline"
                onClick={() => {
                  setIsApproveModalOpen(false);
                  setSelectedRequest(null);
                }}
                disabled={actionInProgress}
              >
                {language === 'am' ? 'ሰርዝ' : 'Cancel'}
              </Button>
              <Button
                variant="primary"
                onClick={handleApprove}
                disabled={actionInProgress}
              >
                {actionInProgress
                  ? language === 'am' ? 'በማጽደቅ ላይ...' : 'Authorizing...'
                  : language === 'am' ? 'አጽድቅ እና መዝግብ' : 'Confirm & Authorize'}
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Reject Modal */}
      <Modal
        isOpen={isRejectModalOpen}
        onClose={() => {
          if (!actionInProgress) {
            setIsRejectModalOpen(false);
            setSelectedRequest(null);
          }
        }}
        title={language === 'am' ? 'ጥያቄውን ውድቅ ማድረግ' : 'Reject Financial Mutation Request'}
        maxWidth="md"
        footer={
          <div className="flex items-center justify-end gap-3 w-full sm:w-auto">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setIsRejectModalOpen(false);
                setSelectedRequest(null);
              }}
              disabled={actionInProgress}
            >
              {language === 'am' ? 'ሰርዝ' : 'Cancel'}
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={handleReject}
              isLoading={actionInProgress}
            >
              {actionInProgress
                ? language === 'am' ? 'በመሰረዝ ላይ...' : 'Rejecting...'
                : language === 'am' ? 'ውድቅ አድርግ' : 'Confirm Rejection'}
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {selectedRequest
              ? language === 'am'
                ? `የ ${formatMoney(selectedRequest.amount)} ጥያቄን ውድቅ ለማድረግ ማረጋገጫ ይስጡ። እባክዎ ምክንያቱን ከታች ይጻፉ።`
                : `You are rejecting the ${(selectedRequest.category || selectedRequest.entity_type)} request of ${formatMoney(selectedRequest.amount)}. Mandatory justification must be provided.`
              : ''}
          </p>
          <div>
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
              {language === 'am' ? 'ውድቅ የተደረገበት አስገዳጅ ምክንያት *' : 'Mandatory Rejection Justification *'}
            </label>
            <textarea
              rows={3}
              value={rejectionReason}
              onChange={(e) => setRejectionReason(e.target.value)}
              placeholder={
                language === 'am'
                  ? 'የበጀት ጉድለት፣ የተሳሳተ ሰነድ ወይም የፖሊሲ አለመሟላት ምክንያት...'
                  : 'State specific policy breach, budget exhaustion, or invalid documentation...'
              }
              className="w-full text-xs p-2.5 rounded-lg border border-rose-300 dark:border-rose-900/60 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-rose-600 focus:outline-hidden"
            />
          </div>
        </div>
      </Modal>

    </div>
  );
};
