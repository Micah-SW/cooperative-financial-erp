import { apiGet, apiPost } from './client';
import {
  PaginatedResult,
  PropertyCreate,
  PropertyResponse,
  RentalIncomeCreate,
  RentalIncomeResponse,
  RentalUnitCreate,
  RentalUnitResponse,
} from '../types';

export const propertiesApi = {
  listProperties: (params?: {
    page?: number;
    per_page?: number;
    project_id?: string;
  }): Promise<PaginatedResult<PropertyResponse>> =>
    apiGet<PaginatedResult<PropertyResponse>>('/properties', { params }),

  getProperty: (id: string): Promise<PropertyResponse> =>
    apiGet<PropertyResponse>(`/properties/${id}`),

  createProperty: (data: PropertyCreate): Promise<PropertyResponse> =>
    apiPost<PropertyResponse>('/properties', data),

  listUnits: (propertyId: string): Promise<RentalUnitResponse[]> =>
    apiGet<RentalUnitResponse[]>(`/properties/${propertyId}/units`),

  createUnit: (
    propertyId: string,
    data: RentalUnitCreate
  ): Promise<RentalUnitResponse> =>
    apiPost<RentalUnitResponse>(`/properties/${propertyId}/units`, data),

  recordRentalIncome: (data: RentalIncomeCreate): Promise<RentalIncomeResponse> =>
    apiPost<RentalIncomeResponse>('/properties/rental-income', data),
};
