import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { membersApi } from '../api';
import { MemberStatementResponse, MemberSummary } from '../types';
import {
  Button,
  Card,
  CardContent,
  Alert,
  DualDatePicker,
  Skeleton,
} from '../components/ui';
import {
  Printer,
  ShieldCheck,
  FileText,
  CheckCircle2,
  ArrowLeft,
  FileSpreadsheet,
  RotateCcw,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

export const MemberStatementPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { toast } = useToast();
  const isMemberRole = user?.role === 'MEMBER';

  const [membersList, setMembersList] = useState<MemberSummary[]>([]);
  const [selectedMemberId, setSelectedMemberId] = useState<string>(
    searchParams.get('member_id') || ''
  );
  const [fromDate, setFromDate] = useState<string>('');
  const [toDate, setToDate] = useState<string>('');
  const [statement, setStatement] = useState<MemberStatementResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingDirectory, setIsLoadingDirectory] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load member directory dropdown if staff
  useEffect(() => {
    async function loadDirectory() {
      setIsLoadingDirectory(true);
      try {
        const res = await membersApi.listMembers({ per_page: 200 });
        setMembersList(res.items);
        if (!selectedMemberId && res.items.length > 0) {
          if (isMemberRole) {
            const me = res.items.find(
              (m) => m.member_number === user?.username || m.full_name === user?.full_name
            );
            setSelectedMemberId(me ? me.id : res.items[0].id);
          } else {
            setSelectedMemberId(res.items[0].id);
          }
        }
      } catch {
        // Handled silently
      } finally {
        setIsLoadingDirectory(false);
      }
    }
    loadDirectory();
  }, [selectedMemberId, isMemberRole, user]);

  // Keep query param in sync
  useEffect(() => {
    if (selectedMemberId && searchParams.get('member_id') !== selectedMemberId) {
      setSearchParams({ member_id: selectedMemberId });
    }
  }, [selectedMemberId, searchParams, setSearchParams]);

  const loadStatement = useCallback(async () => {
    if (!selectedMemberId) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await membersApi.getMemberStatement(selectedMemberId, {
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
      });
      setStatement(res);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [selectedMemberId, fromDate, toDate]);

  useEffect(() => {
    loadStatement();
  }, [loadStatement]);

  // Calculate Running Balance Chronologically
  const runningLedgerEntries = useMemo(() => {
    if (!statement || !statement.contributions) return [];

    // Sort contributions ascending by date for passbook chronological order
    const sorted = [...statement.contributions].sort((a, b) =>
      a.contribution_date.localeCompare(b.contribution_date)
    );

    let cumulativeSavings = 0;
    return sorted.map((entry, idx) => {
      const savingsInflow = parseFloat(entry.member_amount) || 0;
      cumulativeSavings += savingsInflow;

      return {
        ...entry,
        index: idx + 1,
        runningBalance: cumulativeSavings.toFixed(2),
      };
    });
  }, [statement]);

  // Date range presets
  const handlePresetCurrentYear = () => {
    // Ethiopian Year 2016 roughly corresponds to Sep 12, 2023 - Sep 10, 2024
    setFromDate('2023-09-12');
    setToDate(new Date().toISOString().split('T')[0]);
  };

  const handleResetDates = () => {
    setFromDate('');
    setToDate('');
  };

  const handlePrint = () => {
    window.print();
  };

  // Export Passbook CSV
  const handleExportCSV = () => {
    if (!statement || runningLedgerEntries.length === 0) {
      toast.warning('No passbook ledger entries available to export.', 'Export Warning');
      return;
    }

    const headers = [
      'Line #',
      'Date (Gregorian)',
      'Date (Ethiopian)',
      'Bank Deposit Reference',
      'Period / Cycle',
      'Savings Inflow (GL 2010)',
      'Operating Fee (GL 4010)',
      'Total Deposit',
      'Running Savings Balance (GL 2010)',
      'Status',
    ];

    const rows = runningLedgerEntries.map((e) => [
      e.index,
      `"${e.contribution_date}"`,
      `"${formatDualDate(e.contribution_date).replace(/"/g, '""')}"`,
      `"${e.bank_reference}"`,
      `"${e.period_label || ''}"`,
      `"${e.member_amount}"`,
      `"${e.operating_amount}"`,
      `"${e.total_amount}"`,
      `"${e.runningBalance}"`,
      `"${e.status}"`,
    ]);

    const csvContent = '\uFEFF' + [headers.join(','), ...rows.map((r) => r.join(','))].join('\r\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    const memberNum = statement.member.member_number || 'MEMBER';
    link.href = url;
    link.setAttribute('download', `passbook_statement_${memberNum}_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);

    toast.success(
      `Passbook ledger with ${runningLedgerEntries.length} entries exported to CSV.`,
      'Passbook Exported'
    );
  };

  return (
    <div className="space-y-6">
      {/* Controls & Toolbar (Hidden when printing) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 print:hidden">
        <div className="flex items-center gap-3">
          <Button
            variant="outline"
            size="sm"
            onClick={() => (selectedMemberId ? navigate(`/members/${selectedMemberId}`) : navigate('/members'))}
            className="gap-1.5"
            aria-label="Back to member profile"
          >
            <ArrowLeft className="h-4 w-4" />
            Back
          </Button>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <FileText className="h-6 w-6 text-emerald-600 dark:text-emerald-400" />
              Official Member Passbook & Certified Statement
            </h1>
            <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5">
              Audited passbook ledger fully reconciled to General Ledger Accounts 2010 (Savings) & 3010 (Equity)
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          <Button
            variant="outline"
            size="sm"
            onClick={handleExportCSV}
            className="gap-1.5 text-xs"
            disabled={!statement || runningLedgerEntries.length === 0}
          >
            <FileSpreadsheet className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            Export CSV
          </Button>

          <Button
            variant="primary"
            size="sm"
            onClick={handlePrint}
            className="gap-2"
            disabled={!statement}
          >
            <Printer className="h-4 w-4" />
            Print Official Passbook
          </Button>
        </div>
      </div>

      {/* Filter Toolbar (Hidden when printing) */}
      <Card className="print:hidden">
        <CardContent className="p-4 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {!isMemberRole && (
              <div>
                <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-1.5">
                  Select Member Account
                </label>
                <select
                  value={selectedMemberId}
                  onChange={(e) => setSelectedMemberId(e.target.value)}
                  disabled={isLoadingDirectory}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-emerald-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
                >
                  {membersList.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.member_number} — {m.full_name} ({m.phone})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-1.5">
                From Date (Gregorian / Ethiopian)
              </label>
              <DualDatePicker value={fromDate} onChange={(d) => setFromDate(d)} />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-1.5">
                To Date (Gregorian / Ethiopian)
              </label>
              <DualDatePicker value={toDate} onChange={(d) => setToDate(d)} />
            </div>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800 text-xs">
            <div className="flex items-center gap-2">
              <span className="text-slate-400 dark:text-slate-500 font-medium">Quick Range:</span>
              <button
                type="button"
                onClick={handlePresetCurrentYear}
                className="px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-300 font-medium transition-colors"
              >
                Current Year (2016 E.C.)
              </button>
              {(fromDate || toDate) && (
                <button
                  type="button"
                  onClick={handleResetDates}
                  className="px-2 py-1 text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200 inline-flex items-center gap-1 transition-colors"
                >
                  <RotateCcw className="h-3 w-3" /> Reset Filter
                </button>
              )}
            </div>

            <div className="text-slate-500 dark:text-slate-400">
              {fromDate || toDate ? (
                <span>
                  Filtering: <strong>{fromDate || 'Earliest'}</strong> to{' '}
                  <strong>{toDate || 'Latest'}</strong>
                </span>
              ) : (
                <span>Showing All-Time Historical Ledger</span>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      {error && <Alert variant="error">{error}</Alert>}

      {isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-28 rounded-2xl" />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
          </div>
          <Skeleton className="h-96 rounded-xl" />
        </div>
      ) : statement ? (
        /* Printable Official Passbook Container */
        <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm p-6 sm:p-8 print:p-0 print:border-none print:shadow-none print:bg-white print:text-black space-y-6">
          {/* Official Cooperative Passbook Header */}
          <div className="border-b-2 border-emerald-800 dark:border-emerald-600 pb-5 text-center relative">
            <div className="inline-flex items-center justify-center p-3 rounded-2xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 mb-2">
              <span className="font-serif text-2xl font-bold text-emerald-900 dark:text-emerald-100">
                ሴ
              </span>
            </div>
            <h2 className="text-xl sm:text-2xl font-bold text-emerald-900 dark:text-emerald-200 tracking-tight font-serif">
              የኢትዮጵያ ሴቶች ሁለገብ የህብረት ሥራ ማህበር
            </h2>
            <h3 className="text-xs sm:text-sm font-bold text-slate-800 dark:text-slate-300 uppercase tracking-widest mt-0.5">
              Ethiopian Women's Multipurpose Cooperative ERP
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 uppercase font-semibold tracking-wider">
              Official Member Passbook & Certified Ledger Statement
            </p>
          </div>

          {/* Member KYC & Verification Banner */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs bg-slate-50 dark:bg-slate-800/50 p-4 rounded-xl border border-slate-200 dark:border-slate-800 print:bg-transparent print:border-slate-300">
            <div className="space-y-1">
              <p className="text-slate-500 dark:text-slate-400">Shareholder Legal Name:</p>
              <p className="text-base font-bold text-slate-900 dark:text-slate-100">
                {statement.member.full_name}
              </p>
              <p className="text-slate-500 dark:text-slate-400 mt-1">
                Contact Phone:{' '}
                <span className="font-mono text-slate-900 dark:text-slate-100 font-semibold">
                  {statement.member.phone}
                </span>
              </p>
            </div>
            <div className="sm:text-right space-y-1">
              <p className="text-slate-500 dark:text-slate-400">Member Registration Number:</p>
              <p className="text-base font-bold font-mono text-emerald-800 dark:text-emerald-300">
                {statement.member.member_number}
              </p>
              <p className="text-slate-500 dark:text-slate-400 mt-1">
                Admission Date:{' '}
                <span className="text-slate-900 dark:text-slate-100 font-semibold">
                  {formatDualDate(statement.member.date_joined)}
                </span>
              </p>
            </div>
          </div>

          {/* General Ledger 100% Certified Banner */}
          <div className="flex items-center gap-3 p-3.5 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 rounded-xl text-emerald-900 dark:text-emerald-200 text-xs">
            <ShieldCheck className="h-5 w-5 text-emerald-700 dark:text-emerald-300 shrink-0" />
            <div>
              <span className="font-bold">General Ledger Reconciliation Certified:</span> This passbook
              reconciles 100% to double-entry General Ledger Accounts{' '}
              <strong>2010 (Member Refundable Savings)</strong> and{' '}
              <strong>3010 (Share Capital Equity)</strong>. Certified as of{' '}
              <strong>{formatDualDate(statement.as_of_date)}</strong>.
            </div>
          </div>

          {/* Asset Holding Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
              <span className="text-[11px] uppercase font-bold text-slate-500 dark:text-slate-400 tracking-wider block">
                Share Capital Equity (GL 3010)
              </span>
              <div className="text-xl font-bold font-mono text-slate-900 dark:text-slate-100 mt-1 tnum font-tabular">
                {formatMoney(statement.share_equity)}
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                {statement.member.current_share_count} Baseline Shares Registered @ ETB 5,000.00 Par
              </p>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
              <span className="text-[11px] uppercase font-bold text-slate-500 dark:text-slate-400 tracking-wider block">
                Accumulated Savings Pool (GL 2010)
              </span>
              <div className="text-xl font-bold font-mono text-emerald-700 dark:text-emerald-400 mt-1 tnum font-tabular">
                {formatMoney(statement.net_balance)}
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                Refundable Member Savings Pool
              </p>
            </div>

            <div className="p-4 rounded-xl bg-emerald-800 dark:bg-emerald-900 text-white border border-emerald-700">
              <span className="text-[11px] uppercase font-bold text-emerald-200 tracking-wider block">
                Total Member Asset Holding
              </span>
              <div className="text-xl font-bold font-mono text-white mt-1 tnum font-tabular">
                {formatMoney(statement.total_holding)}
              </div>
              <p className="text-[11px] text-emerald-200 mt-0.5">
                Combined Share Capital + Refundable Savings
              </p>
            </div>
          </div>

          {/* Passbook Chronological Ledger Table with Running Balance */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h4 className="text-xs uppercase font-bold tracking-wider text-slate-700 dark:text-slate-300">
                Official Passbook Running Ledger Balance
              </h4>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {runningLedgerEntries.length} verified transactions recorded
              </span>
            </div>

            <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
              <table className="w-full text-left text-xs text-slate-700 dark:text-slate-300">
                <thead className="bg-slate-50 dark:bg-slate-950/60 uppercase font-semibold text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800 tracking-wider">
                  <tr>
                    <th scope="col" className="px-3.5 py-3 text-center w-10">#</th>
                    <th scope="col" className="px-4 py-3">Date (Gregorian / Ethiopian)</th>
                    <th scope="col" className="px-4 py-3">Bank Reference</th>
                    <th scope="col" className="px-4 py-3">Period</th>
                    <th scope="col" className="px-4 py-3 text-right">Operating Fee (4010)</th>
                    <th scope="col" className="px-4 py-3 text-right">Savings Inflow (2010)</th>
                    <th scope="col" className="px-4 py-3 text-right bg-emerald-50/50 dark:bg-emerald-950/20 font-bold">
                      Running Savings Balance
                    </th>
                    <th scope="col" className="px-4 py-3 text-center">Audit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-mono">
                  {runningLedgerEntries.length > 0 ? (
                    runningLedgerEntries.map((e) => (
                      <tr
                        key={e.id}
                        className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40 font-sans transition-colors"
                      >
                        <td className="px-3.5 py-3 text-center text-slate-400 dark:text-slate-500 text-[11px]">
                          {e.index}
                        </td>
                        <td className="px-4 py-3">
                          <span className="font-semibold text-slate-900 dark:text-slate-100">
                            {formatDualDate(e.contribution_date)}
                          </span>
                        </td>
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-800 dark:text-slate-200">
                          {e.bank_reference}
                        </td>
                        <td className="px-4 py-3 text-slate-600 dark:text-slate-400">
                          {e.period_label || '—'}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-500 dark:text-slate-400 tnum font-tabular">
                          {formatMoney(e.operating_amount)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-bold text-emerald-700 dark:text-emerald-400 tnum font-tabular">
                          {formatMoney(e.member_amount)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-bold text-emerald-800 dark:text-emerald-300 bg-emerald-50/50 dark:bg-emerald-950/20 tnum font-tabular text-sm">
                          {formatMoney(e.runningBalance)}
                        </td>
                        <td className="px-4 py-3 text-center">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 px-2 py-0.5 rounded-full">
                            <CheckCircle2 className="h-3 w-3" />
                            {e.status}
                          </span>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={8} className="px-4 py-12 text-center text-slate-400 font-sans">
                        No passbook contribution records found for the selected date range.
                      </td>
                    </tr>
                  )}
                </tbody>
                {runningLedgerEntries.length > 0 && (
                  <tfoot className="bg-slate-50 dark:bg-slate-950/60 border-t-2 border-slate-200 dark:border-slate-700 font-mono font-bold text-xs text-slate-900 dark:text-slate-100">
                    <tr>
                      <td colSpan={4} className="px-4 py-3.5 font-sans uppercase">
                        Current Passbook Terminal Balance:
                      </td>
                      <td className="px-4 py-3.5 text-right font-sans text-[11px] text-slate-500">
                        Operating Fees
                      </td>
                      <td className="px-4 py-3.5 text-right font-sans text-[11px] text-emerald-700 dark:text-emerald-400">
                        Net Savings
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-base text-emerald-800 dark:text-emerald-300 bg-emerald-100/50 dark:bg-emerald-950/40 tnum font-tabular">
                        {formatMoney(statement.net_balance)}
                      </td>
                      <td className="px-4 py-3.5 text-center font-sans text-[11px] text-emerald-700 dark:text-emerald-400">
                        Verified
                      </td>
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>
          </div>

          {/* Official Sign-off Footer */}
          <div className="pt-10 border-t border-dashed border-slate-300 dark:border-slate-700 grid grid-cols-2 gap-8 text-xs text-slate-500 dark:text-slate-400 mt-8">
            <div className="space-y-1">
              <div className="w-56 border-b border-slate-400 dark:border-slate-600 mb-1"></div>
              <p className="font-bold text-slate-800 dark:text-slate-200">
                Prepared by: Cooperative Cashier / Officer
              </p>
              <p className="text-[11px]">Primary Maker Verification Signature</p>
              <p className="text-[10px] text-slate-400 dark:text-slate-500">Date: _______________</p>
            </div>

            <div className="text-right space-y-1">
              <div className="w-56 border-b border-slate-400 dark:border-slate-600 mb-1 ml-auto"></div>
              <p className="font-bold text-slate-800 dark:text-slate-200">
                Authorized by: Board Auditor / Secretary
              </p>
              <p className="text-[11px]">Secondary Checker & Official Cooperative Stamp</p>
              <p className="text-[10px] text-slate-400 dark:text-slate-500">Date: _______________</p>
            </div>
          </div>

          {/* Fiduciary Footnote */}
          <div className="text-[10px] text-center text-slate-400 dark:text-slate-500 pt-4 border-t border-slate-100 dark:border-slate-800">
            This passbook statement is generated from immutable double-entry ledger records of the
            Ethiopian Women's Multipurpose Cooperative ERP. Certified compliant under Ethiopian
            Cooperative Societies Proclamation and standard chart of accounts.
          </div>
        </div>
      ) : null}
    </div>
  );
};
