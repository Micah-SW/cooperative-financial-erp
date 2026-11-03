import { apiGet, apiPost } from './client';
import {
  SettlementApproveRequest,
  SettlementCreateRequest,
  SettlementDisburseRequest,
  SettlementResponse,
  SettlementStatus,
} from '../types';

export const settlementsApi = {
  listSettlements: (params?: {
    member_id?: string;
    status?: SettlementStatus;
  }): Promise<SettlementResponse[]> =>
    apiGet<SettlementResponse[]>('/settlements', { params }),

  getSettlement: (id: string): Promise<SettlementResponse> =>
    apiGet<SettlementResponse>(`/settlements/${id}`),

  createSettlement: (data: SettlementCreateRequest): Promise<SettlementResponse> =>
    apiPost<SettlementResponse>('/settlements', data),

  approveSettlement: (
    id: string,
    data?: SettlementApproveRequest
  ): Promise<SettlementResponse> =>
    apiPost<SettlementResponse>(`/settlements/${id}/approve`, data),

  disburseSettlement: (
    id: string,
    data: SettlementDisburseRequest
  ): Promise<SettlementResponse> =>
    apiPost<SettlementResponse>(`/settlements/${id}/disburse`, data),
};
