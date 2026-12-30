import { apiGet, apiPost } from './client';
import {
  ChangePasswordRequest,
  LoginRequest,
  LoginResponse,
  MessageResponse,
  UserResponse,
} from '../types';

export const authApi = {
  login: (credentials: LoginRequest): Promise<LoginResponse> =>
    apiPost<LoginResponse>('/auth/login', credentials),

  logout: () => apiPost<MessageResponse>('/auth/logout'),

  getMe: (): Promise<UserResponse> =>
    apiGet<UserResponse>('/auth/me'),

  changePassword: (data: ChangePasswordRequest): Promise<MessageResponse> =>
    apiPost<MessageResponse>('/auth/change-password', data),
};
