import { apiClient } from './client';

export interface MaintenanceWorkOrder {
  id: string;
  work_order_number: string;
  property_id: string;
  property_name?: string;
  rental_unit_id?: string;
  title: string;
  description: string;
  category: 'PLUMBING' | 'ELECTRICAL' | 'STRUCTURAL' | 'HVAC' | 'PAINTING' | 'CLEANING' | 'OTHER';
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'EMERGENCY';
  status: 'REPORTED' | 'APPROVED' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED';
  estimated_cost: string;
  actual_cost: string;
  contractor_name?: string;
  contractor_phone?: string;
  expense_id?: string;
  created_by: string;
  approved_by?: string;
  completed_at?: string;
  created_at: string;
}

export interface CreateWorkOrderPayload {
  property_id: string;
  rental_unit_id?: string;
  title: string;
  description: string;
  category: 'PLUMBING' | 'ELECTRICAL' | 'STRUCTURAL' | 'HVAC' | 'PAINTING' | 'CLEANING' | 'OTHER';
  priority?: 'LOW' | 'MEDIUM' | 'HIGH' | 'EMERGENCY';
  estimated_cost?: string;
  contractor_name?: string;
  contractor_phone?: string;
}

export interface CompleteWorkOrderPayload {
  actual_cost: string;
  bank_account_id: string;
  notes?: string;
}

export const maintenanceApi = {
  getWorkOrders: async (propertyId?: string, status?: string): Promise<MaintenanceWorkOrder[]> => {
    const res = await apiClient.get<MaintenanceWorkOrder[]>('/maintenance', {
      params: { property_id: propertyId, status },
    });
    return res.data;
  },

  createWorkOrder: async (payload: CreateWorkOrderPayload): Promise<MaintenanceWorkOrder> => {
    const res = await apiClient.post<MaintenanceWorkOrder>('/maintenance', payload);
    return res.data;
  },

  approveWorkOrder: async (orderId: string): Promise<MaintenanceWorkOrder> => {
    const res = await apiClient.post<MaintenanceWorkOrder>(`/maintenance/${orderId}/approve`);
    return res.data;
  },

  completeWorkOrder: async (orderId: string, payload: CompleteWorkOrderPayload): Promise<MaintenanceWorkOrder> => {
    const res = await apiClient.post<MaintenanceWorkOrder>(`/maintenance/${orderId}/complete`, payload);
    return res.data;
  },
};
