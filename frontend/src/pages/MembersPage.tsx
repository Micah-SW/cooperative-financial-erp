import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { membersApi } from '../api';
import {
  MemberCreate,
  MemberStatus,
  MemberSummary,
  PaginatedResult,
} from '../types';
import {
  Button,
  DataTable,
  Badge,
  Modal,
  FormField,
  DualDatePicker,
  DateDisplay,
  MoneyDisplay,
  Alert,
} from '../components/ui';
import { UserPlus, Eye, Users } from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const MembersPage: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [membersData, setMembersData] = useState<PaginatedResult<MemberSummary>>({
    items: [],
    total: 0,
    page: 1,
    per_page: 25,
    pages: 1,
  });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<MemberStatus | ''>('');
  const [currentPage, setCurrentPage] = useState(1);

  // Admission Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [admissionError, setAdmissionError] = useState<string | null>(null);

  const [formData, setFormData] = useState<MemberCreate>({
    member_number: '',
    full_name: '',
    phone: '+251',
    email: '',
    address: '',
    date_joined: new Date().toISOString().split('T')[0],
    notes: '',
  });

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

  const handleRegisterMember = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setAdmissionError(null);

    try {
      await membersApi.createMember(formData);
      setIsModalOpen(false);
      setFormData({
        member_number: '',
        full_name: '',
        phone: '+251',
        email: '',
        address: '',
        date_joined: new Date().toISOString().split('T')[0],
        notes: '',
      });
      loadMembers();
    } catch (err: unknown) {
      setAdmissionError(getErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  };

  const columns = [
    {
      header: 'Member #',
      accessor: (m: MemberSummary) => (
        <span className="font-mono font-semibold text-emerald-800 bg-emerald-50 px-2 py-0.5 rounded">
          {m.member_number}
        </span>
      ),
    },
    {
      header: 'Full Name',
      accessor: (m: MemberSummary) => (
        <div className="font-medium text-gray-900">{m.full_name}</div>
      ),
    },
    {
      header: 'Phone Number',
      accessor: (m: MemberSummary) => (
        <span className="font-mono text-gray-600 text-xs">{m.phone}</span>
      ),
    },
    {
      header: 'Status',
      accessor: (m: MemberSummary) => <Badge status={m.status} />,
      align: 'center' as const,
    },
    {
      header: 'Shareholding',
      accessor: (m: MemberSummary) => (
        <span className="text-gray-700 text-xs">
          {m.current_share_count} Shares (
          <MoneyDisplay amount={m.current_share_value} />)
        </span>
      ),
    },
    {
      header: 'Date Joined',
      accessor: (m: MemberSummary) => <DateDisplay date={m.date_joined} />,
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
        >
          <Eye className="h-3.5 w-3.5" />
          View
        </Button>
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
            <Users className="h-6 w-6 text-emerald-600" />
            Member Directory & Share Registry
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Official Register of {membersData.total} Women Cooperative Shareholders
          </p>
        </div>

        {isAdmin && (
          <Button
            variant="primary"
            onClick={() => setIsModalOpen(true)}
            className="gap-2 shrink-0"
          >
            <UserPlus className="h-4 w-4" />
            Register New Member
          </Button>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider mr-2">
          Filter by Status:
        </span>
        {(['', 'ACTIVE', 'EXITED', 'SUSPENDED'] as const).map((st) => (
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
            {st ? st : 'ALL MEMBERS'}
          </button>
        ))}
      </div>

      {/* Main Table */}
      <DataTable
        columns={columns}
        data={membersData.items}
        keyExtractor={(m) => m.id}
        isLoading={isLoading}
        searchQuery={search}
        onSearchChange={(q) => {
          setSearch(q);
          setCurrentPage(1);
        }}
        searchPlaceholder="Search by member #, name, or phone..."
        onRowClick={(m) => navigate(`/members/${m.id}`)}
        pagination={{
          currentPage: membersData.page,
          totalPages: membersData.pages,
          totalItems: membersData.total,
          onPageChange: (p) => setCurrentPage(p),
        }}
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
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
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
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label="Phone Number" required>
              <input
                type="text"
                required
                value={formData.phone}
                onChange={(e) =>
                  setFormData({ ...formData, phone: e.target.value })
                }
                placeholder="+251911223344"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
              />
            </FormField>

            <FormField label="Email Address">
              <input
                type="email"
                value={formData.email || ''}
                onChange={(e) =>
                  setFormData({ ...formData, email: e.target.value })
                }
                placeholder="optional@email.com"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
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
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <FormField label="Date Joined (Gregorian / Ethiopian Sync)" required>
            <DualDatePicker
              value={formData.date_joined}
              onChange={(date) => setFormData({ ...formData, date_joined: date })}
            />
          </FormField>

          <FormField label="Registration Notes / Remarks">
            <textarea
              rows={2}
              value={formData.notes || ''}
              onChange={(e) =>
                setFormData({ ...formData, notes: e.target.value })
              }
              placeholder="Additional membership details..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <div className="p-3 bg-emerald-50 rounded-lg text-xs text-emerald-800 border border-emerald-200">
            <strong>Statutory Rule:</strong> Upon admission, exactly 12 initial shares
            valued at ETB 5,000.00 each (Total: ETB 60,000.00) are registered in the
            member's immutable share capital ledger (GL Account 3010).
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-gray-100">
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
