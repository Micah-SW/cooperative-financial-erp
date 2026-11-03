import { apiGet, apiPost } from './client';
import {
  JournalEntryCreate,
  JournalEntryResponse,
  JournalEntryReverseRequest,
  TrialBalanceResponse,
} from '../types';

export const transactionsApi = {
  listTransactions: (): Promise<JournalEntryResponse[]> =>
    apiGet<JournalEntryResponse[]>('/transactions'),

  getTransaction: (id: string): Promise<JournalEntryResponse> =>
    apiGet<JournalEntryResponse>(`/transactions/${id}`),

  postJournalEntry: (data: JournalEntryCreate): Promise<JournalEntryResponse> =>
    apiPost<JournalEntryResponse>('/transactions', data),

  reverseJournalEntry: (
    id: string,
    data: JournalEntryReverseRequest
  ): Promise<JournalEntryResponse> =>
    apiPost<JournalEntryResponse>(`/transactions/${id}/reverse`, data),

  getTrialBalance: (as_of_date?: string): Promise<TrialBalanceResponse> =>
    apiGet<TrialBalanceResponse>('/transactions/trial-balance', { params: { as_of_date } }),
};
