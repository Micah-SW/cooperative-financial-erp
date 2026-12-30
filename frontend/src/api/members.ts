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
  async directory() {
    const first = await membersApi.listMembers({ per_page: 100 });
    const items = [...first.items];
    for (let page = 2; page <= first.pages; page++) {
      const next = await membersApi.listMembers({ page, per_page: 100 });
      items.push(...next.items);
    }
    if (items.length !== first.total || new Set(items.map(m => m.id)).size !== first.total) {
      throw new Error('The directory changed while loading. Please retry.');
    }
    return { items };
  },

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
