import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { membersApi, reportsApi } from '../api';
import {
  MemberCreate,
  MemberStatus,
  MemberSummary,
  PaginatedResult,
  MemberComplianceReport,
} from '../types';
import {
  Button,
  DataTable,
  Column,
  Badge,
  Modal,
  FormField,
  DualDatePicker,
  KpiCard,
  Alert,
} from '../components/ui';
import {
  UserPlus,
  Eye,
  Users,
  UserCheck,
  AlertTriangle,
  FileSpreadsheet,
  Coins,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

export const MembersPage: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { toast } = useToast();
  const isAdmin = user?.role === 'ADMIN';

  // Members data
  const [membersData, setMembersData] = useState<PaginatedResult<MemberSummary>>({
    items: [],
    total: 0,
    page: 1,
    per_page: 25,
    pages: 1,
  });
  const [complianceReport, setComplianceReport] = useState<MemberComplianceReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingCompliance, setIsLoadingCompliance] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters & Sorting
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<MemberStatus | ''>('');
  const [currentPage, setCurrentPage] = useState(1);
  const [sortColumn, setSortColumn] = useState<string>('member_number');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc');
  const [isExporting, setIsExporting] = useState(false);

  // Admission Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [admissionError, setAdmissionError] = useState<string | null>(null);

  const [formData, setFormData] = useState<MemberCreate & { admission_fee_paid: boolean; share_pledge_confirmed: boolean }>({
    member_number: '',
    full_name: '',
    phone: '+251',
    email: '',
    address: '',
    date_joined: new Date().toISOString().split('T')[0],
    notes: '',
    admission_fee_paid: true,
    share_pledge_confirmed: true,
  });

  // Load compliance metrics (for KPI strip)
  const loadCompliance = useCallback(async () => {
    setIsLoadingCompliance(true);
    try {
      const rep = await reportsApi.getMemberComplianceReport();
      setComplianceReport(rep);
    } catch {
      // Non-blocking for the members table
    } finally {
      setIsLoadingCompliance(false);
    }
  }, []);

  // Load member list
  const loadMembers = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await membersApi.listMembers({
        page: currentPage,
        per_page: 25,
        status: statusFilter ? statusFilter : undefined,
        search: search.trim() ? search.trim() : undefined,
      });
      setMembersData(res);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [currentPage, statusFilter, search]);

  useEffect(() => {
    loadMembers();
  }, [loadMembers]);

  useEffect(() => {
    loadCompliance();
  }, [loadCompliance]);

  // Client-side sort on current items
  const sortedMembers = useMemo(() => {
    const items = [...membersData.items];
    if (!sortColumn) return items;

    return items.sort((a, b) => {
      let valA: string | number = '';
      let valB: string | number = '';

      switch (sortColumn) {
        case 'member_number':
          valA = a.member_number || '';
          valB = b.member_number || '';
          break;
        case 'full_name':
          valA = a.full_name.toLowerCase();
          valB = b.full_name.toLowerCase();
          break;
        case 'status':
          valA = a.status;
          valB = b.status;
          break;
        case 'current_share_value':
          valA = parseFloat(a.current_share_value) || 0;
          valB = parseFloat(b.current_share_value) || 0;
          break;
        case 'date_joined':
          valA = a.date_joined;
          valB = b.date_joined;
          break;
        default:
          return 0;
      }

      if (valA < valB) return sortDirection === 'asc' ? -1 : 1;
      if (valA > valB) return sortDirection === 'asc' ? 1 : -1;
      return 0;
    });
  }, [membersData.items, sortColumn, sortDirection]);

  const handleSort = (columnKey: string) => {
    if (sortColumn === columnKey) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortColumn(columnKey);
      setSortDirection('asc');
    }
  };

  const handleRegisterMember = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setAdmissionError(null);

    // Validation
    if (!formData.member_number.trim()) {
      setAdmissionError('Member registration number is required.');
      setIsSubmitting(false);
      return;
    }
    if (!formData.full_name.trim()) {
      setAdmissionError('Full legal name is required.');
      setIsSubmitting(false);
      return;
    }
    if (!formData.phone.trim() || formData.phone.length < 9) {
      setAdmissionError('Valid Ethiopian phone number is required (e.g. +251911223344).');
      setIsSubmitting(false);
      return;
    }

    try {
      await membersApi.createMember({
        member_number: formData.member_number.trim(),
        full_name: formData.full_name.trim(),
        phone: formData.phone.trim(),
        email: formData.email?.trim() || undefined,
        address: formData.address?.trim() || undefined,
        date_joined: formData.date_joined,
        notes: [
          formData.notes?.trim(),
          formData.admission_fee_paid ? 'Admission fee verified.' : '',
          formData.share_pledge_confirmed ? 'Statutory baseline 12 shares (ETB 60,000) pledged.' : '',
        ]
          .filter(Boolean)
          .join(' | '),
      });

      toast.success(
        `Member ${formData.full_name} (${formData.member_number}) registered successfully with 12 baseline shares.`,
        'Member Enrolled'
      );

      setIsModalOpen(false);
      setFormData({
        member_number: '',
        full_name: '',
        phone: '+251',
        email: '',
        address: '',
        date_joined: new Date().toISOString().split('T')[0],
        notes: '',
        admission_fee_paid: true,
        share_pledge_confirmed: true,
      });
      loadMembers();
      loadCompliance();
    } catch (err: unknown) {
      setAdmissionError(getErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  };

  // Export CSV
  const handleExportCSV = async () => {
    setIsExporting(true);
    try {
      // Fetch full directory for complete export
      const full = await membersApi.listMembers({ per_page: 500 });
      const records = full.items.length > 0 ? full.items : membersData.items;

      const headers = [
        'Member Number',
        'Full Legal Name',
        'Phone Number',
        'Status',
        'Date Joined (Gregorian)',
        'Date Joined (Ethiopian)',
        'Registered Shares',
        'Share Par Value (ETB)',
        'Total Share Value (ETB)',
      ];

      const csvRows = records.map((m) => {
        const ethDual = formatDualDate(m.date_joined);
        return [
          `"${m.member_number}"`,
          `"${m.full_name.replace(/"/g, '""')}"`,
          `"${m.phone}"`,
          `"${m.status}"`,
          `"${m.date_joined}"`,
          `"${ethDual.replace(/"/g, '""')}"`,
          m.current_share_count,
          '5000.00',
          `"${m.current_share_value}"`,
        ].join(',');
      });

      const csvContent = '\uFEFF' + [headers.join(','), ...csvRows].join('\r\n');
      const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      const today = new Date().toISOString().split('T')[0];
      link.href = url;
      link.setAttribute('download', `ethiopian_cooperative_members_${today}.csv`);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);

      toast.success(
        `Successfully exported ${records.length} member records to CSV.`,
        'Export Complete'
      );
    } catch (err: unknown) {
      toast.error(
        `Failed to export member registry: ${getErrorMessage(err)}`,
        'Export Error'
      );
    } finally {
      setIsExporting(false);
    }
  };

  // Calculated KPI aggregates
  const totalRegistered = membersData.total;
  const activeMembersCount = complianceReport
    ? complianceReport.compliant_count
    : membersData.items.filter((m) => m.status === 'ACTIVE').length;
  const totalShareCapitalValue = useMemo(() => {
    // Each registered shareholder holds 12 shares @ ETB 5,000 = ETB 60,000 baseline
    return (totalRegistered * 60000).toFixed(2);
  }, [totalRegistered]);
  const arrearsCount = complianceReport?.arrears_count ?? 0;

  // Table Columns
  const columns: Column<MemberSummary>[] = [
    {
      header: 'Member #',
      accessor: (m: MemberSummary) => (
        <span className="font-mono font-semibold text-emerald-800 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800/60 px-2.5 py-1 rounded-md text-xs inline-block">
          {m.member_number}
        </span>
      ),
      sortable: true,
      sortKey: 'member_number',
    },
    {
      header: 'Full Legal Name',
      accessor: (m: MemberSummary) => {
        const initials = m.full_name
          .split(' ')
          .map((n) => n[0])
          .slice(0, 2)
          .join('')
          .toUpperCase();
        return (
          <div className="flex items-center gap-3">
            <div
              className="h-8 w-8 rounded-full bg-emerald-100 dark:bg-emerald-950/70 border border-emerald-200 dark:border-emerald-800/60 text-emerald-800 dark:text-emerald-200 flex items-center justify-center font-bold text-xs shrink-0 select-none"
              aria-hidden="true"
            >
              {initials || 'ME'}
            </div>
            <div>
              <div className="font-semibold text-slate-900 dark:text-slate-100 text-sm">
                {m.full_name}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono">
                {m.phone}
              </div>
            </div>
          </div>
        );
      },
      sortable: true,
      sortKey: 'full_name',
    },
    {
      header: 'Contact / Phone',
      accessor: (m: MemberSummary) => (
        <span className="font-mono text-slate-700 dark:text-slate-300 text-xs">
          {m.phone}
        </span>
      ),
    },
    {
      header: 'Status',
      accessor: (m: MemberSummary) => <Badge status={m.status} dot />,
      align: 'center',
      sortable: true,
      sortKey: 'status',
    },
    {
      header: 'Baseline Shares',
      accessor: (m: MemberSummary) => (
        <div className="text-xs">
          <span className="font-mono font-bold text-slate-900 dark:text-slate-100 tnum font-tabular">
            {m.current_share_count} Shares
          </span>
          <span className="text-[11px] text-slate-500 dark:text-slate-400 block">
            @ ETB 5,000.00 Par
          </span>
        </div>
      ),
    },
    {
      header: 'Share Capital (GL 3010)',
      accessor: (m: MemberSummary) => (
        <div className="text-right">
          <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400 tnum font-tabular text-sm">
            {formatMoney(m.current_share_value)}
          </span>
          <span className="text-[10px] text-slate-400 dark:text-slate-500 block uppercase">
            Equity Holding
          </span>
        </div>
      ),
      align: 'right',
      sortable: true,
      sortKey: 'current_share_value',
    },
    {
      header: 'Date Joined',
      accessor: (m: MemberSummary) => (
        <span className="text-xs text-slate-700 dark:text-slate-300">
          {formatDualDate(m.date_joined)}
        </span>
      ),
      sortable: true,
      sortKey: 'date_joined',
    },
    {
      header: 'Action',
      accessor: (m: MemberSummary) => (
        <Button
          size="sm"
          variant="outline"
          className="gap-1.5 text-xs py-1"
          onClick={(e) => {
            e.stopPropagation();
            navigate(`/members/${m.id}`);
          }}
          aria-label={`View financial profile for ${m.full_name}`}
        >
          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
          View Profile
        </Button>
      ),
      align: 'right',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800/60 text-emerald-800 dark:text-emerald-200">
              <Users className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100 flex items-center gap-2">
                Member Directory & Shareholder Registry
              </h1>
              <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5">
                Official institutional roster of {membersData.total} women shareholders • General Ledger Account 3010
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0 flex-wrap">
          <Button
            variant="outline"
            onClick={handleExportCSV}
            isLoading={isExporting}
            className="gap-2 text-xs"
            aria-label="Export member directory to CSV"
          >
            <FileSpreadsheet className="h-4 w-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
            Export CSV
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              loadMembers();
              loadCompliance();
            }}
            className="p-2"
            title="Refresh Directory"
            aria-label="Refresh member directory"
          >
            <RefreshCw className="h-4 w-4 text-slate-600 dark:text-slate-300" aria-hidden="true" />
          </Button>

          {isAdmin && (
            <Button
              variant="primary"
              onClick={() => setIsModalOpen(true)}
              className="gap-2"
              aria-label="Register new cooperative member"
            >
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              Register New Member
            </Button>
          )}
        </div>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Institutional KPI Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Total Registered Members"
          value={totalRegistered}
          subtitle="100% KYC enrolled in registry"
          icon={Users}
          variant="primary"
          badgeText="Registry"
          badgeVariant="primary"
          isLoading={isLoading && membersData.items.length === 0}
        />
        <KpiCard
          title="Active Shareholders"
          value={activeMembersCount}
          subtitle={`${Math.round((activeMembersCount / (totalRegistered || 1)) * 100)}% in good operational standing`}
          icon={UserCheck}
          variant="success"
          badgeText="Good Standing"
          badgeVariant="success"
          isLoading={isLoadingCompliance}
        />
        <KpiCard
          title="Total Share Capital (GL 3010)"
          value={formatMoney(totalShareCapitalValue)}
          subtitle="12 baseline shares @ ETB 5,000 / member"
          icon={Coins}
          variant="accent"
          badgeText="Account 3010"
          badgeVariant="primary"
          isLoading={isLoading && membersData.items.length === 0}
        />
        <KpiCard
          title="Members in Overdue Arrears"
          value={arrearsCount}
          subtitle="Monthly cycle payment review"
          icon={AlertTriangle}
          variant={arrearsCount > 0 ? 'warning' : 'default'}
          badgeText={arrearsCount > 0 ? 'Overdue Alert' : 'Compliant'}
          badgeVariant={arrearsCount > 0 ? 'warning' : 'success'}
          isLoading={isLoadingCompliance}
        />
      </div>

      {/* Advanced Status Filter Pills */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200 dark:border-slate-800 shadow-subtle">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mr-1">
            Status Filter:
          </span>
          {(
            [
              { key: '', label: 'ALL MEMBERS' },
              { key: 'ACTIVE', label: 'ACTIVE' },
              { key: 'SUSPENDED', label: 'SUSPENDED' },
              { key: 'EXITED', label: 'EXITED' },
            ] as const
          ).map((item) => {
            const isSelected = statusFilter === item.key;
            return (
              <button
                key={item.key || 'all'}
                onClick={() => {
                  setStatusFilter(item.key as MemberStatus | '');
                  setCurrentPage(1);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 ${
                  isSelected
                    ? 'bg-emerald-700 text-white shadow-xs dark:bg-emerald-600'
                    : 'bg-slate-100 hover:bg-slate-200/70 text-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-300'
                }`}
                aria-pressed={isSelected}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">
          Showing <span className="font-semibold text-slate-800 dark:text-slate-200">{membersData.items.length}</span> of{' '}
          <span className="font-semibold text-slate-800 dark:text-slate-200">{membersData.total}</span> registered
        </div>
      </div>

      {/* Main DataTable */}
      <DataTable
        columns={columns}
        data={sortedMembers}
        keyExtractor={(m) => m.id}
        isLoading={isLoading}
        searchQuery={search}
        onSearchChange={(q) => {
          setSearch(q);
          setCurrentPage(1);
        }}
        searchPlaceholder="Search by member #, full legal name, or phone..."
        sortColumn={sortColumn}
        sortDirection={sortDirection}
        onSort={handleSort}
        onRowClick={(m) => navigate(`/members/${m.id}`)}
        pagination={{
          currentPage: membersData.page,
          totalPages: membersData.pages,
          totalItems: membersData.total,
          onPageChange: (p) => setCurrentPage(p),
        }}
        emptyMessage={
          search.trim() || statusFilter
            ? 'No members match the active search query or status filter.'
            : 'No cooperative members registered yet.'
        }
      />

      {/* Member Admission Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Register New Cooperative Member"
        maxWidth="lg"
      >
        {admissionError && (
          <Alert variant="error" className="mb-4">
            {admissionError}
          </Alert>
        )}

        <form onSubmit={handleRegisterMember} className="space-y-4">
          <div className="p-3 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 rounded-xl text-xs text-emerald-900 dark:text-emerald-200 flex items-start gap-2.5">
            <ShieldCheck className="h-4 w-4 text-emerald-700 dark:text-emerald-300 shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <strong className="block font-semibold">Statutory Membership Rule</strong>
              <span>
                Each approved shareholder is enrolled with exactly <strong>12 baseline shares</strong> valued at{' '}
                <strong>ETB 5,000.00 each (Total: ETB 60,000.00)</strong> credited into Share Capital Equity (GL Account 3010).
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label="Member Number" required>
              <input
                type="text"
                required
                value={formData.member_number}
                onChange={(e) =>
                  setFormData({ ...formData, member_number: e.target.value })
                }
                placeholder="e.g. MEM-151"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 font-mono"
              />
            </FormField>

            <FormField label="Full Legal Name" required>
              <input
                type="text"
                required
                value={formData.full_name}
                onChange={(e) =>
                  setFormData({ ...formData, full_name: e.target.value })
                }
                placeholder="e.g. Almaz Ayana (አልማዝ አያና)"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label="Phone Number (Ethiopian Mobile)" required>
              <input
                type="text"
                required
                value={formData.phone}
                onChange={(e) =>
                  setFormData({ ...formData, phone: e.target.value })
                }
                placeholder="+251911223344"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 font-mono"
              />
            </FormField>

            <FormField label="Email Address (Optional)">
              <input
                type="email"
                value={formData.email || ''}
                onChange={(e) =>
                  setFormData({ ...formData, email: e.target.value })
                }
                placeholder="shareholder@email.com"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
              />
            </FormField>
          </div>

          <FormField label="Residential Address / Woreda">
            <input
              type="text"
              value={formData.address || ''}
              onChange={(e) =>
                setFormData({ ...formData, address: e.target.value })
              }
              placeholder="e.g. Bole Sub-city, Woreda 03, House 412"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
            />
          </FormField>

          <FormField label="Date Joined (Gregorian / Ethiopian Sync)" required>
            <DualDatePicker
              value={formData.date_joined}
              onChange={(date) => setFormData({ ...formData, date_joined: date })}
            />
          </FormField>

          {/* Admission Fee & Statutory Share Pledge Options */}
          <div className="p-3.5 bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-xl space-y-2 text-xs">
            <label className="flex items-center gap-2.5 cursor-pointer text-slate-800 dark:text-slate-200 font-medium">
              <input
                type="checkbox"
                checked={formData.admission_fee_paid}
                onChange={(e) =>
                  setFormData({ ...formData, admission_fee_paid: e.target.checked })
                }
                className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 h-4 w-4"
              />
              <span>One-Time Admission Fee Verified (Account 4010)</span>
            </label>

            <label className="flex items-center gap-2.5 cursor-pointer text-slate-800 dark:text-slate-200 font-medium">
              <input
                type="checkbox"
                checked={formData.share_pledge_confirmed}
                onChange={(e) =>
                  setFormData({ ...formData, share_pledge_confirmed: e.target.checked })
                }
                className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 h-4 w-4"
              />
              <span>Statutory 12-Share Equity Subscription Pledged (Account 3010)</span>
            </label>
          </div>

          <FormField label="Registration Notes / Remarks">
            <textarea
              rows={2}
              value={formData.notes || ''}
              onChange={(e) =>
                setFormData({ ...formData, notes: e.target.value })
              }
              placeholder="Additional membership details, sponsor recommendations, or meeting minutes reference..."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-100 dark:border-slate-800">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={isSubmitting}>
              Register Member
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
