import { apiClient } from './client';

export interface CommercialLease {
  id: string;
  lease_number: string;
  rental_unit_id: string;
  unit_number?: string;
  property_name?: string;
  tenant_name: string;
  tenant_phone: string;
  tenant_email?: string;
  monthly_rent: string;
  deposit_amount: string;
  annual_escalation_pct: string;
  next_escalation_date?: string | null;
  security_deposit_status: 'NOT_PAID' | 'HELD' | 'REFUNDED' | 'APPLIED_TO_ARREARS' | string;
  security_deposit_journal_id?: string | null;
  lease_start: string;
  lease_end?: string | null;
  status: 'ACTIVE' | 'EXPIRED' | 'TERMINATED' | string;
  terms?: string | null;
  created_by?: string;
  created_at: string;
}

export interface RentInvoice {
  id: string;
  invoice_number: string;
  lease_id: string;
  rental_unit_id: string;
  property_id: string;
  property_name?: string;
  unit_number?: string;
  tenant_name?: string;
  period_label: string;
  rent_amount: string;
  due_date: string;
  status: 'ISSUED' | 'PARTIALLY_PAID' | 'PAID' | 'CANCELLED' | string;
  paid_amount: string;
  created_by?: string;
  created_at: string;
}

export interface CreateLeasePayload {
  rental_unit_id: string;
  tenant_name: string;
  tenant_phone: string;
  tenant_email?: string | null;
  monthly_rent: string;
  deposit_amount?: string;
  annual_escalation_pct?: string;
  lease_start: string;
  lease_end?: string | null;
  terms?: string | null;
}

export interface PayInvoicePayload {
  amount: string;
  payment_date: string;
  bank_reference: string;
  bank_account_id?: string | null;
}

export interface SecurityDepositPayload {
  bank_account_id: string;
  payment_date: string;
  bank_reference: string;
}

export const leasesApi = {
  getLeases: async (status?: string): Promise<CommercialLease[]> => {
    const res = await apiClient.get<CommercialLease[]>('/leases', {
      params: { status },
    });
    return res.data;
  },

  getLease: async (leaseId: string): Promise<CommercialLease> => {
    const res = await apiClient.get<CommercialLease>(`/leases/${leaseId}`);
    return res.data;
  },

  createLease: async (payload: CreateLeasePayload): Promise<CommercialLease> => {
    const res = await apiClient.post<CommercialLease>('/leases', payload);
    return res.data;
  },

  recordSecurityDeposit: async (
    leaseId: string,
    payload: SecurityDepositPayload
  ): Promise<CommercialLease> => {
    const res = await apiClient.post<CommercialLease>(`/leases/${leaseId}/security-deposit`, payload);
    return res.data;
  },

  generateInvoice: async (
    leaseId: string,
    periodLabel: string,
    dueDate: string
  ): Promise<RentInvoice> => {
    const res = await apiClient.post<RentInvoice>(`/leases/${leaseId}/invoices/generate`, null, {
      params: { period_label: periodLabel, due_date: dueDate },
    });
    return res.data;
  },

  listLeaseInvoices: async (leaseId: string): Promise<RentInvoice[]> => {
    const res = await apiClient.get<RentInvoice[]>(`/leases/${leaseId}/invoices`);
    return res.data;
  },

  payInvoice: async (invoiceId: string, payload: PayInvoicePayload): Promise<RentInvoice> => {
    const res = await apiClient.post<RentInvoice>(`/leases/invoices/${invoiceId}/pay`, payload);
    return res.data;
  },
};
