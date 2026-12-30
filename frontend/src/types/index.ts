// Core TypeScript Domain Type Definitions for Ethiopian Women's Cooperative ERP
// Mirrors backend Pydantic schemas under app.schemas and app.models

// ==========================================
// 1. DOMAIN ENUMS
// ==========================================

export type UserRole =
  | 'ADMIN'
  | 'OFFICER'
  | 'CASHIER'
  | 'AUDITOR'
  | 'MEMBER'
  | 'TREASURER'
  | 'VIEWER';

export type MemberStatus = 'ACTIVE' | 'EXITED' | 'SUSPENDED';

export type TransactionType =
  | 'MEMBER_CONTRIBUTION'
  | 'OPERATING_CONTRIBUTION'
  | 'WITHDRAWAL'
  | 'EXIT_PAYOUT'
  | 'RENTAL_INCOME'
  | 'EXPENSE'
  | 'FUND_TRANSFER_IN'
  | 'FUND_TRANSFER_OUT'
  | 'CORRECTION'
  | 'REVERSAL'
  | 'OPENING_BALANCE';

export type TransactionDirection = 'CREDIT' | 'DEBIT';

export type FundType =
  | 'MEMBER_EQUITY'
  | 'OPERATING'
  | 'PROJECT'
  | 'RENTAL_INCOME'
  | 'RESERVE';

export type ContributionStatus = 'RECORDED' | 'VERIFIED' | 'DISPUTED' | 'REVERSED';

export type WithdrawalStatus = 'PENDING' | 'APPROVED' | 'PAID' | 'REJECTED';

export type WithdrawalType = 'EXIT_PAYOUT' | 'PARTIAL_WITHDRAWAL';

export type ExpenseCategory =
  | 'ADMINISTRATIVE'
  | 'MAINTENANCE'
  | 'UTILITIES'
  | 'SALARY'
  | 'TAX'
  | 'LEGAL'
  | 'CONSTRUCTION'
  | 'OTHER';

export type ExpenseStatus = 'SUBMITTED' | 'APPROVED' | 'DISBURSED' | 'REJECTED';

export type ProjectStatus =
  | 'PLANNING'
  | 'UNDER_CONSTRUCTION'
  | 'OPERATIONAL'
  | 'COMPLETED'
  | 'SUSPENDED';

export type ConfigValueType = 'DECIMAL' | 'INTEGER' | 'STRING' | 'BOOLEAN';

export type AuditAction =
  | 'CREATE'
  | 'UPDATE'
  | 'VERIFY'
  | 'REVERSE'
  | 'APPROVE'
  | 'REJECT'
  | 'EXIT'
  | 'DEACTIVATE'
  | 'LOGIN'
  | 'CONFIG_CHANGE';

export type AccountType = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'REVENUE' | 'EXPENSE';

export type NormalBalance = 'DEBIT' | 'CREDIT';

export type JournalEntryType =
  | 'CONTRIBUTION'
  | 'EXPENSE'
  | 'RENTAL'
  | 'TRANSFER'
  | 'SETTLEMENT'
  | 'OPENING_BALANCE'
  | 'REVERSAL'
  | 'ADJUSTMENT'
  | 'STANDARD'
  | 'GENERAL';

export type SettlementStatus =
  | 'OPEN'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'PARTIALLY_PAID'
  | 'PAID'
  | 'CANCELLED';

export type SettlementType = 'EXIT_SETTLEMENT' | 'PARTIAL_WITHDRAWAL';

// ==========================================
// 2. COMMON & PAGINATION WRAPPERS
// ==========================================

export interface PaginatedResult<T> {
  items: T[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

// ==========================================
// 3. ERROR ENVELOPE FORMAT
// ==========================================

export interface ApiErrorDetail {
  message?: string;
  error_code?: string;
  field_errors?: Record<string, string[]>;
}

export interface ApiErrorResponse {
  detail?: string | ApiErrorDetail | Array<{ loc: string[]; msg: string; type: string }>;
}

// ==========================================
// 4. AUTH & USERS
// ==========================================

export interface LoginRequest {
  second_factor?: string;
  username: string;
  password: string;
}

export interface UserResponse {
  is_mfa_enabled?: boolean;
  member_id?: string | null;
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  last_login?: string | null;
  created_at: string;
}

export type User = UserResponse;

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserResponse;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface MessageResponse {
  message: string;
}

export interface UserCreate {
  member_number?: string;
  username: string;
  email: string;
  full_name: string;
  role: UserRole;
  password: string;
}

export interface UserUpdate {
  member_number?: string;
  email?: string;
  full_name?: string;
  role?: UserRole;
  is_active?: boolean;
}

// ==========================================
// 5. MEMBERS & SHARES
// ==========================================

export interface ShareResponse {
  id: string;
  member_id: string;
  share_count: number;
  value_per_share: string;
  total_value: string;
  effective_date: string;
  created_at: string;
}

export interface MemberSummary {
  id: string;
  member_number: string;
  full_name: string;
  phone: string;
  status: MemberStatus;
  date_joined: string;
  current_share_count: number;
  current_share_value: string;
}

export interface MemberDetail extends MemberSummary {
  email?: string | null;
  address?: string | null;
  date_exited?: string | null;
  exit_reason?: string | null;
  notes?: string | null;
  shares: ShareResponse[];
}

export interface MemberCreate {
  member_number: string;
  full_name: string;
  phone: string;
  email?: string;
  address?: string;
  date_joined: string;
  notes?: string;
}

export type MemberCreatePayload = MemberCreate;

export interface MemberUpdate {
  full_name?: string;
  phone?: string;
  email?: string;
  address?: string;
  notes?: string;
}

export interface MemberExitRequest {
  settlement_amount?: string;
  exit_date: string;
  exit_reason: string;
  notes?: string;
}

// ==========================================
// 6. CONTRIBUTIONS
// ==========================================

export interface ContributionCreate {
  member_id: string;
  contribution_date: string;
  member_amount: string | number;     // 300.00
  operating_amount: string | number;  // 50.00
  bank_reference: string;
  period_label?: string;
  notes?: string;
}

export type ContributionCreatePayload = ContributionCreate;

export interface ContributionVerifyRequest {
  notes?: string;
}

export interface ContributionReverseRequest {
  reason: string;
}

export interface ContributionResponse {
  id: string;
  member_id: string;
  member_number?: string | null;
  member_name?: string | null;
  contribution_date: string;
  member_amount: string;
  operating_amount: string;
  total_amount: string;
  bank_reference: string;
  period_label?: string | null;
  status: ContributionStatus;
  journal_entry_id?: string | null;
  verified_by?: string | null;
  verified_at?: string | null;
  verification_notes?: string | null;
  receipt_number?: string | null;
  notes?: string | null;
  created_at: string;
}

// ==========================================
// 7. BANK & SUSPENSE
// ==========================================

export interface SuspenseDepositCreate {
  bank_reference: string;
  amount: string | number;
  statement_date?: string;
  deposit_date?: string;
  narrative?: string;
}

export interface SuspenseReconcileRequest {
  member_id?: string;
  split_member_amount?: string | number;
  split_operating_amount?: string | number;
  property_id?: string;
  unit_id?: string;
  tenant_name?: string;
  resolved_by_slip?: string;
  notes?: string;
}

export type SuspenseReconcilePayload = SuspenseReconcileRequest;

export interface SuspenseDepositResponse {
  id: string;
  bank_reference: string;
  amount: string;
  statement_date: string;
  deposit_date?: string | null;
  narrative?: string | null;
  status: string;
  journal_entry_id?: string | null;
  reconciled_journal_entry_id?: string | null;
  reconciled_to_type?: string | null;
  reconciled_to_id?: string | null;
  resolved_by_slip?: string | null;
  created_at: string;
}

export interface BankAccountCreate {
  bank_name: string;
  account_number: string;
  account_holder: string;
  branch: string;
  account_id?: string;
}

export interface BankAccountResponse {
  id: string;
  bank_name: string;
  account_number: string;
  account_holder: string;
  branch: string;
  account_id?: string | null;
  is_active: boolean;
  created_at: string;
}

export type BankAccount = BankAccountResponse;

// ==========================================
// 8. PROPERTIES & RENTALS (UBR-3)
// ==========================================

export interface PropertyCreate {
  name: string;
  address?: string;
  property_type?: string;
  total_units?: number;
  project_id?: string;
  acquisition_cost?: string | number;
  notes?: string;
}

export interface PropertyResponse {
  id: string;
  project_id?: string | null;
  name: string;
  property_type: string;
  address: string;
  total_units: number;
  acquisition_cost: string;
  current_valuation: string;
  is_active: boolean;
  notes?: string | null;
  created_at: string;
}

export interface RentalUnitCreate {
  unit_number?: string;
  unit_identifier?: string;
  unit_type?: string;
  floor_area_sqm?: string | number;
  monthly_rent: string | number;
  tenant_name?: string;
  tenant_phone?: string;
  tenant_email?: string;
  lease_start?: string;
  lease_end?: string;
  is_occupied?: boolean;
  notes?: string;
}

export interface RentalUnitResponse {
  id: string;
  property_id: string;
  unit_number: string;
  unit_identifier?: string | null;
  unit_type?: string | null;
  floor_area_sqm?: string | null;
  monthly_rent: string;
  is_occupied: boolean;
  tenant_name?: string | null;
  tenant_phone?: string | null;
  tenant_email?: string | null;
  lease_start?: string | null;
  lease_end?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface RentalIncomeCreate {
  property_id: string;
  rental_unit_id: string;
  unit_id?: string;
  tenant_name: string;
  amount: string | number;
  payment_date?: string;
  payment_method?: string;
  bank_reference: string;
  period_label?: string;
  notes?: string;
}

export type RentalIncomePayload = RentalIncomeCreate;

export interface RentalIncomeResponse {
  id: string;
  property_id: string;
  rental_unit_id: string;
  tenant_name: string;
  amount: string;
  payment_date: string;
  payment_method: string;
  bank_reference: string;
  period_label?: string | null;
  journal_entry_id?: string | null;
  notes?: string | null;
  created_at: string;
}

// ==========================================
// 9. CAPITAL PROJECTS
// ==========================================

export interface ProjectCreate {
  name: string;
  description?: string;
  budget?: string | number;
  status?: string;
  fund_id?: string;
  start_date?: string;
  target_completion_date?: string;
  notes?: string;
}

export interface ProjectUpdate {
  name?: string;
  description?: string;
  budget?: string | number;
  status?: string;
  target_completion_date?: string;
  completion_date?: string;
  notes?: string;
}

export interface ProjectResponse {
  id: string;
  name: string;
  description?: string | null;
  status: ProjectStatus;
  fund_id?: string | null;
  budget: string;
  spent: string;
  actual_cost?: string | null;
  start_date: string;
  target_completion_date?: string | null;
  completion_date?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at?: string | null;
}

// ==========================================
// 10. RESTRICTED FUNDS
// ==========================================

export interface FundCreate {
  name: string;
  fund_type: FundType;
  description: string;
  initial_balance?: string | number;
}

export interface FundResponse {
  reconciled?: boolean | null;
  variance?: string | null;
  id: string;
  name: string;
  fund_type: FundType;
  description: string;
  current_balance: string;
  is_active: boolean;
  created_at: string;
}

export interface FundTransferCreate {
  request_id?: string;
  source_fund_id: string;
  destination_fund_id: string;
  amount: string | number;
  description: string;
  transfer_date?: string;
}

export type FundTransferPayload = FundTransferCreate;

export interface FundTransferResponse {
  id: string;
  source_fund_id: string;
  destination_fund_id: string;
  amount: string;
  transfer_date: string;
  description: string;
  journal_entry_id?: string | null;
  created_by: string;
  created_at: string;
}

// ==========================================
// 11. EXPENSES (MAKER-CHECKER)
// ==========================================

export interface ExpenseCreate {
  fund_id?: string;
  project_id?: string;
  property_id?: string;
  category: ExpenseCategory | string;
  amount: string | number;
  expense_date: string;
  vendor: string;
  description: string;
  receipt_reference?: string;
  receipt_url?: string;
  notes?: string;
}

export interface ExpenseApproveRequest {
  notes?: string;
}

export interface ExpenseRejectRequest {
  reason: string;
}

export interface ExpenseDisburseRequest {
  disbursement_date?: string;
  bank_account_id?: string;
  bank_reference?: string;
}

export interface ExpenseResponse {
  id: string;
  voucher_number?: string | null;
  fund_id?: string | null;
  project_id?: string | null;
  property_id?: string | null;
  category: ExpenseCategory;
  amount: string;
  expense_date: string;
  vendor: string;
  description: string;
  receipt_reference?: string | null;
  receipt_url?: string | null;
  status: ExpenseStatus;
  notes?: string | null;
  rejection_reason?: string | null;
  created_by: string;
  submitted_by?: string | null;
  submitted_at?: string | null;
  approved_by?: string | null;
  approved_at?: string | null;
  disbursed_by?: string | null;
  disbursed_at?: string | null;
  bank_account_id?: string | null;
  journal_entry_id?: string | null;
  created_at: string;
}

// ==========================================
// 12. SETTLEMENTS (POLICY QUARANTINED)
// ==========================================

export interface SettlementCreateRequest {
  member_id: string;
  settlement_type?: SettlementType;
  total_approved_amount: string | number;
  waiting_period_end_date?: string;
  notes?: string;
}

export interface SettlementApproveRequest {
  notes?: string;
}

export interface SettlementDisburseRequest {
  amount: string | number;
  payment_date: string;
  bank_account_id?: string;
  bank_reference: string;
  notes?: string;
}

export interface SettlementResponse {
  id: string;
  member_id: string;
  member_number?: string | null;
  member_name?: string | null;
  settlement_type: SettlementType;
  status: SettlementStatus;
  total_approved_amount: string;
  paid_amount: string;
  waiting_period_end_date?: string | null;
  notes?: string | null;
  created_by: string;
  approved_by?: string | null;
  approved_at?: string | null;
  disbursed_by?: string | null;
  paid_at?: string | null;
  journal_entry_id?: string | null;
  created_at: string;
}

// ==========================================
// 13. TRANSACTIONS & DOUBLE-ENTRY LEDGER
// ==========================================

export interface JournalLineInput {
  account_id?: string;
  account_code?: string;
  fund_id?: string;
  member_id?: string;
  project_id?: string;
  bank_account_id?: string;
  debit: string | number;
  credit: string | number;
  description?: string;
}

export interface JournalLineResponse {
  id: string;
  journal_entry_id: string;
  line_no: number;
  account_id: string;
  account_code?: string | null;
  account_name?: string | null;
  fund_id?: string | null;
  member_id?: string | null;
  project_id?: string | null;
  bank_account_id?: string | null;
  debit_amount: string;
  credit_amount: string;
  description?: string | null;
}

export interface JournalEntryCreate {
  entry_date: string;
  reference_type?: string;
  reference_id?: string;
  entry_type?: string;
  description: string;
  idempotency_key: string;
  lines: JournalLineInput[];
}

export interface JournalEntryReverseRequest {
  reason: string;
  idempotency_key?: string;
}

export interface JournalEntryResponse {
  id: string;
  entry_date: string;
  posted_at: string;
  source_type: string;
  source_id?: string | null;
  entry_type: string;
  description: string;
  idempotency_key: string;
  payload_hash: string;
  reversal_of_entry_id?: string | null;
  created_by: string;
  total_amount: string;
  lines: JournalLineResponse[];
}

export type JournalEntry = JournalEntryResponse;

export interface AccountBalanceResponse {
  account_id: string;
  account_code: string;
  account_name: string;
  account_type: AccountType;
  normal_balance: NormalBalance;
  total_debit: string;
  total_credit: string;
  net_balance: string;
}

export type AccountBalance = AccountBalanceResponse;

export interface TrialBalanceResponse {
  as_of_date?: string | null;
  from_date?: string | null;
  to_date?: string | null;
  accounts: AccountBalanceResponse[];
  total_debits: string;
  total_credits: string;
  is_balanced: boolean;
}

export type TrialBalanceReport = TrialBalanceResponse;

export interface TrialBalanceEquilibriumResponse {
  total_debits: string | number;
  total_credits: string | number;
  is_balanced: boolean;
  discrepancy: string | number;
  assets: string | number;
  liabilities: string | number;
  equity: string | number;
  revenue: string | number;
  expenses: string | number;
  balance_sheet_equation_holds: boolean;
  ledger_health_score: string | number;
}

// ==========================================
// 14. CONFIGURATION & AUDIT
// ==========================================

export interface ConfigValue {
  id: string;
  config_key: string;
  config_value: string;
  value_type: ConfigValueType;
  description: string;
  effective_from: string;
  effective_to?: string | null;
  created_at: string;
  created_by: string;
}

export interface ConfigUpdate {
  config_value: string;
  effective_from?: string;
  description?: string;
}

export interface ConfigHistory {
  config_key: string;
  history: ConfigValue[];
}

export interface AuditLogResponse {
  id: string;
  user_id: string;
  action: string;
  entity_type: string;
  entity_id: string;
  old_values?: Record<string, unknown> | null;
  new_values?: Record<string, unknown> | null;
  ip_address?: string | null;
  created_at: string;
}

// ==========================================
// 15. REPORTS
// ==========================================

export interface MemberComplianceItem {
  member_id: string;
  member_number: string;
  full_name: string;
  prompt_payer: boolean;
  cycles_due: number;
  cycles_paid: number;
  arrears_count: number;
  total_paid: string;
  total_arrears?: string | null;
}

export interface MemberComplianceReport {
  items: MemberComplianceItem[];
  total_members: number;
  compliant_count: number;
  arrears_count: number;
}

export interface RevenueOrExpenseItem {
  account_code: string;
  account_name: string;
  amount: string;
}

export interface IncomeStatementReport {
  daily?: { date: string; revenue: string; expense: string }[];
  start_date?: string;
  end_date?: string;
  revenues: RevenueOrExpenseItem[];
  total_revenue: string;
  expenses: RevenueOrExpenseItem[];
  total_expenses: string;
  total_expense?: string;
  net_surplus_deficit: string;
  net_surplus?: string;
}

export interface MemberStatementTransaction {
  date: string;
  reference: string;
  description: string;
  debit: string;
  credit: string;
  running_balance: string;
}

export interface MemberStatementResponse {
  member: MemberSummary;
  contributions: Array<{
    id: string;
    contribution_date: string;
    member_amount: string;
    operating_amount: string;
    total_amount: string;
    bank_reference: string;
    period_label?: string | null;
    status: string;
    created_at?: string | null;
  }>;
  withdrawals: Array<Record<string, unknown>>;
  net_balance: string;     // GL 2010
  share_equity: string;    // GL 3010
  total_holding: string;   // net_balance + share_equity
  is_reconciled_to_gl: boolean | null;
  as_of_date: string;
}

export type MemberStatement = MemberStatementResponse;

export interface DashboardMetrics {
  active_members: number;
  prompt_members: number;
  arrears_members: number;
  total_cash_and_bank: string;
  net_surplus: string;
  mall_fund_balance: string;
}
