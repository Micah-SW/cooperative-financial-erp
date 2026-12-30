import React, { useEffect, useState, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Trend } from '../components/FinancialCharts';
import { useLanguage } from '../context/LanguageContext';
import { reportsApi, membersApi } from '../api';
import {
  IncomeStatementReport,
  MemberComplianceReport,
  MemberStatementResponse,
  MemberSummary,
  TrialBalanceResponse,
} from '../types';
import {
  Button,
  Card,
  CardContent,
  Badge,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
  DualDatePicker,
  DateDisplay,
} from '../components/ui';
import {
  FileBarChart2,
  Scale,
  TrendingUp,
  Users,
  Printer,
  ShieldCheck,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';

import { formatDualDate } from '../utils/ethiopianDate';

export const ReportsPage: React.FC = () => {
  const [params] = useSearchParams();
  const { language } = useLanguage();
  const fromDashboard = params.get('view') === 'income';
  const dateParam = (key: string) => {
    const value = params.get(key) ?? '';
    return fromDashboard && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value))
      ? value
      : '';
  };
  const [activeTab, setActiveTab] = useState<'tb' | 'income' | 'compliance' | 'statement'>(
    fromDashboard ? 'income' : 'tb',
  );

  // Trial Balance State
  const [tbDate, setTbDate] = useState<string>('');
  const [trialBalance, setTrialBalance] = useState<TrialBalanceResponse | null>(null);
  const [tbLoading, setTbLoading] = useState(false);
  const [tbError, setTbError] = useState<string | null>(null);

  // Income Statement State
  const [startDate, setStartDate] = useState<string>(() => dateParam('from'));
  const [endDate, setEndDate] = useState<string>(() => dateParam('to'));
  const [incomeStatement, setIncomeStatement] = useState<IncomeStatementReport | null>(null);
  const [incomeLoading, setIncomeLoading] = useState(false);
  const [incomeError, setIncomeError] = useState<string | null>(null);

  // Compliance State
  const [compliance, setCompliance] = useState<MemberComplianceReport | null>(null);
  const [compLoading, setCompLoading] = useState(false);
  const [compError, setCompError] = useState<string | null>(null);

  // Statement Tab State
  const [members, setMembers] = useState<MemberSummary[]>([]);
  const [selectedMemberId, setSelectedMemberId] = useState<string>('');
  const [statement, setStatement] = useState<MemberStatementResponse | null>(null);
  const [stmtLoading, setStmtLoading] = useState(false);
  const [stmtError, setStmtError] = useState<string | null>(null);

  // Load Trial Balance
  const loadTrialBalance = useCallback(async () => {
    setTbLoading(true);
    setTbError(null);
    try {
      const res = await reportsApi.getTrialBalanceReport(tbDate || undefined);
      setTrialBalance(res);
    } catch (err: unknown) {
      setTbError(getErrorMessage(err));
    } finally {
      setTbLoading(false);
    }
  }, [tbDate]);

  // Load Income Statement
  const loadIncomeStatement = useCallback(async () => {
    setIncomeLoading(true);
    setIncomeError(null);
    try {
      const res = await reportsApi.getIncomeStatementReport({
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      });
      setIncomeStatement(res);
    } catch (err: unknown) {
      setIncomeError(getErrorMessage(err));
    } finally {
      setIncomeLoading(false);
    }
  }, [startDate, endDate]);

  // Load Compliance
  const loadCompliance = useCallback(async () => {
    setCompLoading(true);
    setCompError(null);
    try {
      const res = await reportsApi.getMemberComplianceReport();
      setCompliance(res);
    } catch (err: unknown) {
      setCompError(getErrorMessage(err));
    } finally {
      setCompLoading(false);
    }
  }, []);

  // Load Members Directory for Statement tab
  useEffect(() => {
    async function fetchMembers() {
      try {
        const res = await membersApi.directory();
        setMembers(res.items);
        if (res.items.length > 0) {
          setSelectedMemberId((id) => id || res.items[0].id);
        }
      } catch {
        setStmtError('Member directory unavailable.');
      }
    }
    if (activeTab === 'statement') fetchMembers();
  }, [activeTab]);

  // Load Member Statement
  const loadStatement = useCallback(async () => {
    if (!selectedMemberId) return;
    setStmtLoading(true);
    setStmtError(null);
    try {
      const res = await reportsApi.getMemberStatementReport(selectedMemberId);
      setStatement(res);
    } catch (err: unknown) {
      setStmtError(getErrorMessage(err));
    } finally {
      setStmtLoading(false);
    }
  }, [selectedMemberId]);

  useEffect(() => {
    if (activeTab === 'tb') loadTrialBalance();
    else if (activeTab === 'income') loadIncomeStatement();
    else if (activeTab === 'compliance') loadCompliance();
    else if (activeTab === 'statement') loadStatement();
  }, [activeTab, loadTrialBalance, loadIncomeStatement, loadCompliance, loadStatement]);

  const handlePrint = () => {
    window.print();
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 print:hidden">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <FileBarChart2 className="h-6 w-6 text-emerald-600" />
            Financial reports
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Review ledger balances, income and member activity.
          </p>
        </div>

        <Button variant="outline" onClick={handlePrint} className="gap-2">
          <Printer className="h-4 w-4" /> Print Report
        </Button>
      </div>

      {/* Tabs Navigation (Hidden on print) */}
      <div className="border-b border-gray-200 print:hidden">
        <nav className="flex space-x-6 overflow-x-auto">
          <button
            onClick={() => setActiveTab('tb')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'tb'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <Scale className="h-4 w-4" />
            Trial Balance (Equilibrium)
          </button>

          <button
            onClick={() => setActiveTab('income')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'income'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <TrendingUp className="h-4 w-4" />
            Income & Expense Statement
          </button>

          <button
            onClick={() => setActiveTab('compliance')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'compliance'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <Users className="h-4 w-4" />
            Scheduled dues
          </button>

          <button
            onClick={() => setActiveTab('statement')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'statement'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <ShieldCheck className="h-4 w-4" />
            Member statement
          </button>
        </nav>
      </div>

      {/* =================================================================== */}
      {/* TAB 1: TRIAL BALANCE                                                */}
      {/* =================================================================== */}
      {activeTab === 'tb' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-4 print:hidden">
            <div className="w-64">
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                As Of Date
              </label>
              <DualDatePicker value={tbDate} onChange={(d) => setTbDate(d)} />
            </div>
            <Button size="sm" variant="outline" onClick={loadTrialBalance}>
              Refresh Trial Balance
            </Button>
          </div>

          {tbError && <Alert variant="error">{tbError}</Alert>}

          {tbLoading ? (
            <LoadingSpinner size="lg" text="Verifying General Ledger Trial Balance equilibrium..." />
          ) : trialBalance ? (
            <div className="space-y-4">
              {/* Equilibrium Alert Banner */}
              {trialBalance.is_balanced ? (
                <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center gap-3 text-xs text-emerald-900">
                  <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
                  <div>
                    <span className="font-bold text-sm">Trial Balance Equilibrium Verified:</span> Debits
                    equal credits symmetrically across all 8 chart-of-accounts lines. Total Debits:{' '}
                    <strong>{trialBalance.total_debits} ETB</strong> == Total Credits:{' '}
                    <strong>{trialBalance.total_credits} ETB</strong>.
                  </div>
                </div>
              ) : (
                <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl flex items-center gap-3 text-xs text-rose-900">
                  <AlertCircle className="h-5 w-5 text-rose-600 shrink-0" />
                  <div>
                    <span className="font-bold text-sm">Equilibrium Violation Detected:</span> Total
                    Debits ({trialBalance.total_debits} ETB) do not equal Total Credits (
                    {trialBalance.total_credits} ETB).
                  </div>
                </div>
              )}

              {/* Trial Balance Table */}
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-x-auto">
                <table className="w-full text-left text-xs text-gray-700">
                  <thead className="bg-gray-50 border-b border-gray-200 font-semibold uppercase text-gray-600">
                    <tr>
                      <th className="px-5 py-3">Account Code</th>
                      <th className="px-5 py-3">Account Name</th>
                      <th className="px-5 py-3">Type</th>
                      <th className="px-5 py-3 text-center">Normal Bal</th>
                      <th className="px-5 py-3 text-right">Debit (ETB)</th>
                      <th className="px-5 py-3 text-right">Credit (ETB)</th>
                      <th className="px-5 py-3 text-right">Net Balance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 font-mono">
                    {trialBalance.accounts.map((acc) => (
                      <tr key={acc.account_id} className="hover:bg-gray-50 font-sans">
                        <td className="px-5 py-3 font-mono font-bold text-emerald-900">
                          {acc.account_code}
                        </td>
                        <td className="px-5 py-3 font-semibold text-gray-900">{acc.account_name}</td>
                        <td className="px-5 py-3">
                          <Badge variant="neutral" className="text-[10px]">
                            {acc.account_type}
                          </Badge>
                        </td>
                        <td className="px-5 py-3 text-center text-gray-500 font-mono">
                          {acc.normal_balance}
                        </td>
                        <td className="px-5 py-3 text-right font-mono font-semibold text-gray-900">
                          <MoneyDisplay amount={acc.total_debit} />
                        </td>
                        <td className="px-5 py-3 text-right font-mono font-semibold text-gray-900">
                          <MoneyDisplay amount={acc.total_credit} />
                        </td>
                        <td className="px-5 py-3 text-right font-mono font-bold text-emerald-800">
                          <MoneyDisplay amount={acc.net_balance} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot className="bg-gray-50 border-t-2 border-gray-300 font-mono font-bold text-gray-900">
                    <tr>
                      <td
                        colSpan={4}
                        className="px-5 py-3 uppercase tracking-wider text-right font-sans"
                      >
                        Authoritative General Ledger Totals:
                      </td>
                      <td className="px-5 py-3 text-right text-emerald-800 text-sm">
                        <MoneyDisplay amount={trialBalance.total_debits} />
                      </td>
                      <td className="px-5 py-3 text-right text-emerald-800 text-sm">
                        <MoneyDisplay amount={trialBalance.total_credits} />
                      </td>
                      <td className="px-5 py-3 text-right text-xs">
                        {trialBalance.is_balanced ? 'BALANCED' : 'UNBALANCED'}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: INCOME STATEMENT                                             */}
      {/* =================================================================== */}
      {activeTab === 'income' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 print:hidden">
            <div>
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                Start Date
              </label>
              <DualDatePicker value={startDate} onChange={(d) => setStartDate(d)} />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                End Date
              </label>
              <DualDatePicker value={endDate} onChange={(d) => setEndDate(d)} />
            </div>
            <div className="flex items-end">
              <Button size="sm" variant="primary" onClick={loadIncomeStatement} className="w-full">
                Generate Statement
              </Button>
            </div>
          </div>

          {incomeError && <Alert variant="error">{incomeError}</Alert>}

          {incomeLoading ? (
            <LoadingSpinner size="lg" text="Calculating revenue and expenditure surplus..." />
          ) : incomeStatement ? (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 space-y-6">
              <div className="overview print:hidden">
                <Trend income={incomeStatement} am={language === 'am'} detail />
              </div>
              <div className="text-center pb-4 border-b border-gray-200">
                <h3 className="font-bold text-lg text-gray-900">
                  Statement of Financial Operations (Income & Expenditure)
                </h3>
                <p className="text-xs text-gray-500 mt-1">
                  Revenues Segregated: Member Operating Dues (Account 4010) vs Commercial Rental (Account
                  4020)
                  {incomeStatement.start_date && incomeStatement.end_date && (
                    <span className="block mt-1 font-mono text-[11px] text-slate-600">
                      Period: {formatDualDate(incomeStatement.start_date)} to{' '}
                      {formatDualDate(incomeStatement.end_date)}
                    </span>
                  )}
                </p>
              </div>

              {/* Revenues Section */}
              <div>
                <h4 className="text-xs uppercase font-bold text-emerald-800 tracking-wider mb-2">
                  Operating & Commercial Revenues (Revenues)
                </h4>
                <div className="border border-gray-200 rounded-lg overflow-hidden">
                  <table className="w-full text-xs text-left">
                    <tbody className="divide-y divide-gray-100 font-mono">
                      {incomeStatement.revenues && incomeStatement.revenues.length > 0 ? (
                        incomeStatement.revenues.map((r, idx) => (
                          <tr key={idx} className="font-sans">
                            <td className="px-4 py-2.5 font-mono text-gray-500 w-24">
                              {r.account_code}
                            </td>
                            <td className="px-4 py-2.5 font-medium text-gray-900">{r.account_name}</td>
                            <td className="px-4 py-2.5 text-right font-mono font-semibold text-emerald-700">
                              <MoneyDisplay amount={r.amount} />
                            </td>
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td colSpan={3} className="px-4 py-4 text-center text-gray-400 font-sans">
                            No revenue records found for this period.
                          </td>
                        </tr>
                      )}
                    </tbody>
                    <tfoot className="bg-emerald-50/50 border-t border-gray-200 font-bold font-mono">
                      <tr>
                        <td
                          colSpan={2}
                          className="px-4 py-2.5 text-right font-sans text-gray-800 uppercase"
                        >
                          Total Revenue:
                        </td>
                        <td className="px-4 py-2.5 text-right text-emerald-800 text-sm">
                          <MoneyDisplay amount={incomeStatement.total_revenue} />
                        </td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>

              {/* Expenses Section */}
              <div>
                <h4 className="text-xs uppercase font-bold text-rose-800 tracking-wider mb-2">
                  Operating Expenditures (Expenses)
                </h4>
                <div className="border border-gray-200 rounded-lg overflow-hidden">
                  <table className="w-full text-xs text-left">
                    <tbody className="divide-y divide-gray-100 font-mono">
                      {incomeStatement.expenses && incomeStatement.expenses.length > 0 ? (
                        incomeStatement.expenses.map((e, idx) => (
                          <tr key={idx} className="font-sans">
                            <td className="px-4 py-2.5 font-mono text-gray-500 w-24">
                              {e.account_code}
                            </td>
                            <td className="px-4 py-2.5 font-medium text-gray-900">{e.account_name}</td>
                            <td className="px-4 py-2.5 text-right font-mono font-semibold text-rose-700">
                              <MoneyDisplay amount={e.amount} />
                            </td>
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td colSpan={3} className="px-4 py-4 text-center text-gray-400 font-sans">
                            No operating expense records found for this period.
                          </td>
                        </tr>
                      )}
                    </tbody>
                    <tfoot className="bg-rose-50/50 border-t border-gray-200 font-bold font-mono">
                      <tr>
                        <td
                          colSpan={2}
                          className="px-4 py-2.5 text-right font-sans text-gray-800 uppercase"
                        >
                          Total Operating Expenses:
                        </td>
                        <td className="px-4 py-2.5 text-right text-rose-800 text-sm">
                          <MoneyDisplay
                            amount={
                              incomeStatement.total_expenses || incomeStatement.total_expense || '0.00'
                            }
                          />
                        </td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>

              {/* Net Surplus Card */}
              <div className="p-4 bg-emerald-900 text-white rounded-xl flex items-center justify-between">
                <div>
                  <span className="text-xs uppercase font-semibold text-emerald-200 tracking-wider block">
                    Net Operating Surplus (Deficit)
                  </span>
                  <p className="text-xs text-emerald-300 mt-0.5">
                    Total Operating Revenues minus Total Expenditures
                  </p>
                </div>
                <div className="text-2xl font-bold font-mono text-white">
                  <MoneyDisplay
                    amount={incomeStatement.net_surplus || incomeStatement.net_surplus_deficit}
                    className="text-white"
                  />
                </div>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: MEMBER COMPLIANCE & ARREARS                                  */}
      {/* =================================================================== */}
      {activeTab === 'compliance' && (
        <div className="space-y-4">
          {compError && <Alert variant="error">{compError}</Alert>}

          {compLoading ? (
            <LoadingSpinner size="lg" text="Loading dues…" />
          ) : compliance ? (
            <div className="space-y-5">
              {/* Compliance Stat Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">
                <Card className="border-l-4 border-l-gray-600">
                  <CardContent className="p-5">
                    <span className="text-xs uppercase font-bold text-gray-500">
                      Total Enrolled Members
                    </span>
                    <div className="text-2xl font-bold text-gray-900 mt-1 font-mono">
                      {compliance.total_members} Members
                    </div>
                  </CardContent>
                </Card>

                <Card className="border-l-4 border-l-emerald-600">
                  <CardContent className="p-5">
                    <span className="text-xs uppercase font-bold text-emerald-700">Dues covered</span>
                    <div className="text-2xl font-bold text-emerald-800 mt-1 font-mono">
                      {compliance.compliant_count} Members
                    </div>
                    <p className="text-xs text-emerald-600 mt-1">
                      Verified payments cover all due cycles
                    </p>
                  </CardContent>
                </Card>

                <Card className="border-l-4 border-l-rose-600">
                  <CardContent className="p-5">
                    <span className="text-xs uppercase font-bold text-rose-700">Outstanding dues</span>
                    <div className="text-2xl font-bold text-rose-800 mt-1 font-mono">
                      {compliance.arrears_count} Members
                    </div>
                    <p className="text-xs text-rose-600 mt-1">At least one unpaid cycle</p>
                  </CardContent>
                </Card>
              </div>

              <p className="text-sm">
                Verified payments cover the oldest scheduled dues first, starting at enrollment. This
                view excludes future cycles and applies no penalties.
              </p>
              {/* Compliance Table */}
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-x-auto">
                <table className="w-full text-left text-xs text-gray-700">
                  <thead className="bg-gray-50 border-b border-gray-200 uppercase font-semibold text-gray-600">
                    <tr>
                      <th className="px-5 py-3">Member #</th>
                      <th className="px-5 py-3">Full Legal Name</th>
                      <th className="px-5 py-3 text-center">Coverage</th>
                      <th className="px-5 py-3 text-center">Cycles Paid</th>
                      <th className="px-5 py-3 text-center">Unpaid cycles</th>
                      <th className="px-5 py-3 text-right">Verified payments</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 font-mono">
                    {compliance.items.map((m) => (
                      <tr key={m.member_id} className="hover:bg-gray-50 font-sans">
                        <td className="px-5 py-3 font-mono font-semibold text-emerald-800">
                          {m.member_number}
                        </td>
                        <td className="px-5 py-3 font-medium text-gray-900">{m.full_name}</td>
                        <td className="px-5 py-3 text-center font-sans">
                          {!m.cycles_due ? (
                            <span>No cycles due</span>
                          ) : m.prompt_payer ? (
                            <Badge variant="success" className="text-[10px]">
                              COVERED
                            </Badge>
                          ) : (
                            <Badge variant="danger" className="text-[10px]">
                              OUTSTANDING
                            </Badge>
                          )}
                        </td>
                        <td className="px-5 py-3 text-center font-mono">{m.cycles_paid}</td>
                        <td className="px-5 py-3 text-center font-mono font-bold text-rose-700">
                          {m.arrears_count}
                        </td>
                        <td className="px-5 py-3 text-right font-mono font-semibold text-gray-900">
                          <MoneyDisplay amount={m.total_paid} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 4: MEMBER FINANCIAL STATEMENTS                                  */}
      {/* =================================================================== */}
      {activeTab === 'statement' && (
        <div className="space-y-4">
          <div className="flex items-center gap-4 print:hidden">
            <div className="w-80">
              <label className="block text-xs font-semibold text-gray-500 uppercase mb-1">
                Select Member to Review
              </label>
              <select
                value={selectedMemberId}
                onChange={(e) => setSelectedMemberId(e.target.value)}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              >
                {members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.member_number} - {m.full_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <Button size="sm" variant="outline" onClick={loadStatement} className="mt-5">
                Load Statement
              </Button>
            </div>
          </div>

          {stmtError && <Alert variant="error">{stmtError}</Alert>}

          {stmtLoading ? (
            <LoadingSpinner size="lg" text="Loading member General Ledger statement..." />
          ) : statement ? (
            <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-6">
              <div className="flex items-center justify-between border-b pb-4">
                <div>
                  <h3 className="text-lg font-bold text-gray-900">{statement.member.full_name}</h3>
                  <p className="text-xs text-gray-500 font-mono">
                    Member #{statement.member.member_number} • Enrolled:{' '}
                    <DateDisplay date={statement.member.date_joined} />
                  </p>
                </div>
                <div className="flex items-center gap-1.5 text-xs text-emerald-700 font-semibold bg-emerald-50 px-3 py-1.5 rounded-lg border border-emerald-200">
                  <ShieldCheck className="h-4 w-4" /> Current holdings
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="p-4 bg-gray-50 rounded-xl border">
                  <span className="text-xs text-gray-500 uppercase font-bold block">
                    Share Capital (3010)
                  </span>
                  <div className="text-xl font-bold font-mono text-gray-900 mt-1">
                    <MoneyDisplay amount={statement.share_equity} />
                  </div>
                  <span className="text-[11px] text-gray-500">
                    {statement.member.current_share_count} Shares
                  </span>
                </div>

                <div className="p-4 bg-gray-50 rounded-xl border">
                  <span className="text-xs text-gray-500 uppercase font-bold block">
                    Refundable Savings (2010)
                  </span>
                  <div className="text-xl font-bold font-mono text-emerald-700 mt-1">
                    <MoneyDisplay amount={statement.net_balance} />
                  </div>
                  <span className="text-[11px] text-gray-500">Refundable Pool</span>
                </div>

                <div className="p-4 bg-emerald-900 text-white rounded-xl">
                  <span className="text-xs text-emerald-200 uppercase font-bold block">
                    Total Asset Holding
                  </span>
                  <div className="text-xl font-bold font-mono text-white mt-1">
                    <MoneyDisplay amount={statement.total_holding} className="text-white" />
                  </div>
                  <span className="text-[11px] text-emerald-300">Equity + Savings</span>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
};
