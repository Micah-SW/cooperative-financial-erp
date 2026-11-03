import { apiGet, apiPost } from './client';
import {
  BankAccountCreate,
  BankAccountResponse,
  SuspenseDepositCreate,
  SuspenseDepositResponse,
  SuspenseReconcileRequest,
} from '../types';

export const bankApi = {
  listSuspense: (params?: { status_filter?: string }): Promise<SuspenseDepositResponse[]> =>
    apiGet<SuspenseDepositResponse[]>('/bank/suspense', { params }),

  parkSuspenseDeposit: (
    data: SuspenseDepositCreate
  ): Promise<SuspenseDepositResponse> =>
    apiPost<SuspenseDepositResponse>('/bank/suspense', data),

  reconcileSuspense: (
    id: string,
    data: SuspenseReconcileRequest
  ): Promise<SuspenseDepositResponse> =>
    apiPost<SuspenseDepositResponse>(`/bank/suspense/${id}/reconcile`, data),

  listBankAccounts: (): Promise<BankAccountResponse[]> =>
    apiGet<BankAccountResponse[]>('/bank/accounts'),

  createBankAccount: (data: BankAccountCreate): Promise<BankAccountResponse> =>
    apiPost<BankAccountResponse>('/bank/accounts', data),
};
