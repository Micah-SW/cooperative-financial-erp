import { apiGet, apiPost } from './client';
import {
  FundResponse,
  FundTransferCreate,
  FundTransferResponse,
} from '../types';

export const fundsApi = {
  listFunds: (): Promise<FundResponse[]> =>
    apiGet<FundResponse[]>('/funds'),

  getFund: (id: string): Promise<FundResponse> =>
    apiGet<FundResponse>(`/funds/${id}`),

  transferFunds: (data: FundTransferCreate): Promise<FundTransferResponse> =>
    apiPost<FundTransferResponse>('/funds/transfers', data),
};
