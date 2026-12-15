import { apiRequest } from '../../../services/api';

export type UtilityInputMeta = {
  name: string;
  label: string;
  type: string;
  required?: boolean;
};

export type UtilityTool = {
  key: string;
  slug: string;
  name: string;
  description: string;
  formula_version: string;
  assumptions: Record<string, unknown>;
  status: string;
  updated_at?: string | null;
  inputs: UtilityInputMeta[];
};

export type UtilityUpdatePayload = {
  name?: string;
  description?: string;
  formula_version?: string;
  status?: 'active' | 'inactive';
  assumptions?: Record<string, unknown>;
};

export function listAdminUtilities(): Promise<UtilityTool[]> {
  return apiRequest<UtilityTool[]>('/api/utilities');
}

export function updateUtilityTool(
  toolKey: string,
  payload: UtilityUpdatePayload,
): Promise<UtilityTool> {
  return apiRequest<UtilityTool>(`/api/utilities/${encodeURIComponent(toolKey)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}
