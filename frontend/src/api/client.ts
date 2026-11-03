import axios, { AxiosError, AxiosRequestConfig, InternalAxiosRequestConfig } from 'axios';
import { ApiErrorResponse } from '../types';

export const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

type NotificationCallback = (type: 'error' | 'warning' | 'info' | 'success', message: string) => void;
let notifyHandler: NotificationCallback | null = null;

export const setApiNotificationHandler = (handler: NotificationCallback | null) => {
  notifyHandler = handler;
};

// Request Interceptor: Attach JWT Bearer Token
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem('coop_token') || localStorage.getItem('access_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response Interceptor: 401, 403, 409, 422 Handling
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorResponse>) => {
    const status = error.response?.status;
    const data = error.response?.data;

    let errorMessage = 'An unexpected error occurred.';
    let errorCode = '';

    if (data && typeof data.detail === 'object' && !Array.isArray(data.detail)) {
      errorMessage = data.detail.message || errorMessage;
      errorCode = data.detail.error_code || '';
      if (data.detail.field_errors && Object.keys(data.detail.field_errors).length > 0) {
        const fields = Object.entries(data.detail.field_errors)
          .map(([k, v]) => `${k}: ${v.join(', ')}`)
          .join('; ');
        errorMessage = `${errorMessage} (${fields})`;
      }
    } else if (data && typeof data.detail === 'string') {
      errorMessage = data.detail;
    } else if (data && Array.isArray(data.detail)) {
      errorMessage = data.detail.map((d) => (typeof d === 'string' ? d : d.msg)).join(', ');
    }

    // 401 Unauthorized: Session expired or invalid token
    if (status === 401) {
      localStorage.removeItem('coop_token');
      localStorage.removeItem('access_token');
      localStorage.removeItem('coop_user');
      localStorage.removeItem('user');
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }

    // 403 Forbidden: Maker-Checker violation or insufficient role
    if (status === 403) {
      const isMakerChecker =
        errorCode === 'FORBIDDEN' ||
        errorMessage.toLowerCase().includes('maker-checker') ||
        errorMessage.toLowerCase().includes('self-approval') ||
        errorMessage.toLowerCase().includes('segregation of duties');
      const msg = isMakerChecker
        ? `Maker-Checker Violation: ${errorMessage}`
        : `Access Denied: ${errorMessage}`;
      notifyHandler?.('warning', msg);
    }

    // 409 Conflict: Duplicate record or collision
    if (status === 409) {
      notifyHandler?.('error', `Duplicate Record / Conflict: ${errorMessage}`);
    }

    // 422 Unprocessable Entity: Business rule or validation error
    if (status === 422) {
      notifyHandler?.('error', `Validation Error: ${errorMessage}`);
    }

    return Promise.reject(error);
  }
);

// Typed Helper Methods
export async function apiGet<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const res = await apiClient.get<T>(url, config);
  return res.data;
}

export async function apiPost<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const res = await apiClient.post<T>(url, data, config);
  return res.data;
}

export async function apiPut<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const res = await apiClient.put<T>(url, data, config);
  return res.data;
}

export async function apiPatch<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const res = await apiClient.patch<T>(url, data, config);
  return res.data;
}

export async function apiDelete<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const res = await apiClient.delete<T>(url, config);
  return res.data;
}

export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error) && error.response?.data?.detail) {
    const detail = error.response.data.detail;
    if (typeof detail === 'string') return detail;
    if (detail.message) {
      if (detail.field_errors && Object.keys(detail.field_errors).length > 0) {
        const fields = Object.entries(detail.field_errors)
          .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`)
          .join('; ');
        return `${detail.message} (${fields})`;
      }
      return detail.message;
    }
    if (Array.isArray(detail)) {
      return detail.map((d: any) => d.msg || JSON.stringify(d)).join(', ');
    }
  }
  if (error instanceof Error) return error.message;
  return 'An unexpected error occurred.';
}
