import { apiClient } from './client';

export interface ProjectPhase {
  id: string;
  project_id: string;
  phase_number: number;
  name: string;
  description?: string;
  budget: string;
  spent: string;
  start_date: string;
  target_completion_date?: string;
  actual_completion_date?: string;
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED' | 'SUSPENDED';
}

export interface ContractorContract {
  id: string;
  project_id: string;
  phase_id?: string;
  contract_number: string;
  contractor_name: string;
  contractor_tin: string;
  contractor_phone: string;
  scope_of_work: string;
  total_contract_value: string;
  retention_pct: string;
  signed_date: string;
  status: 'ACTIVE' | 'COMPLETED' | 'TERMINATED';
}

export interface ProjectMilestone {
  id: string;
  contract_id: string;
  milestone_number: number;
  title: string;
  deliverable_description: string;
  gross_amount: string;
  retention_amount: string;
  net_payable_amount: string;
  engineer_certificate_ref?: string;
  status: 'PENDING' | 'CERTIFIED' | 'APPROVED' | 'DISBURSED';
  certified_by?: string;
  certified_at?: string;
  approved_by?: string;
  expense_id?: string;
  created_at: string;
}

export interface ContractorRetention {
  id: string;
  contract_id: string;
  milestone_id: string;
  retention_amount: string;
  defect_liability_period_months: number;
  release_due_date: string;
  status: 'HELD' | 'ELIGIBLE_FOR_RELEASE' | 'RELEASED';
  release_expense_id?: string;
  notes?: string;
  created_at: string;
}

export const projectPhasesApi = {
  getPhases: async (projectId: string): Promise<ProjectPhase[]> => {
    const res = await apiClient.get<ProjectPhase[]>(`/projects/${projectId}/phases`);
    return res.data;
  },

  createPhase: async (
    projectId: string,
    payload: {
      phase_number: number;
      name: string;
      description?: string;
      budget: string;
      start_date: string;
      target_completion_date?: string;
    }
  ): Promise<ProjectPhase> => {
    const res = await apiClient.post<ProjectPhase>(`/projects/${projectId}/phases`, payload);
    return res.data;
  },

  getContracts: async (projectId: string): Promise<ContractorContract[]> => {
    const res = await apiClient.get<ContractorContract[]>(`/projects/${projectId}/contracts`);
    return res.data;
  },

  createContract: async (
    projectId: string,
    payload: {
      contract_number: string;
      contractor_name: string;
      contractor_tin: string;
      contractor_phone: string;
      scope_of_work: string;
      total_contract_value: string;
      retention_pct?: string;
      signed_date: string;
      phase_id?: string;
    }
  ): Promise<ContractorContract> => {
    const res = await apiClient.post<ContractorContract>(`/projects/${projectId}/contracts`, payload);
    return res.data;
  },

  getMilestones: async (contractId: string): Promise<ProjectMilestone[]> => {
    const res = await apiClient.get<ProjectMilestone[]>(`/projects/contracts/${contractId}/milestones`);
    return res.data;
  },

  createMilestone: async (
    contractId: string,
    payload: {
      milestone_number: number;
      title: string;
      deliverable_description: string;
      gross_amount: string;
    }
  ): Promise<ProjectMilestone> => {
    const res = await apiClient.post<ProjectMilestone>(`/projects/contracts/${contractId}/milestones`, payload);
    return res.data;
  },

  certifyMilestone: async (
    milestoneId: string,
    payload: { engineer_certificate_ref: string; certified_by: string }
  ): Promise<ProjectMilestone> => {
    const res = await apiClient.post<ProjectMilestone>(`/projects/milestones/${milestoneId}/certify`, payload);
    return res.data;
  },

  disburseMilestone: async (milestoneId: string, bankAccountId: string): Promise<ProjectMilestone> => {
    const res = await apiClient.post<ProjectMilestone>(`/projects/milestones/${milestoneId}/disburse`, {
      bank_account_id: bankAccountId,
    });
    return res.data;
  },

  getRetentions: async (contractId?: string, status?: string): Promise<ContractorRetention[]> => {
    const res = await apiClient.get<ContractorRetention[]>('/projects/retentions', {
      params: { contract_id: contractId, status },
    });
    return res.data;
  },

  releaseRetention: async (retentionId: string, bankAccountId: string, notes?: string): Promise<ContractorRetention> => {
    const res = await apiClient.post<ContractorRetention>(`/projects/retentions/${retentionId}/release`, {
      bank_account_id: bankAccountId,
      notes,
    });
    return res.data;
  },
};
