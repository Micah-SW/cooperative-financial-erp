import { apiClient } from './client';

export interface ComparativeReportItem {
  account_code: string;
  account_name: string;
  account_type: string;
  period_a_amount: string;
  period_b_amount: string;
  variance_amount: string;
  variance_pct: string;
}

export interface ComparativeReportResponse {
  period_a_label: string;
  period_b_label: string;
  items: ComparativeReportItem[];
  total_variance_revenue: string;
  total_variance_expense: string;
}

export interface CashFlowActivityGroup {
  category_name: string;
  items: Array<{
    description?: string;
    account_code?: string;
    amount?: string | number;
    [key: string]: any;
  }>;
  net_amount: string;
}

export interface CashFlowStatementResponse {
  start_date: string;
  end_date: string;
  opening_cash: string;
  operating_activities: CashFlowActivityGroup;
  investing_activities: CashFlowActivityGroup;
  financing_activities: CashFlowActivityGroup;
  net_cash_change: string;
  closing_cash: string;
  is_reconciled: boolean;
}

export interface FundSummaryRow {
  fund_id: string;
  fund_name: string;
  fund_type: string;
  opening_balance: string;
  inflows: string;
  outflows: string;
  transfers: string;
  closing_balance: string;
  gl_control_balance: string;
  is_balanced: boolean;
}

export interface FundSummaryMatrixResponse {
  as_of_date: string;
  rows: FundSummaryRow[];
}

export interface TrialBalanceEquilibriumResponse {
  total_debits: string;
  total_credits: string;
  is_balanced: boolean;
  discrepancy: string;
  assets: string;
  liabilities: string;
  equity: string;
  revenue: string;
  expenses: string;
  balance_sheet_equation_holds: boolean;
  ledger_health_score: string;
}

export const advancedReportsApi = {
  getComparativeReport: async (params: {
    period_a_start: string;
    period_a_end: string;
    period_b_start: string;
    period_b_end: string;
    period_a_label?: string;
    period_b_label?: string;
  }): Promise<ComparativeReportResponse> => {
    const res = await apiClient.get<ComparativeReportResponse>('/reports/advanced/comparative', {
      params,
    });
    return res.data;
  },

  getCashFlowStatement: async (params: {
    start_date: string;
    end_date: string;
  }): Promise<CashFlowStatementResponse> => {
    const res = await apiClient.get<CashFlowStatementResponse>('/reports/advanced/cash-flow', {
      params,
    });
    return res.data;
  },

  getFundSummaryMatrix: async (asOfDate?: string): Promise<FundSummaryMatrixResponse> => {
    const res = await apiClient.get<FundSummaryMatrixResponse>('/reports/advanced/fund-summary', {
      params: { as_of_date: asOfDate },
    });
    return res.data;
  },

  getTrialBalanceEquilibrium: async (asOfDate?: string): Promise<TrialBalanceEquilibriumResponse> => {
    const res = await apiClient.get<TrialBalanceEquilibriumResponse>('/reports/advanced/equilibrium', {
      params: { as_of_date: asOfDate },
    });
    return res.data;
  },
};
