import { apiRequest } from '../../../services/api';

export type SiteProduct = {
  id: string;
  key: string;
  name: string;
  domain: string;
  kind: string;
  status: string;
  config: Record<string, unknown>;
  path: string;
  features: Record<string, boolean>;
  created_at?: string | null;
  updated_at?: string | null;
};

export type SiteProductPayload = {
  key?: string;
  name: string;
  domain: string;
  kind: string;
  status: string;
  config: Record<string, unknown>;
};

export function listSiteProducts(): Promise<SiteProduct[]> {
  return apiRequest<SiteProduct[]>('/api/site-products');
}

export function createSiteProduct(payload: SiteProductPayload): Promise<SiteProduct> {
  return apiRequest<SiteProduct>('/api/site-products', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateSiteProduct(
  id: string,
  payload: Partial<SiteProductPayload>,
): Promise<SiteProduct> {
  return apiRequest<SiteProduct>(`/api/site-products/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function listCmsModules(): Promise<{
  env: string;
  modules: Array<{ key: string; name: string; status: string; schema: string; features: string[] }>;
}> {
  return apiRequest('/api/modules');
}
