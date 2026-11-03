import { apiGet } from './client';
import { AuditAction, AuditLogResponse, PaginatedResult } from '../types';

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
  }): Promise<PaginatedResult<AuditLogResponse>> =>
    apiGet<PaginatedResult<AuditLogResponse>>('/audit-logs', { params }),
};
