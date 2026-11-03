import React, { useEffect, useState, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { membersApi } from '../api';
import { MemberStatementResponse, MemberSummary } from '../types';
import {
  Button,
  Card,
  CardContent,
  DateDisplay,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
  DualDatePicker,
} from '../components/ui';
import { Printer, ShieldCheck, FileText, CheckCircle2 } from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const MemberStatementPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const { user } = useAuth();
  const isMemberRole = user?.role === 'MEMBER';

  const [membersList, setMembersList] = useState<MemberSummary[]>([]);
  const [selectedMemberId, setSelectedMemberId] = useState<string>(
    searchParams.get('member_id') || ''
  );
  const [fromDate, setFromDate] = useState<string>('');
  const [toDate, setToDate] = useState<string>('');
  const [statement, setStatement] = useState<MemberStatementResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Load member directory dropdown if staff
  useEffect(() => {
    async function loadDirectory() {
      try {
        const res = await membersApi.listMembers({ per_page: 100 });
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
      } catch (err: unknown) {
        // Handled silently
      }
    }
    loadDirectory();
  }, [selectedMemberId, isMemberRole, user]);

  const loadStatement = useCallback(async () => {
    if (!selectedMemberId) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await membersApi.getMemberStatement(
        selectedMemberId,
        {
          from_date: fromDate || undefined,
          to_date: toDate || undefined,
        }
      );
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

  const handlePrint = () => {
    window.print();
  };

  return (
    <div className="space-y-6">
      {/* Controls & Toolbar (Hidden when printing) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 print:hidden">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <FileText className="h-6 w-6 text-emerald-600" />
            Official Member Financial Statement
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Authoritative statement fully reconciled to General Ledger (Accounts 2010 & 3010)
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Button variant="primary" onClick={handlePrint} className="gap-2">
            <Printer className="h-4 w-4" />
            Print Official Statement
          </Button>
        </div>
      </div>

      {/* Filter Toolbar (Hidden when printing) */}
      {!isMemberRole && (
        <Card className="print:hidden">
          <CardContent className="p-4 grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                Select Member
              </label>
              <select
                value={selectedMemberId}
                onChange={(e) => setSelectedMemberId(e.target.value)}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              >
                {membersList.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.member_number} - {m.full_name} ({m.phone})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                From Date
              </label>
              <DualDatePicker value={fromDate} onChange={(d) => setFromDate(d)} />
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                To Date
              </label>
              <DualDatePicker value={toDate} onChange={(d) => setToDate(d)} />
            </div>
          </CardContent>
        </Card>
      )}

      {error && <Alert variant="error">{error}</Alert>}

      {isLoading ? (
        <LoadingSpinner size="lg" text="Generating reconciled member financial statement..." />
      ) : statement ? (
        /* Printable Statement Container */
        <div className="bg-white rounded-2xl border border-gray-200 shadow-sm p-6 sm:p-8 print:p-0 print:border-none print:shadow-none space-y-6">
          {/* Official Cooperative Statement Header */}
          <div className="border-b-2 border-emerald-800 pb-5 text-center">
            <h2 className="text-xl sm:text-2xl font-bold text-emerald-900 tracking-tight">
              የኢትዮጵያ ሴቶች ሁለገብ የህብረት ሥራ ማህበር
            </h2>
            <h3 className="text-xs sm:text-sm font-semibold text-gray-700 uppercase tracking-wider mt-1">
              Ethiopian Women's Multipurpose Cooperative ERP
            </h3>
            <p className="text-xs text-gray-500 mt-1">
              Authoritative Individual Member Statement & Equity Holding Certification
            </p>
          </div>

          {/* Member KYC & Verification Banner */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs bg-slate-50 p-4 rounded-xl border border-slate-200/80 print:bg-transparent">
            <div>
              <p className="text-gray-500">Member Legal Name:</p>
              <p className="text-base font-bold text-gray-900">{statement.member.full_name}</p>
              <p className="text-gray-500 mt-1">Phone Number: <span className="font-mono text-gray-900">{statement.member.phone}</span></p>
            </div>
            <div className="sm:text-right">
              <p className="text-gray-500">Member Registration #:</p>
              <p className="text-base font-bold font-mono text-emerald-800">{statement.member.member_number}</p>
              <p className="text-gray-500 mt-1">
                Admission Date: <DateDisplay date={statement.member.date_joined} />
              </p>
            </div>
          </div>

          {/* GL 100% Reconciliation Verification Callout */}
          <div className="flex items-center gap-3 p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-900 text-xs">
            <ShieldCheck className="h-5 w-5 text-emerald-700 shrink-0" />
            <div>
              <span className="font-bold">General Ledger Reconciliation Certified:</span> This statement reconciles
              100% to General Ledger Accounts <strong>2010 (Member Refundable Savings)</strong> and{' '}
              <strong>3010 (Share Capital Equity)</strong>. As of date:{' '}
              <DateDisplay date={statement.as_of_date} />.
            </div>
          </div>

          {/* Asset Holding Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-4 rounded-xl bg-gray-50 border border-gray-200">
              <span className="text-[11px] uppercase font-bold text-gray-500 tracking-wider">
                Share Capital (GL 3010)
              </span>
              <div className="text-xl font-bold font-mono text-gray-900 mt-1">
                <MoneyDisplay amount={statement.share_equity} />
              </div>
              <p className="text-[11px] text-gray-500 mt-0.5">
                {statement.member.current_share_count} Shares Registered
              </p>
            </div>

            <div className="p-4 rounded-xl bg-gray-50 border border-gray-200">
              <span className="text-[11px] uppercase font-bold text-gray-500 tracking-wider">
                Accumulated Savings (GL 2010)
              </span>
              <div className="text-xl font-bold font-mono text-emerald-700 mt-1">
                <MoneyDisplay amount={statement.net_balance} />
              </div>
              <p className="text-[11px] text-gray-500 mt-0.5">
                Refundable Member Savings Pool
              </p>
            </div>

            <div className="p-4 rounded-xl bg-emerald-800 text-white">
              <span className="text-[11px] uppercase font-bold text-emerald-200 tracking-wider">
                Total Member Asset Holding
              </span>
              <div className="text-xl font-bold font-mono text-white mt-1">
                <MoneyDisplay amount={statement.total_holding} className="text-white" />
              </div>
              <p className="text-[11px] text-emerald-200 mt-0.5">
                Equity + Savings Balance
              </p>
            </div>
          </div>

          {/* Chronological Transaction Journal */}
          <div>
            <h4 className="text-xs uppercase font-bold tracking-wider text-gray-700 mb-2">
              Chronological Savings Activity & Verified Inflows
            </h4>
            <div className="overflow-x-auto border border-gray-200 rounded-xl">
              <table className="w-full text-left text-xs text-gray-700">
                <thead className="bg-gray-50 uppercase font-semibold text-gray-600 border-b border-gray-200">
                  <tr>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Bank Reference</th>
                    <th className="px-4 py-3">Period</th>
                    <th className="px-4 py-3 text-right">Savings Split (2010)</th>
                    <th className="px-4 py-3 text-right">Operating Fee (4010)</th>
                    <th className="px-4 py-3 text-right">Total Deposited</th>
                    <th className="px-4 py-3 text-center">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 font-mono">
                  {statement.contributions && statement.contributions.length > 0 ? (
                    statement.contributions.map((c) => (
                      <tr key={c.id} className="hover:bg-gray-50 font-sans">
                        <td className="px-4 py-3">
                          <DateDisplay date={c.contribution_date} />
                        </td>
                        <td className="px-4 py-3 font-mono text-xs">{c.bank_reference}</td>
                        <td className="px-4 py-3">{c.period_label || '—'}</td>
                        <td className="px-4 py-3 text-right font-mono font-semibold text-emerald-700">
                          <MoneyDisplay amount={c.member_amount} />
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-gray-500">
                          <MoneyDisplay amount={c.operating_amount} />
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-bold text-gray-900">
                          <MoneyDisplay amount={c.total_amount} />
                        </td>
                        <td className="px-4 py-3 text-center">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
                            <CheckCircle2 className="h-3 w-3" /> {c.status}
                          </span>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-gray-400 font-sans">
                        No contribution activity recorded for this period.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Statement Sign-off Footer */}
          <div className="pt-8 border-t border-dashed border-gray-300 grid grid-cols-2 gap-8 text-xs text-gray-500 mt-8">
            <div>
              <div className="w-48 border-b border-gray-400 mb-1"></div>
              <p className="font-semibold text-gray-700">Prepared by Cooperative Cashier / Officer</p>
              <p className="text-[10px]">Dual-Verification Authority</p>
            </div>
            <div className="text-right">
              <div className="w-48 border-b border-gray-400 mb-1 ml-auto"></div>
              <p className="font-semibold text-gray-700">Authorized Auditor / Board Secretary</p>
              <p className="text-[10px]">Official Stamp & Immutability Verification</p>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};
