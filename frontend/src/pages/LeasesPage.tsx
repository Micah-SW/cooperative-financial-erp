import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Building2,
  Key,
  Coins,
  ShieldCheck,
  Plus,
  RotateCcw,
  Receipt,
  CreditCard,
  Phone,
  Home,
} from 'lucide-react';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../context/LanguageContext';
import { leasesApi, CommercialLease, CreateLeasePayload, SecurityDepositPayload } from '../api/leases';
import { apiGet, getErrorMessage } from '../api/client';
import { bankApi } from '../api/bank';
import { useAuth } from '../context/AuthContext';
import type { BankAccountResponse } from '../types';
import type { RentInvoice } from '../api/leases';
type Unit = {
  id: string;
  unit_number: string;
  unit_type?: string;
  property_name: string;
  is_occupied: boolean;
  is_active: boolean;
};

import { KpiCard, DataTable, Column, Badge, Button, Modal, FormField } from '../components/ui';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

export const LeasesPage: React.FC = () => {
  const { toast } = useToast();
  const { language } = useLanguage();

  const [leases, setLeases] = useState<CommercialLease[]>([]);
  const [units, setUnits] = useState<Unit[]>([]);
  const { user } = useAuth();
  const write = ['ADMIN', 'OFFICER', 'TREASURER'].includes(user?.role || '');
  const collect = write || user?.role === 'CASHIER';
  const [banks, setBanks] = useState<BankAccountResponse[]>([]);
  const [history, setHistory] = useState<CommercialLease>();
  const [invoices, setInvoices] = useState<RentInvoice[]>();
  const [paying, setPaying] = useState<RentInvoice>();
  const [failure, setFailure] = useState('');
  const bankOptions = (
    <>
      <option value="">Select receiving account</option>
      {banks.map((b) => (
        <option key={b.id} value={b.id}>
          {b.bank_name} · {b.account_number.slice(-4)}
        </option>
      ))}
    </>
  );
  useEffect(() => {
    if (!history) return;
    let current = true;
    setInvoices(undefined);
    setFailure('');
    setPaying(undefined);
    leasesApi
      .listLeaseInvoices(history.id)
      .then((data) => {
        if (current) setInvoices(data);
      })
      .catch((e) => {
        if (current) setFailure(getErrorMessage(e));
      });
    return () => {
      current = false;
    };
  }, [history]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'ACTIVE' | 'EXPIRED' | 'TERMINATED'>('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  // Modals
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isDepositModalOpen, setIsDepositModalOpen] = useState(false);
  const [isInvoiceModalOpen, setIsInvoiceModalOpen] = useState(false);
  const [selectedLease, setSelectedLease] = useState<CommercialLease | null>(null);
  const [actionInProgress, setActionInProgress] = useState(false);

  // Forms state
  const [createForm, setCreateForm] = useState<CreateLeasePayload>({
    rental_unit_id: '',
    tenant_name: '',
    tenant_phone: '',
    tenant_email: '',
    monthly_rent: '',
    deposit_amount: '',
    annual_escalation_pct: '0.00',
    lease_start: new Date().toISOString().split('T')[0],
    lease_end: '',
    terms: '',
  });

  const [depositForm, setDepositForm] = useState<SecurityDepositPayload>({
    bank_account_id: '',
    bank_reference: '',
    payment_date: new Date().toISOString().split('T')[0],
  });

  const [invoiceForm, setInvoiceForm] = useState({
    period_label: new Date().toISOString().slice(0, 7),
    due_date: new Date().toISOString().split('T')[0],
  });

  // Load leases and property units
  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [leasesData, allUnits, accounts] = await Promise.all([
        leasesApi.getLeases(),
        apiGet<Unit[]>('/properties/unit-directory'),
        collect ? bankApi.listBankAccounts() : [],
      ]);
      const index = new Map(allUnits.map((u) => [u.id, u]));
      setLeases(
        leasesData.map((l) => ({
          ...l,
          property_name: index.get(l.rental_unit_id)?.property_name,
          unit_number: index.get(l.rental_unit_id)?.unit_number,
        })),
      );
      setUnits(allUnits.filter((u) => u.is_active));
      setBanks(accounts.filter((b) => b.is_active));
    } catch {
      toast.error(language === 'am' ? 'የኪራይ መረጃን ማምጣት አልተቻለም' : 'Failed to fetch lease records.');
    } finally {
      setLoading(false);
    }
  }, [collect, toast, language]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // KPIs
  const kpis = useMemo(() => {
    const activeLeases = leases.filter((l) => l.status === 'ACTIVE');
    const totalRent = activeLeases.reduce((acc, curr) => acc + (parseFloat(curr.monthly_rent) || 0), 0);
    const totalDeposits = leases.reduce((acc, curr) => {
      if (curr.security_deposit_status === 'HELD') {
        return acc + (parseFloat(curr.deposit_amount) || 0);
      }
      return acc;
    }, 0);

    const totalUnitsCount = units.length;
    const occupancyRate = totalUnitsCount
      ? ((units.filter((u) => u.is_occupied).length / totalUnitsCount) * 100).toFixed(1) + '%'
      : '—';

    return {
      activeCount: activeLeases.length,
      occupancyRate,
      monthlyInflow: totalRent.toFixed(2),
      escrowDeposits: totalDeposits.toFixed(2),
    };
  }, [leases, units]);

  // Filtered leases
  const filteredLeases = useMemo(() => {
    let list = leases;
    if (statusFilter !== 'ALL') {
      list = list.filter((l) => l.status === statusFilter);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter(
        (l) =>
          l.tenant_name.toLowerCase().includes(q) ||
          l.lease_number.toLowerCase().includes(q) ||
          l.tenant_phone.includes(q) ||
          (l.property_name && l.property_name.toLowerCase().includes(q)),
      );
    }
    return list;
  }, [leases, statusFilter, searchQuery]);

  // Handlers
  const handleCreateLease = async (e: React.FormEvent) => {
    e.preventDefault();
    if (
      !createForm.rental_unit_id ||
      !createForm.tenant_name.trim() ||
      !createForm.tenant_phone.trim()
    ) {
      toast.warning(
        language === 'am' ? 'እባክዎ አስፈላጊ የሆኑትን ክፍሎች ይሙሉ' : 'Please fill all required lease fields.',
      );
      return;
    }

    setActionInProgress(true);
    try {
      await leasesApi.createLease({
        ...createForm,
        lease_end: createForm.lease_end || null,
        deposit_amount: createForm.deposit_amount || '0.00',
        annual_escalation_pct: createForm.annual_escalation_pct || '0.00',
      });
      setCreateForm({
        ...createForm,
        rental_unit_id: '',
        tenant_name: '',
        tenant_phone: '',
        tenant_email: '',
        monthly_rent: '',
        deposit_amount: '',
        terms: '',
        lease_end: '',
        annual_escalation_pct: '0.00',
      });
      toast.success(
        language === 'am' ? 'የኪራይ ውል በተሳካ ሁኔታ ተመዝግቧል' : 'Commercial lease created successfully.',
      );
      setIsCreateModalOpen(false);
      await loadData();
    } catch {
      toast.error(language === 'am' ? 'የኪራይ ውል መመዝገብ አልተቻለም' : 'Failed to create commercial lease.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handleRecordDeposit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedLease) return;
    if (!depositForm.bank_reference.trim()) {
      toast.warning(language === 'am' ? 'የባንክ ማመሳከሪያ ቁጥር ያስገቡ' : 'Please enter bank deposit reference.');
      return;
    }

    setActionInProgress(true);
    try {
      await leasesApi.recordSecurityDeposit(selectedLease.id, depositForm);
      toast.success(
        language === 'am'
          ? 'የዋስትና ገንዘብ በGL 2030 እዳ ተመዝግቧል'
          : 'Security deposit recorded to GL 2030 escrow liability.',
      );
      setIsDepositModalOpen(false);
      setSelectedLease(null);
      await loadData();
    } catch {
      toast.error(language === 'am' ? 'የዋስትና ገንዘብ መመዝገብ አልተቻለም' : 'Failed to record security deposit.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handleGenerateInvoice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedLease) return;

    setActionInProgress(true);
    try {
      await leasesApi.generateInvoice(selectedLease.id, invoiceForm.period_label, invoiceForm.due_date);
      toast.success(
        language === 'am' ? 'ወርሃዊ የኪራይ ደረሰኝ ተዘጋጅቷል' : 'Monthly rent invoice issued successfully.',
      );
      setIsInvoiceModalOpen(false);
      setSelectedLease(null);
    } catch {
      toast.error(language === 'am' ? 'ደረሰኝ ማመንጨት አልተቻለም' : 'Failed to generate rent invoice.');
    } finally {
      setActionInProgress(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'ACTIVE':
        return (
          <Badge variant="success" dot>
            {language === 'am' ? 'ውል ላይ ያለ' : 'Active Tenancy'}
          </Badge>
        );
      case 'EXPIRED':
        return <Badge variant="warning">{language === 'am' ? 'ጊዜው ያለፈበት' : 'Expired'}</Badge>;
      case 'TERMINATED':
        return <Badge variant="danger">{language === 'am' ? 'የተቋረጠ' : 'Terminated'}</Badge>;
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  const getDepositBadge = (status: string) => {
    switch (status) {
      case 'HELD':
        return (
          <Badge variant="success">
            {language === 'am' ? 'በእስክሮው ተይዟል (GL 2030)' : 'Held in Escrow'}
          </Badge>
        );
      case 'NOT_PAID':
        return <Badge variant="danger">{language === 'am' ? 'ያልተከፈለ' : 'Deposit Unpaid'}</Badge>;
      case 'REFUNDED':
        return <Badge variant="neutral">{language === 'am' ? 'ተመላሽ የተደረገ' : 'Refunded'}</Badge>;
      default:
        return <Badge variant="warning">{status}</Badge>;
    }
  };

  const columns: Column<CommercialLease>[] = [
    {
      header: language === 'am' ? 'የውል ቁጥር' : 'Lease Number',
      accessor: (l: CommercialLease) => (
        <div>
          <span className="font-mono font-semibold text-xs text-slate-900 dark:text-slate-100">
            {l.lease_number}
          </span>
          <p className="text-[11px] text-slate-500">
            {l.property_name || '—'} - {l.unit_number || 'Unit'}
          </p>
        </div>
      ),
    },
    {
      header: language === 'am' ? 'ተከራይ' : 'Tenant Name',
      accessor: (l: CommercialLease) => (
        <div>
          <span className="font-semibold text-slate-900 dark:text-slate-100 text-xs">
            {l.tenant_name}
          </span>
          <p className="text-[11px] text-slate-500 font-mono flex items-center gap-1">
            <Phone className="w-3 h-3" />
            {l.tenant_phone}
          </p>
        </div>
      ),
    },
    {
      header: language === 'am' ? 'ወርሃዊ ኪራይ (ብር)' : 'Monthly Rent (ETB)',
      accessor: (l: CommercialLease) => (
        <span className="font-tabular tnum font-semibold text-slate-900 dark:text-slate-100">
          {formatMoney(l.monthly_rent)}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'የዋስትና ገንዘብ (GL 2030)' : 'Security Deposit (Escrow)',
      accessor: (l: CommercialLease) => (
        <div className="flex flex-col gap-0.5">
          <span className="font-tabular tnum font-medium text-slate-800 dark:text-slate-200">
            {formatMoney(l.deposit_amount)}
          </span>
          {getDepositBadge(l.security_deposit_status)}
        </div>
      ),
    },
    {
      header: language === 'am' ? 'የውል ጊዜ' : 'Lease Term',
      accessor: (l: CommercialLease) => (
        <div className="text-xs text-slate-600 dark:text-slate-400">
          <span>{formatDualDate(l.lease_start, language === 'am' ? 'am' : 'en')}</span>
          {l.lease_end && (
            <p className="text-[11px] text-slate-400">
              to {formatDualDate(l.lease_end, language === 'am' ? 'am' : 'en')}
            </p>
          )}
        </div>
      ),
    },
    {
      header: language === 'am' ? 'ሁኔታ' : 'Status',
      accessor: (l: CommercialLease) => getStatusBadge(l.status),
    },
    {
      header: language === 'am' ? 'እርምጃዎች' : 'Actions',
      accessor: (l: CommercialLease) => (
        <div className="flex items-center space-x-2">
          <Button size="sm" variant="outline" onClick={() => setHistory(l)}>
            Invoices
          </Button>
          {collect &&
            l.status === 'ACTIVE' &&
            Number(l.deposit_amount) > 0 &&
            l.security_deposit_status === 'NOT_PAID' && (
              <Button
                size="sm"
                variant="outline"
                className="text-xs text-amber-700 border-amber-300 hover:bg-amber-50 dark:text-amber-400 dark:border-amber-800"
                onClick={() => {
                  setSelectedLease(l);
                  setDepositForm({ ...depositForm, bank_reference: '', bank_account_id: '' });
                  setIsDepositModalOpen(true);
                }}
              >
                <CreditCard className="w-3.5 h-3.5 mr-1" />
                {language === 'am' ? 'ዋስትና መዝግብ' : 'Deposit'}
              </Button>
            )}
          {write && l.status === 'ACTIVE' && (
            <Button
              size="sm"
              variant="outline"
              className="text-xs text-emerald-700 border-emerald-300 hover:bg-emerald-50 dark:text-emerald-400 dark:border-emerald-800"
              onClick={() => {
                setSelectedLease(l);
                setIsInvoiceModalOpen(true);
              }}
            >
              <Receipt className="w-3.5 h-3.5 mr-1" />
              {language === 'am' ? 'ደረሰኝ አውጣ' : 'Invoice'}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-5">
        <div>
          <h1 className="text-2xl font-serif font-bold text-slate-900 dark:text-white flex items-center gap-2.5">
            <Building2 className="w-7 h-7 text-emerald-700 dark:text-emerald-500" />
            {language === 'am' ? 'የንግድ ቤቶች ኪራይ አስተዳደር' : 'Leases'}
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            {language === 'am'
              ? 'የሱቆች ኪራይ ውል፣ የተከራዮች ዋስትና ሂሳብ (GL 2030) እና የህብረት ሥራ ማህበር የኪራይ ገቢ (GL 4020, UBR-3)'
              : 'Review tenant agreements, security deposits and rental income.'}
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <Button variant="outline" size="sm" onClick={loadData} disabled={loading}>
            <RotateCcw className={`w-4 h-4 mr-1.5 ${loading ? 'animate-spin' : ''}`} />
            {language === 'am' ? 'አድስ' : 'Refresh'}
          </Button>
          {write && (
            <Button variant="primary" size="sm" onClick={() => setIsCreateModalOpen(true)}>
              <Plus className="w-4 h-4 mr-1.5" />
              {language === 'am' ? 'አዲስ የኪራይ ውል' : 'New Lease Agreement'}
            </Button>
          )}
        </div>
      </div>

      {/* KPI Overview Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title={language === 'am' ? 'ንቁ የኪራይ ውሎች' : 'Active Tenancies'}
          value={kpis.activeCount}
          icon={Key}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'ተከራይ ያሉባቸው ክፍሎች' : 'Contracted commercial units'}
        />
        <KpiCard
          title={language === 'am' ? 'የይዞታ ምጣኔ (Occupancy)' : 'Occupancy Rate'}
          value={kpis.occupancyRate}
          icon={Home}
          isLoading={loading}
          variant="primary"
          subtitle={language === 'am' ? 'የሱቆች አጠቃቀም ደረጃ' : 'Capacity utilization'}
        />
        <KpiCard
          title={language === 'am' ? 'ወርሃዊ የኪራይ ገቢ' : 'Monthly Rental Revenue'}
          value={formatMoney(kpis.monthlyInflow)}
          icon={Coins}
          isLoading={loading}
          variant="default"
          subtitle={
            language === 'am' ? 'ወደ ህብረት ሥራ ማህበሩ ገቢ (GL 4020)' : 'Credited to Union Fund (UBR-3)'
          }
        />
        <KpiCard
          title={language === 'am' ? 'የተያዘ የዋስትና ገንዘብ' : 'Escrow Deposits Held'}
          value={formatMoney(kpis.escrowDeposits)}
          icon={ShieldCheck}
          isLoading={loading}
          variant="success"
          subtitle={language === 'am' ? 'የተከራይ ዋስትና እዳ (GL 2030)' : 'Tenant Deposit Escrow (GL 2030)'}
        />
      </div>

      {/* Statutory Protection Banner (UBR-3) */}
      <div className="p-3.5 bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/50 rounded-xl text-xs flex items-center gap-3">
        <ShieldCheck className="w-5 h-5 text-emerald-700 dark:text-emerald-400 shrink-0" />
        <p className="text-slate-700 dark:text-slate-300">
          <strong className="text-slate-900 dark:text-white font-semibold">
            {language === 'am'
              ? 'የህብረት ሥራ መተዳደሪያ ደንብ UBR-3 ጥበቃ፦'
              : 'Statutory Bylaw UBR-3 Property Revenue Safeguard:'}
          </strong>{' '}
          {language === 'am'
            ? 'ከንግድ ህንፃዎች የሚገኝ ማንኛውም የኪራይ ገቢ በቀጥታ ወደ ማህበሩ የልማት ፈንድ (GL 4020) ገቢ የሚደረግ ሲሆን፣ ለአባላት ክፍፍል አይውልም።'
            : '100% of commercial property rental income is credited strictly to Union Revenue (GL 4020) and capital funds; zero member dividend distribution.'}
        </p>
      </div>

      {/* Filters & Search */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex gap-2">
          {(['ALL', 'ACTIVE', 'EXPIRED', 'TERMINATED'] as const).map((status) => (
            <button
              key={status}
              onClick={() => setStatusFilter(status)}
              className={`text-xs px-3 py-1.5 rounded-lg border transition-colors ${
                statusFilter === status
                  ? 'bg-slate-900 text-white dark:bg-emerald-700 dark:border-emerald-600 font-semibold'
                  : 'bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-800 hover:bg-slate-50'
              }`}
            >
              {status === 'ALL'
                ? language === 'am'
                  ? 'ሁሉም ውሎች'
                  : 'All Leases'
                : status === 'ACTIVE'
                  ? language === 'am'
                    ? 'ውል ላይ ያሉ'
                    : 'Active'
                  : status === 'EXPIRED'
                    ? language === 'am'
                      ? 'ጊዜያቸው ያለፈባቸው'
                      : 'Expired'
                    : language === 'am'
                      ? 'የተቋረጡ'
                      : 'Terminated'}
            </button>
          ))}
        </div>

        <div className="w-full sm:w-64">
          <input
            type="text"
            placeholder={language === 'am' ? 'በተከራይ ወይም በውል ቁጥር ፈልግ...' : 'Search tenant or lease #...'}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full text-xs px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-hidden focus:ring-2 focus:ring-emerald-600"
          />
        </div>
      </div>

      {/* Main Leases DataTable */}
      <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
        <DataTable
          columns={columns}
          data={filteredLeases}
          keyExtractor={(item) => item.id}
          isLoading={loading}
        />
      </div>

      {/* New Lease Modal */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title={language === 'am' ? 'አዲስ የንግድ ቤት ኪራይ ውል ማዘጋጃ' : 'Create Commercial Lease Agreement'}
      >
        <form onSubmit={handleCreateLease} className="space-y-4">
          <FormField label={language === 'am' ? 'የንግድ ክፍል (ዩኒት) *' : 'Commercial Unit *'}>
            <select
              required
              value={createForm.rental_unit_id}
              onChange={(e) => setCreateForm({ ...createForm, rental_unit_id: e.target.value })}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
            >
              <option value="">Select a vacant unit</option>
              {units
                .filter((u) => !u.is_occupied)
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.property_name} - {u.unit_number} ({u.unit_type || 'Unit'})
                  </option>
                ))}
            </select>
          </FormField>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label={language === 'am' ? 'የተከራይ ስም *' : 'Tenant Name / Business *'}>
              <input
                type="text"
                required
                value={createForm.tenant_name}
                onChange={(e) => setCreateForm({ ...createForm, tenant_name: e.target.value })}
                placeholder="Business or Individual Name"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'ስልክ ቁጥር *' : 'Tenant Phone *'}>
              <input
                type="text"
                required
                value={createForm.tenant_phone}
                onChange={(e) => setCreateForm({ ...createForm, tenant_phone: e.target.value })}
                placeholder="+251 9..."
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <FormField label={language === 'am' ? 'ወርሃዊ ኪራይ (ብር) *' : 'Monthly Rent (ETB) *'}>
              <input
                type="number"
                step="0.01"
                required
                value={createForm.monthly_rent}
                onChange={(e) => setCreateForm({ ...createForm, monthly_rent: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'የዋስትና መጠን (ብር)' : 'Security Deposit (ETB)'}>
              <input
                type="number"
                step="0.01"
                value={createForm.deposit_amount || ''}
                onChange={(e) => setCreateForm({ ...createForm, deposit_amount: e.target.value })}
                placeholder="2 months rent"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'የዓመት ጭማሪ (%)' : 'Annual Escalation (%)'}>
              <input
                type="number"
                step="0.01"
                value={createForm.annual_escalation_pct || ''}
                onChange={(e) => setCreateForm({ ...createForm, annual_escalation_pct: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label={language === 'am' ? 'ውል የሚጀምርበት ቀን *' : 'Lease Start Date *'}>
              <input
                type="date"
                required
                value={createForm.lease_start}
                onChange={(e) => setCreateForm({ ...createForm, lease_start: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'ውል የሚያበቃበት ቀን' : 'Lease End Date'}>
              <input
                type="date"
                value={createForm.lease_end || ''}
                onChange={(e) => setCreateForm({ ...createForm, lease_end: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>
          </div>

          <div className="flex justify-end space-x-3 pt-3 border-t border-slate-200 dark:border-slate-800">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsCreateModalOpen(false)}
              disabled={actionInProgress}
            >
              {language === 'am' ? 'ሰርዝ' : 'Cancel'}
            </Button>
            <Button type="submit" variant="primary" disabled={actionInProgress}>
              {actionInProgress
                ? language === 'am'
                  ? 'በመመዝገብ ላይ...'
                  : 'Recording...'
                : language === 'am'
                  ? 'ውሉን መዝግብ'
                  : 'Create Lease'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Record Deposit Modal */}
      <Modal
        isOpen={isDepositModalOpen}
        onClose={() => setIsDepositModalOpen(false)}
        title={language === 'am' ? 'የተከራይ ዋስትና ገንዘብ መመዝገቢያ (GL 2030)' : 'Record Tenant Security Deposit'}
      >
        {selectedLease && (
          <form onSubmit={handleRecordDeposit} className="space-y-4">
            <div className="work-form">
              <label>
                Receiving bank
                <select
                  required
                  value={depositForm.bank_account_id}
                  onChange={(e) => setDepositForm({ ...depositForm, bank_account_id: e.target.value })}
                >
                  {bankOptions}
                </select>
              </label>
            </div>
            <div className="p-3 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 rounded-lg text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'ተከራይ' : 'Tenant'}:</span>
                <span className="font-semibold text-slate-800 dark:text-slate-200">
                  {selectedLease.tenant_name}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">
                  {language === 'am' ? 'የዋስትና መጠን' : 'Deposit Amount'}:
                </span>
                <span className="font-bold text-amber-800 dark:text-amber-400 font-tabular">
                  {formatMoney(selectedLease.deposit_amount)}
                </span>
              </div>
              <p className="text-[11px] text-slate-500 mt-1">
                Posting: Dr 1010 Bank / Cr 2030 Tenant Deposit Escrow Liability
              </p>
            </div>

            <FormField label={language === 'am' ? 'የባንክ ማመሳከሪያ ቁጥር *' : 'Bank Reference Number *'}>
              <input
                type="text"
                required
                value={depositForm.bank_reference}
                onChange={(e) => setDepositForm({ ...depositForm, bank_reference: e.target.value })}
                placeholder="CBE-DEP-REF-..."
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'የክፍያ ቀን *' : 'Payment Date *'}>
              <input
                type="date"
                required
                value={depositForm.payment_date}
                onChange={(e) => setDepositForm({ ...depositForm, payment_date: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <div className="flex justify-end space-x-3 pt-3">
              <Button
                type="button"
                variant="outline"
                onClick={() => setIsDepositModalOpen(false)}
                disabled={actionInProgress}
              >
                {language === 'am' ? 'ሰርዝ' : 'Cancel'}
              </Button>
              <Button type="submit" variant="primary" disabled={actionInProgress}>
                {actionInProgress
                  ? language === 'am'
                    ? 'በመመዝገብ ላይ...'
                    : 'Recording...'
                  : language === 'am'
                    ? 'ዋስትናውን መዝግብ'
                    : 'Confirm Escrow Deposit'}
              </Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Generate Monthly Invoice Modal */}
      <Modal
        isOpen={isInvoiceModalOpen}
        onClose={() => setIsInvoiceModalOpen(false)}
        title={language === 'am' ? 'ወርሃዊ የኪራይ ደረሰኝ ማመንጫ' : 'Issue Monthly Rent Invoice'}
      >
        {selectedLease && (
          <form onSubmit={handleGenerateInvoice} className="space-y-4">
            <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/50 rounded-lg text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'ተከራይ' : 'Tenant'}:</span>
                <span className="font-semibold text-slate-800 dark:text-slate-200">
                  {selectedLease.tenant_name}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'የኪራይ መጠን' : 'Rent Amount'}:</span>
                <span className="font-bold text-emerald-700 dark:text-emerald-400 font-tabular">
                  {formatMoney(selectedLease.monthly_rent)}
                </span>
              </div>
            </div>

            <FormField label={language === 'am' ? 'የክፍለ-ጊዜ መለያ *' : 'Period Label *'}>
              <input
                type="text"
                required
                value={invoiceForm.period_label}
                onChange={(e) => setInvoiceForm({ ...invoiceForm, period_label: e.target.value })}
                placeholder="e.g. 2024-11 (Hidar 2017)"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'የክፍያ ማብቂያ ቀን *' : 'Due Date *'}>
              <input
                type="date"
                required
                value={invoiceForm.due_date}
                onChange={(e) => setInvoiceForm({ ...invoiceForm, due_date: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <div className="flex justify-end space-x-3 pt-3">
              <Button
                type="button"
                variant="outline"
                onClick={() => setIsInvoiceModalOpen(false)}
                disabled={actionInProgress}
              >
                {language === 'am' ? 'ሰርዝ' : 'Cancel'}
              </Button>
              <Button type="submit" variant="primary" disabled={actionInProgress}>
                {actionInProgress
                  ? language === 'am'
                    ? 'በማመንጨት ላይ...'
                    : 'Generating...'
                  : language === 'am'
                    ? 'ደረሰኝ አውጣ'
                    : 'Issue Invoice'}
              </Button>
            </div>
          </form>
        )}
      </Modal>
      <Modal
        title={history?.tenant_name + ' · Rent invoices'}
        isOpen={!!history}
        onClose={() => {
          if (!actionInProgress) setHistory(undefined);
        }}
      >
        <div className="work-form">
          {failure && (
            <p role="alert" className="text-rose-700 dark:text-rose-300">
              {failure}
            </p>
          )}
          {!failure && !invoices && <p role="status">Loading invoices…</p>}
          {invoices?.length === 0 && <p>No invoices issued for this lease.</p>}
          {paying ? (
            <form
              className="work-form"
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                setActionInProgress(true);
                setFailure('');
                try {
                  const saved = await leasesApi.payInvoice(paying.id, {
                    amount: String(f.get('amount')),
                    payment_date: String(f.get('date')),
                    bank_reference: String(f.get('reference')).trim(),
                    bank_account_id: String(f.get('bank')),
                  });
                  setInvoices((current) => current?.map((row) => (row.id === saved.id ? saved : row)));
                  setPaying(undefined);
                  toast.success('Payment recorded.');
                } catch (e) {
                  setFailure(getErrorMessage(e));
                } finally {
                  setActionInProgress(false);
                }
              }}
            >
              <strong>
                {paying.invoice_number} · {paying.period_label}
              </strong>
              <label>
                Receiving bank
                <select required name="bank">
                  {bankOptions}
                </select>
              </label>
              <label>
                Bank reference
                <input required name="reference" maxLength={100} />
              </label>
              <label>
                Payment date
                <input type="date" required name="date" />
              </label>
              <label>
                Amount (ETB)
                <input
                  required
                  type="number"
                  min="0.01"
                  step="0.01"
                  name="amount"
                  max={(Number(paying.rent_amount) - Number(paying.paid_amount)).toFixed(2)}
                />
              </label>
              <div className="toolbar">
                <Button
                  type="button"
                  variant="outline"
                  disabled={actionInProgress}
                  onClick={() => {
                    setPaying(undefined);
                    setFailure('');
                  }}
                >
                  Back
                </Button>
                <Button type="submit" isLoading={actionInProgress}>
                  Record payment
                </Button>
              </div>
            </form>
          ) : (
            invoices?.map((row) => (
              <div key={row.id} className="border-b pb-4">
                <div className="toolbar">
                  <strong>
                    {row.invoice_number} · {row.period_label}
                  </strong>
                  <span>{row.status.replace(/_/g, ' ')}</span>
                </div>
                <p className="my-2">
                  Due {row.due_date} · {formatMoney(row.paid_amount)} paid of{' '}
                  {formatMoney(row.rent_amount)}
                </p>
                {collect && ['ISSUED', 'PARTIALLY_PAID'].includes(row.status) && (
                  <Button size="sm" onClick={() => setPaying(row)}>
                    Add payment
                  </Button>
                )}
              </div>
            ))
          )}
        </div>
      </Modal>
    </div>
  );
};
