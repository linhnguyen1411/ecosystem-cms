import { apiRequest } from '../../../services/api';

export type AppNotification = {
  id: string;
  user_id?: string;
  type?: string;
  title: string;
  body?: string | null;
  link?: string | null;
  data?: Record<string, unknown>;
  read_at?: string | null;
  is_read?: boolean;
  created_at?: string | null;
};

export function listNotifications(params?: { unread?: boolean; limit?: number }): Promise<AppNotification[]> {
  const query = new URLSearchParams();
  if (params?.unread) query.set('unread', '1');
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<AppNotification[]>(`/api/notifications${suffix}`);
}

export function markNotificationRead(notificationId: string): Promise<AppNotification> {
  return apiRequest<AppNotification>(
    `/api/notifications/${encodeURIComponent(notificationId)}/read`,
    { method: 'POST' },
  );
}

export function markAllNotificationsRead(): Promise<{ updated: number }> {
  return apiRequest<{ updated: number }>('/api/notifications/read-all', { method: 'POST' });
}
