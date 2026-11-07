import { apiGet } from './client';
import {
  IncomeStatementReport,
  MemberComplianceReport,
  MemberStatementResponse,
  TrialBalanceResponse,
  TrialBalanceEquilibriumResponse,
} from '../types';

export const reportsApi = {
  getMemberComplianceReport: (): Promise<MemberComplianceReport> =>
    apiGet<MemberComplianceReport>('/reports/member-compliance'),

  getTrialBalanceReport: (as_of_date?: string): Promise<TrialBalanceResponse> =>
    apiGet<TrialBalanceResponse>('/reports/trial-balance', { params: { as_of_date } }),

  getIncomeStatementReport: (params?: {
    start_date?: string;
    end_date?: string;
  }): Promise<IncomeStatementReport> =>
    apiGet<IncomeStatementReport>('/reports/income-statement', { params }),

  getMemberStatementReport: (
    memberId: string,
    params?: { from_date?: string; to_date?: string }
  ): Promise<MemberStatementResponse> =>
    apiGet<MemberStatementResponse>(`/reports/member/${memberId}/statement`, { params }),

  getEquilibrium: (as_of_date?: string): Promise<TrialBalanceEquilibriumResponse> =>
    apiGet<TrialBalanceEquilibriumResponse>('/reports/advanced/equilibrium', { params: { as_of_date } }),
};

