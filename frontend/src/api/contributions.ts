import { apiGet, apiPost } from './client';
import {
  ContributionCreate,
  ContributionResponse,
  ContributionReverseRequest,
  ContributionStatus,
  ContributionVerifyRequest,
  PaginatedResult,
} from '../types';

export const contributionsApi = {
  listContributions: (params?: {
    page?: number;
    per_page?: number;
    member_id?: string;
    status?: ContributionStatus;
    period?: string;
  }): Promise<PaginatedResult<ContributionResponse>> =>
    apiGet<PaginatedResult<ContributionResponse>>('/contributions', { params }),

  getContribution: (id: string): Promise<ContributionResponse> =>
    apiGet<ContributionResponse>(`/contributions/${id}`),

  recordContribution: (data: ContributionCreate): Promise<ContributionResponse> =>
    apiPost<ContributionResponse>('/contributions', data),

  verifyContribution: (
    id: string,
    data: ContributionVerifyRequest
  ): Promise<ContributionResponse> =>
    apiPost<ContributionResponse>(`/contributions/${id}/verify`, data),

  reverseContribution: (
    id: string,
    data: ContributionReverseRequest
  ): Promise<ContributionResponse> =>
    apiPost<ContributionResponse>(`/contributions/${id}/reverse`, data),
};
