import { apiGet, apiPost } from './client';
import { AuditAction, AuditLogResponse, PaginatedResult } from '../types';

export interface AuditVerificationResult {
  chain_valid: boolean;
  total_checked: number;
  from_seq?: number;
  to_seq?: number;
  broken_seq?: number | null;
  detail?: string;
  verified_at?: string;
}

export interface AuditCheckpoint {
  id: string;
  sequence_number: number;
  merkle_root: string;
  previous_checkpoint_id?: string | null;
  created_at: string;
  created_by?: string;
}

export const auditApi = {
  listAuditLogs: (params?: {
    user_id?: string;
    entity_type?: string;
    action?: AuditAction;
    entity_id?: string;
    from_date?: string;
    to_date?: string;
    page?: number;
    per_page?: number;
    correlation_id?: string;
  }): Promise<PaginatedResult<AuditLogResponse>> =>
    apiGet<PaginatedResult<AuditLogResponse>>('/audit-logs', { params }),

  verifyChain: (params?: { from_seq?: number; to_seq?: number }): Promise<AuditVerificationResult> =>
    apiGet<AuditVerificationResult>('/audit-logs/verify', { params }),

  createCheckpoint: (): Promise<AuditCheckpoint> =>
    apiPost<AuditCheckpoint>('/audit-logs/checkpoints', {}),

  listCheckpoints: (params?: { page?: number; per_page?: number }): Promise<PaginatedResult<AuditCheckpoint>> =>
    apiGet<PaginatedResult<AuditCheckpoint>>('/audit-logs/checkpoints', { params }),
};
