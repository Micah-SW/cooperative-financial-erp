import { apiGet, apiPost, apiPatch } from './client';
import {
  MemberCreate,
  MemberDetail,
  MemberExitRequest,
  MemberStatus,
  MemberSummary,
  MemberUpdate,
  PaginatedResult,
  MemberStatementResponse,
} from '../types';

export const membersApi = {
  listMembers: (params?: {
    page?: number;
    per_page?: number;
    status?: MemberStatus;
    search?: string;
  }): Promise<PaginatedResult<MemberSummary>> =>
    apiGet<PaginatedResult<MemberSummary>>('/members', { params }),

  getMember: (id: string): Promise<MemberDetail> =>
    apiGet<MemberDetail>(`/members/${id}`),

  createMember: (data: MemberCreate): Promise<MemberDetail> =>
    apiPost<MemberDetail>('/members', data),

  updateMember: (id: string, data: MemberUpdate): Promise<MemberDetail> =>
    apiPatch<MemberDetail>(`/members/${id}`, data),

  exitMember: (id: string, data: MemberExitRequest): Promise<MemberDetail> =>
    apiPost<MemberDetail>(`/members/${id}/exit`, data),

  getMemberStatement: (
    id: string,
    params?: { from_date?: string; to_date?: string }
  ): Promise<MemberStatementResponse> =>
    apiGet<MemberStatementResponse>(`/members/${id}/statement`, { params }),
};
