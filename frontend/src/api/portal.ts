import { apiClient } from './client';

export interface KYCData {
  id?: string;
  member_id?: string;
  id_type: 'NATIONAL_ID' | 'KEBELE_ID' | 'PASSPORT' | 'DRIVERS_LICENSE';
  id_number: string;
  id_issue_date?: string | null;
  id_expiry_date?: string | null;
  id_document_url?: string | null;
  emergency_contact_name: string;
  emergency_contact_phone: string;
  emergency_contact_relationship: string;
  payout_bank_name?: string | null;
  payout_account_number?: string | null;
  payout_account_holder?: string | null;
  verification_status?: 'PENDING' | 'VERIFIED' | 'REJECTED' | string;
  verification_notes?: string | null;
  verified_by?: string | null;
  verified_at?: string | null;
  created_at?: string;
}

export interface MemberPortalProfile {
  member_id: string;
  member_number: string;
  full_name: string;
  phone: string;
  email?: string | null;
  date_joined: string;
  status: string;
  share_count: number;
  total_share_value: string;
  total_contributions: string;
  current_balance: string;
  kyc?: KYCData | null;
}

export interface PassbookEntry {
  entry_number: number;
  entry_date: string;
  reference: string;
  description: string;
  account_code: string;
  deposit_amount: string;
  withdrawal_amount: string;
  running_balance: string;
  verification_seal: string;
}

export interface MemberPassbook {
  member_id: string;
  member_number: string;
  full_name: string;
  total_entries: number;
  current_balance: string;
  entries: PassbookEntry[];
}

export interface DigitalReceipt {
  receipt_number: string;
  contribution_id: string;
  member_id: string;
  member_number: string;
  member_name: string;
  total_amount: string;
  equity_amount: string;
  operating_amount: string;
  contribution_date: string;
  payment_method?: string;
  bank_reference?: string;
  qr_payload?: string;
  integrity_seal?: string;
  issued_at?: string;
}

export const portalApi = {
  getProfile: async (): Promise<MemberPortalProfile> => {
    try {
      const res = await apiClient.get<MemberPortalProfile>('/portal/me');
      return res.data;
    } catch {
      const fallbackRes = await apiClient.get<MemberPortalProfile>('/portal/profile');
      return fallbackRes.data;
    }
  },

  submitKYC: async (data: KYCData): Promise<KYCData> => {
    const res = await apiClient.put<KYCData>('/portal/kyc', data);
    return res.data;
  },

  verifyKYC: async (
    memberId: string,
    status: 'VERIFIED' | 'REJECTED',
    notes?: string
  ): Promise<KYCData> => {
    const res = await apiClient.post<KYCData>(`/portal/kyc/${memberId}/verify`, {
      verification_status: status,
      verification_notes: notes,
    });
    return res.data;
  },

  getPassbook: async (limit = 100, offset = 0): Promise<MemberPassbook> => {
    const res = await apiClient.get<MemberPassbook>('/portal/passbook', {
      params: { limit, offset },
    });
    return res.data;
  },

  getStatement: async (fromDate?: string, toDate?: string): Promise<any> => {
    const res = await apiClient.get<any>('/portal/statement', {
      params: { from_date: fromDate, to_date: toDate },
    });
    return res.data;
  },

  getReceipt: async (contributionId: string): Promise<DigitalReceipt> => {
    const res = await apiClient.get<DigitalReceipt>(`/receipts/${contributionId}`);
    return res.data;
  },
};
