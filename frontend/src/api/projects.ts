import { apiGet, apiPost, apiPatch } from './client';
import {
  PaginatedResult,
  ProjectCreate,
  ProjectResponse,
  ProjectUpdate,
} from '../types';

export const projectsApi = {
  listProjects: (params?: {
    page?: number;
    per_page?: number;
    status?: string;
  }): Promise<PaginatedResult<ProjectResponse>> =>
    apiGet<PaginatedResult<ProjectResponse>>('/projects', { params }),

  getProject: (id: string): Promise<ProjectResponse> =>
    apiGet<ProjectResponse>(`/projects/${id}`),

  createProject: (data: ProjectCreate): Promise<ProjectResponse> =>
    apiPost<ProjectResponse>('/projects', data),

  updateProject: (id: string, data: ProjectUpdate): Promise<ProjectResponse> =>
    apiPatch<ProjectResponse>(`/projects/${id}`, data),
};
