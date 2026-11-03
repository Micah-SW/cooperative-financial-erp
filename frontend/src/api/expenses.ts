import { apiGet, apiPost } from './client';
import {
  ExpenseApproveRequest,
  ExpenseCategory,
  ExpenseCreate,
  ExpenseDisburseRequest,
  ExpenseRejectRequest,
  ExpenseResponse,
  PaginatedResult,
} from '../types';

export const expensesApi = {
  listExpenses: (params?: {
    page?: number;
    per_page?: number;
    fund_id?: string;
    category?: ExpenseCategory;
    project_id?: string;
  }): Promise<PaginatedResult<ExpenseResponse>> =>
    apiGet<PaginatedResult<ExpenseResponse>>('/expenses', { params }),

  getExpense: (id: string): Promise<ExpenseResponse> =>
    apiGet<ExpenseResponse>(`/expenses/${id}`),

  createExpense: (data: ExpenseCreate): Promise<ExpenseResponse> =>
    apiPost<ExpenseResponse>('/expenses', data),

  approveExpense: (
    id: string,
    data?: ExpenseApproveRequest
  ): Promise<ExpenseResponse> =>
    apiPost<ExpenseResponse>(`/expenses/${id}/approve`, data),

  disburseExpense: (
    id: string,
    data?: ExpenseDisburseRequest
  ): Promise<ExpenseResponse> =>
    apiPost<ExpenseResponse>(`/expenses/${id}/disburse`, data),

  rejectExpense: (
    id: string,
    data: ExpenseRejectRequest
  ): Promise<ExpenseResponse> =>
    apiPost<ExpenseResponse>(`/expenses/${id}/reject`, data),
};
