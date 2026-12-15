import { apiRequest } from '../../../services/api';

export type AnalyticsRow = Record<string, any>;

export type AnalyticsTotals = {
  events: number;
  views: number;
  actions: number;
  leads: number;
  lead_records?: number;
  crm_customers?: number;
  call_clicks: number;
  zalo_clicks: number;
  utility_uses: number;
  contacts: number;
  contact_rate: number;
  lead_rate: number;
  score: number;
  visitors: number;
};

export type AnalyticsOverview = {
  period: { from: string; to: string; site_key: string };
  totals: AnalyticsTotals;
  by_event_type: AnalyticsRow[];
  by_day: AnalyticsRow[];
  by_source: AnalyticsRow[];
  by_channel: AnalyticsRow[];
  by_page: AnalyticsRow[];
  top_properties: AnalyticsRow[];
  top_utilities: AnalyticsRow[];
  top_articles: AnalyticsRow[];
};

export type AnalyticsEffectiveness = {
  period: { from: string; to: string; site_key?: string };
  group_by: string;
  limit: number;
  items: AnalyticsRow[];
};

export type AnalyticsAlert = {
  type: string;
  severity: 'error' | 'warning' | 'info' | string;
  property_id?: string;
  title?: string;
  slug?: string;
  message: string;
  metrics?: AnalyticsRow;
};

export type AnalyticsAlerts = {
  generated_at: string;
  filters: { min_views: number; stale_days: number; days: number };
  counts: {
    high_views_no_contact: number;
    expired_with_traffic: number;
    stale_price: number;
  };
  total: number;
  alerts: AnalyticsAlert[];
};

export type PeriodParams = {
  days?: number | string;
  from?: string;
  to?: string;
};

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : '';
}

export function getAnalyticsOverview(
  params?: PeriodParams & { site_key?: string },
): Promise<AnalyticsOverview> {
  return apiRequest<AnalyticsOverview>(
    `/api/analytics/overview${buildQuery({
      days: params?.days,
      from: params?.from,
      to: params?.to,
      site_key: params?.site_key,
    })}`,
  );
}

export function getAnalyticsEffectiveness(
  params?: PeriodParams & {
    group_by?: string;
    entity_type?: string;
    limit?: number | string;
    channel?: string;
    site_key?: string;
  },
): Promise<AnalyticsEffectiveness> {
  return apiRequest<AnalyticsEffectiveness>(
    `/api/analytics/effectiveness${buildQuery({
      group_by: params?.group_by,
      entity_type: params?.entity_type,
      days: params?.days,
      from: params?.from,
      to: params?.to,
      limit: params?.limit,
      channel: params?.channel,
      site_key: params?.site_key,
    })}`,
  );
}

export function getAnalyticsAlerts(
  params?: { min_views?: number | string; stale_days?: number | string; days?: number | string; limit?: number | string },
): Promise<AnalyticsAlerts> {
  return apiRequest<AnalyticsAlerts>(
    `/api/analytics/alerts${buildQuery({
      min_views: params?.min_views,
      stale_days: params?.stale_days,
      days: params?.days,
      limit: params?.limit,
    })}`,
  );
}
