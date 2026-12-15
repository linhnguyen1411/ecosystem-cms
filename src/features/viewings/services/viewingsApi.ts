import { apiRequest } from '../../../services/api';

export type ViewingStatus = 'scheduled' | 'done' | 'cancelled' | 'no_show';

export type ViewingRecord = {
  id: string;
  customer_id?: string | null;
  lead_id?: string | null;
  property_id?: string | null;
  sale_id?: string | null;
  scheduled_at?: string | null;
  status: ViewingStatus | string;
  result_note?: string | null;
  created_by?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export type ViewingQuery = {
  status?: string;
  upcoming?: boolean;
  property_id?: string;
  customer_id?: string;
  lead_id?: string;
  sale_id?: string;
};

export type CreateViewingPayload = {
  property_id: string;
  customer_id?: string;
  lead_id?: string;
  scheduled_at: string;
  status?: ViewingStatus;
  result_note?: string;
  sale_id?: string;
};

export type UpdateViewingPayload = {
  scheduled_at?: string;
  status?: ViewingStatus;
  result_note?: string;
  sale_id?: string;
};

export function listViewings(params?: ViewingQuery): Promise<ViewingRecord[]> {
  const query = new URLSearchParams();
  if (params?.status && params.status !== 'all') query.set('status', params.status);
  if (params?.upcoming) query.set('upcoming', '1');
  if (params?.property_id) query.set('property_id', params.property_id);
  if (params?.customer_id) query.set('customer_id', params.customer_id);
  if (params?.lead_id) query.set('lead_id', params.lead_id);
  if (params?.sale_id) query.set('sale_id', params.sale_id);
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<ViewingRecord[]>(`/api/viewings${suffix}`);
}

export function createViewing(payload: CreateViewingPayload): Promise<ViewingRecord> {
  return apiRequest<ViewingRecord>('/api/viewings', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateViewing(
  viewingId: string,
  payload: UpdateViewingPayload,
): Promise<ViewingRecord> {
  return apiRequest<ViewingRecord>(`/api/viewings/${encodeURIComponent(viewingId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteViewing(viewingId: string): Promise<null> {
  return apiRequest<null>(`/api/viewings/${encodeURIComponent(viewingId)}`, {
    method: 'DELETE',
  });
}
