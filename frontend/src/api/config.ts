import { apiGet, apiPut } from './client';
import { ConfigHistory, ConfigUpdate, ConfigValue } from '../types';

export const configApi = {
  listConfig: (as_of?: string): Promise<ConfigValue[]> =>
    apiGet<ConfigValue[]>('/config', { params: { as_of } }),

  getConfigKey: (key: string, as_of?: string): Promise<ConfigValue> =>
    apiGet<ConfigValue>(`/config/${key}`, { params: { as_of } }),

  getConfigHistory: (key: string): Promise<ConfigHistory> =>
    apiGet<ConfigHistory>(`/config/${key}/history`),

  updateConfig: (key: string, data: ConfigUpdate): Promise<ConfigValue> =>
    apiPut<ConfigValue>(`/config/${key}`, data),
};
