import { apiClient } from './client';

export interface DocumentVaultItem {
  id: string;
  entity_type: string;
  entity_id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  encryption_algorithm: string;
  is_confidential: boolean;
  uploaded_by: string;
  uploaded_at: string;
}

export const vaultApi = {
  register: async () => (await apiClient.get<DocumentVaultItem[]>('/vault/register')).data,
  uploadDocument: async (
    entityType: string,
    entityId: string,
    file: File,
    isConfidential = true
  ): Promise<DocumentVaultItem> => {
    const formData = new FormData();
    formData.append('entity_type', entityType);
    formData.append('entity_id', entityId);
    formData.append('is_confidential', String(isConfidential));
    formData.append('file', file);

    const res = await apiClient.post<DocumentVaultItem>('/vault/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return res.data;
  },

  getMetadata: async (docId: string): Promise<DocumentVaultItem> => {
    const res = await apiClient.get<DocumentVaultItem>(`/vault/${docId}`);
    return res.data;
  },

  downloadDocument: async (docId: string, filename?: string): Promise<Blob> => {
    const res = await apiClient.get<Blob>(`/vault/${docId}/download`, {
      responseType: 'blob',
    });
    const blob = res.data;
    if (filename && typeof window !== 'undefined') {
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    }
    return blob;
  },

  listEntityDocuments: async (entityType: string, entityId: string): Promise<DocumentVaultItem[]> => {
    const res = await apiClient.get<DocumentVaultItem[]>(`/vault/entity/${entityType}/${entityId}`);
    return res.data;
  },
};
