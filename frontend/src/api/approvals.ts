import { apiClient } from './client';

export type ApprovalCategory = 'EXPENSE' | 'SETTLEMENT' | 'FUND_TRANSFER' | 'CONTRACT_MILESTONE';
export type ApprovalStatus = 'PENDING_L1' | 'PENDING_L2' | 'APPROVED' | 'REJECTED';

export interface ApprovalPolicy {
  id: string;
  transaction_category: ApprovalCategory;
  min_amount: string;
  max_amount: string | null;
  required_role_level_1: string;
  required_role_level_2: string | null;
  requires_dual_approval: boolean;
  is_active: boolean;
  created_by: string;
  created_at: string;
}

export interface CreateApprovalPolicyPayload {
  transaction_category: ApprovalCategory;
  min_amount?: string;
  max_amount?: string | null;
  required_role_level_1: string;
  required_role_level_2?: string | null;
  requires_dual_approval?: boolean;
}

export interface ApprovalRequest {
  id: string;
  entity_type: string;
  entity_id: string;
  amount: string;
  policy_id: string;
  current_status: ApprovalStatus;
  created_by: string;
  l1_approver_id: string | null;
  l1_approved_at: string | null;
  l1_notes: string | null;
  l2_approver_id: string | null;
  l2_approved_at: string | null;
  l2_notes: string | null;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string | null;
  // Enhanced client-side / join fields
  category?: ApprovalCategory;
  entity_reference?: string;
  description?: string;
  creator_name?: string;
}


export interface CreateApprovalRequestPayload {
  entity_type: string;
  entity_id: string;
  amount: string;
  category: ApprovalCategory;
}

export interface ApprovalActionPayload {
  notes?: string;
}

export interface ApprovalRejectPayload {
  rejection_reason: string;
}

export interface ApprovalQueueSummary {
  pending_l1: number;
  pending_l2: number;
  total_pending: number;
  total_approved: number;
  total_rejected: number;
  total_pending_amount: string;
}

export const approvalsApi = {
  listPolicies: async (category?: ApprovalCategory, isActive = true): Promise<ApprovalPolicy[]> => {
    const res = await apiClient.get<ApprovalPolicy[]>('/approvals/policies', {
      params: { category, is_active: isActive },
    });
    return res.data;
  },

  createPolicy: async (payload: CreateApprovalPolicyPayload): Promise<ApprovalPolicy> => {
    const res = await apiClient.post<ApprovalPolicy>('/approvals/policies', payload);
    return res.data;
  },

  listRequests: async (statusFilter?: ApprovalStatus | string, entityType?: string): Promise<ApprovalRequest[]> => {
    const res = await apiClient.get<ApprovalRequest[]>('/approvals/requests', {
      params: { status: statusFilter, entity_type: entityType },
    });
    return res.data;
  },

  getRequest: async (requestId: string): Promise<ApprovalRequest> => {
    const res = await apiClient.get<ApprovalRequest>(`/approvals/requests/${requestId}`);
    return res.data;
  },

  createRequest: async (payload: CreateApprovalRequestPayload): Promise<ApprovalRequest> => {
    const res = await apiClient.post<ApprovalRequest>('/approvals/requests', payload);
    return res.data;
  },

  approveRequest: async (requestId: string, notes?: string): Promise<ApprovalRequest> => {
    const res = await apiClient.post<ApprovalRequest>(`/approvals/requests/${requestId}/approve`, { notes });
    return res.data;
  },

  rejectRequest: async (requestId: string, rejectionReason: string): Promise<ApprovalRequest> => {
    const res = await apiClient.post<ApprovalRequest>(`/approvals/requests/${requestId}/reject`, {
      rejection_reason: rejectionReason,
    });
    return res.data;
  },
};
