import { apiGet, apiPost, apiPatch } from './client';
import {
  PaginatedResult,
  UserCreate,
  UserResponse,
  UserUpdate,
} from '../types';

export const usersApi = {
  listUsers: (params?: {
    page?: number;
    per_page?: number;
  }): Promise<PaginatedResult<UserResponse>> =>
    apiGet<PaginatedResult<UserResponse>>('/users', { params }),

  getUser: (id: string): Promise<UserResponse> =>
    apiGet<UserResponse>(`/users/${id}`),

  createUser: (data: UserCreate): Promise<UserResponse> =>
    apiPost<UserResponse>('/users', data),

  updateUser: (id: string, data: UserUpdate): Promise<UserResponse> =>
    apiPatch<UserResponse>(`/users/${id}`, data),

  deactivateUser: (id: string): Promise<UserResponse> =>
    apiPost<UserResponse>(`/users/${id}/deactivate`),
};
