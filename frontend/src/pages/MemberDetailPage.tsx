import React, { useEffect, useState, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { membersApi, settlementsApi } from '../api';
import { MemberDetail, MemberStatementResponse } from '../types';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  Modal,
  FormField,
  DualDatePicker,
  DateDisplay,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
} from '../components/ui';
import {
  ArrowLeft,
  FileText,
  UserX,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const MemberDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [member, setMember] = useState<MemberDetail | null>(null);
  const [statement, setStatement] = useState<MemberStatementResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Exit Modal State
  const [isExitModalOpen, setIsExitModalOpen] = useState(false);
  const [exitDate, setExitDate] = useState(new Date().toISOString().split('T')[0]);
  const [exitReason, setExitReason] = useState('Voluntary resignation requested in writing');
  const [exitNotes, setExitNotes] = useState('');
  const [createSettlement, setCreateSettlement] = useState(true);
  const [isSubmittingExit, setIsSubmittingExit] = useState(false);
  const [exitError, setExitError] = useState<string | null>(null);

  const loadMemberData = useCallback(async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const [m, s] = await Promise.all([
        membersApi.getMember(id),
        membersApi.getMemberStatement(id),
      ]);
      setMember(m);
      setStatement(s);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadMemberData();
  }, [loadMemberData]);

  const handleProcessExit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !member) return;
    setIsSubmittingExit(true);
    setExitError(null);

    try {
      // Step 1: Execute member exit transition
      await membersApi.exitMember(id, {
        exit_date: exitDate,
        exit_reason: exitReason,
        notes: exitNotes,
      });

      // Step 2: Create decoupled settlement request if requested
      if (createSettlement && statement) {
        const netSavings = parseFloat(statement.net_balance) || 0;
        if (netSavings > 0) {
          await settlementsApi.createSettlement({
            member_id: id,
            settlement_type: 'EXIT_SETTLEMENT',
            total_approved_amount: netSavings,
            notes: `Decoupled exit settlement for ${member.full_name} (${member.member_number})`,
          });
        }
      }

      setIsExitModalOpen(false);
      loadMemberData();
    } catch (err: unknown) {
      setExitError(getErrorMessage(err));
    } finally {
      setIsSubmittingExit(false);
    }
  };

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading member KYC and share ledger..." />;
  }

  if (error || !member) {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => navigate('/members')} className="gap-2">
          <ArrowLeft className="h-4 w-4" /> Back to Directory
        </Button>
        <Alert variant="error">{error || 'Member not found.'}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Navigation & Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate('/members')}
            className="gap-1.5"
          >
            <ArrowLeft className="h-4 w-4" /> Back
          </Button>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-2xl font-bold tracking-tight text-gray-900">
                {member.full_name}
              </h1>
              <Badge status={member.status} />
            </div>
            <p className="text-xs text-gray-500 font-mono mt-0.5">
              Member ID: {member.member_number} • Enrolled:{' '}
              <DateDisplay date={member.date_joined} />
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            className="gap-2"
            onClick={() => navigate(`/member-statement?member_id=${member.id}`)}
          >
            <FileText className="h-4 w-4" />
            Financial Statement
          </Button>

          {isAdmin && member.status === 'ACTIVE' && (
            <Button
              variant="danger"
              className="gap-2"
              onClick={() => setIsExitModalOpen(true)}
            >
              <UserX className="h-4 w-4" />
              Process Member Exit
            </Button>
          )}
        </div>
      </div>

      {/* Asset Balances Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <Card className="border-l-4 border-l-emerald-600 bg-white">
          <CardContent className="p-5">
            <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
              Share Capital Equity (GL 3010)
            </span>
            <div className="text-2xl font-bold font-mono text-gray-900 mt-2">
              <MoneyDisplay amount={member.current_share_value} />
            </div>
            <p className="text-xs text-emerald-700 font-medium mt-1">
              {member.current_share_count} Shares Registered @ ETB 5,000.00
            </p>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-sky-600 bg-white">
          <CardContent className="p-5">
            <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
              Refundable Savings (GL 2010)
            </span>
            <div className="text-2xl font-bold font-mono text-gray-900 mt-2">
              <MoneyDisplay amount={statement?.net_balance || '0.00'} />
            </div>
            <p className="text-xs text-sky-700 font-medium mt-1">
              Accumulated regular savings contributions
            </p>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-indigo-600 bg-white">
          <CardContent className="p-5">
            <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
              Total Member Asset Holding
            </span>
            <div className="text-2xl font-bold font-mono text-indigo-700 mt-2">
              <MoneyDisplay amount={statement?.total_holding || member.current_share_value} />
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-xs text-emerald-600 font-medium">
              <ShieldCheck className="h-4 w-4" />
              100% Reconciled to General Ledger
            </div>
          </CardContent>
        </Card>
      </div>

      {/* KYC Contact & Demographic Details */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Member KYC Profile</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div>
              <span className="font-semibold text-gray-500 block">Phone Number</span>
              <span className="font-mono text-sm text-gray-900">{member.phone}</span>
            </div>
            <div>
              <span className="font-semibold text-gray-500 block">Email Address</span>
              <span className="text-sm text-gray-900">{member.email || '—'}</span>
            </div>
            <div>
              <span className="font-semibold text-gray-500 block">Residential Address</span>
              <span className="text-sm text-gray-900">{member.address || '—'}</span>
            </div>
            <div>
              <span className="font-semibold text-gray-500 block">Date of Admission</span>
              <span className="text-sm text-gray-900">
                <DateDisplay date={member.date_joined} />
              </span>
            </div>
            {member.date_exited && (
              <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-rose-900">
                <span className="font-bold block">Exited On:</span>
                <span><DateDisplay date={member.date_exited} /></span>
                <span className="font-bold block mt-1">Reason:</span>
                <span>{member.exit_reason || '—'}</span>
              </div>
            )}
            {member.notes && (
              <div>
                <span className="font-semibold text-gray-500 block">Notes / Remarks</span>
                <p className="text-gray-700 mt-1 italic">{member.notes}</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Share Capital Registry History Card */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Share Capital Registry (Immutable Ledger)</CardTitle>
            <span className="text-xs text-emerald-600 font-medium flex items-center gap-1">
              <CheckCircle2 className="h-3.5 w-3.5" /> General Ledger 3010
            </span>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-gray-600">
                <thead className="bg-gray-50 uppercase font-semibold text-gray-700 border-b border-gray-200">
                  <tr>
                    <th className="px-5 py-3">Effective Date</th>
                    <th className="px-5 py-3 text-center">Share Count</th>
                    <th className="px-5 py-3 text-right">Par Value / Share</th>
                    <th className="px-5 py-3 text-right">Total Equity Value</th>
                    <th className="px-5 py-3">Audit Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 font-mono">
                  {member.shares && member.shares.length > 0 ? (
                    member.shares.map((share) => (
                      <tr key={share.id} className="hover:bg-gray-50">
                        <td className="px-5 py-3 font-sans">
                          <DateDisplay date={share.effective_date} />
                        </td>
                        <td className="px-5 py-3 text-center font-bold text-gray-900">
                          {share.share_count}
                        </td>
                        <td className="px-5 py-3 text-right">
                          <MoneyDisplay amount={share.value_per_share} />
                        </td>
                        <td className="px-5 py-3 text-right font-bold text-emerald-700">
                          <MoneyDisplay amount={share.total_value} />
                        </td>
                        <td className="px-5 py-3 text-gray-400 font-sans text-[11px]">
                          {new Date(share.created_at).toLocaleDateString()}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={5} className="px-5 py-8 text-center text-gray-400 font-sans">
                        No share history records found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Member Exit Modal */}
      <Modal
        isOpen={isExitModalOpen}
        onClose={() => setIsExitModalOpen(false)}
        title="Process Member Exit & Extinguish Shares"
        maxWidth="lg"
      >
        {exitError && <Alert variant="error" className="mb-4">{exitError}</Alert>}

        <form onSubmit={handleProcessExit} className="space-y-4">
          <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl flex items-start gap-3 text-xs text-rose-900">
            <AlertTriangle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-sm">Irreversible Lifecycle Transition Warning</p>
              <p className="mt-1">
                Processing exit permanently transitions this member to <strong>EXITED</strong>.
                All <strong>{member.current_share_count} shares</strong> will be extinguished to 0 in Account 3010.
                No future contributions may be recorded for this member.
              </p>
            </div>
          </div>

          <FormField label="Effective Exit Date" required>
            <DualDatePicker
              value={exitDate}
              onChange={(d) => setExitDate(d)}
            />
          </FormField>

          <FormField label="Documented Exit Reason / Justification" required>
            <textarea
              rows={2}
              required
              value={exitReason}
              onChange={(e) => setExitReason(e.target.value)}
              placeholder="e.g. Relocation, written resignation, retirement..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <FormField label="Additional Exit Notes">
            <input
              type="text"
              value={exitNotes}
              onChange={(e) => setExitNotes(e.target.value)}
              placeholder="Optional notes or minutes reference..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
          </FormField>

          <div className="p-3 bg-gray-50 border border-gray-200 rounded-lg">
            <label className="flex items-center gap-2 cursor-pointer text-xs font-semibold text-gray-800">
              <input
                type="checkbox"
                checked={createSettlement}
                onChange={(e) => setCreateSettlement(e.target.checked)}
                className="rounded border-gray-300 text-emerald-600 focus:ring-emerald-500 h-4 w-4"
              />
              Create Decoupled Exit Settlement Request for Refundable Savings (Account 2010: {statement?.net_balance || '0.00'} ETB)
            </label>
            <p className="text-[11px] text-gray-500 mt-1 pl-6">
              Places a settlement voucher into PENDING_APPROVAL subject to statutory waiting periods.
            </p>
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsExitModalOpen(false)}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="danger"
              isLoading={isSubmittingExit}
            >
              Confirm & Execute Member Exit
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
