declare global {
  interface Window {
    gtag?: (...args: unknown[]) => void;
    dataLayer?: unknown[];
  }
}

const SESSION_KEY = 'investor_lead_session';
const ATTRIBUTION_KEY = 'investor_lead_attribution';

export interface TrackingAttribution {
  utm_source?: string;
  utm_medium?: string;
  utm_campaign?: string;
  utm_content?: string;
  referrer?: string;
  landing_page?: string;
}

function readStoredAttribution(): TrackingAttribution {
  if (typeof window === 'undefined') return {};
  try {
    const raw = sessionStorage.getItem(ATTRIBUTION_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

export function getTrackingAttribution(): TrackingAttribution {
  if (typeof window === 'undefined') return {};
  const stored = readStoredAttribution();
  const params = new URLSearchParams(window.location.search);
  const next: TrackingAttribution = { ...stored };
  for (const key of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content'] as const) {
    const value = params.get(key);
    if (value) next[key] = value;
  }
  if (!next.landing_page) {
    next.landing_page = window.location.pathname || '/';
  }
  if (!next.referrer && typeof document !== 'undefined' && document.referrer) {
    next.referrer = document.referrer;
  }
  try {
    sessionStorage.setItem(ATTRIBUTION_KEY, JSON.stringify(next));
  } catch {
    // Storage can be unavailable (private mode); attribution still works for this event.
  }
  return next;
}

export function getTrackingContext(): TrackingAttribution & { session_id: string; page_path: string } {
  const attribution = getTrackingAttribution();
  return {
    session_id: getLeadSessionId(),
    page_path: typeof window !== 'undefined' ? window.location.pathname : '/',
    ...attribution,
  };
}

const HOISTED_EVENT_KEYS = [
  'property_id',
  'article_id',
  'utility_key',
  'tool_key',
  'tool_id',
  'tool_action',
  'cta_label',
  'cta_location',
  'destination',
  'position',
  'content_slug',
  'source_article',
  'source_service',
  'service_key',
  'short_slug',
  'link_source',
  'form_type',
  'magnet_slug',
];

function sendPublicEvent(
  eventType: string,
  data: Record<string, unknown> = {},
  options: { pagePath?: string } = {},
) {
  if (typeof window === 'undefined') return;
  const context = getTrackingContext();
  const pagePath = options.pagePath || context.page_path;
  const metadata: Record<string, unknown> = {
    landing_page: context.landing_page || pagePath,
    ...data,
  };
  const body: Record<string, unknown> = {
    event_type: eventType,
    session_id: context.session_id,
    page_path: pagePath,
    landing_page: context.landing_page || pagePath,
    metadata,
  };
  for (const key of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'referrer'] as const) {
    if (context[key]) body[key] = context[key];
  }
  for (const key of HOISTED_EVENT_KEYS) {
    const value = data[key];
    if (value !== undefined && value !== null && value !== '') {
      body[key] = value;
    }
  }
  fetch('/api/public/events', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    keepalive: true,
  }).catch(() => undefined);
}

export function getLeadSessionId(): string {
  if (typeof window === 'undefined') return '';
  let id = localStorage.getItem(SESSION_KEY);
  if (!id) {
    id = `sess-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem(SESSION_KEY, id);
  }
  return id;
}

export function getUtmParams(): Record<string, string> {
  if (typeof window === 'undefined') return {};
  const params = new URLSearchParams(window.location.search);
  return {
    utm_source: params.get('utm_source') || '',
    utm_medium: params.get('utm_medium') || '',
    utm_campaign: params.get('utm_campaign') || '',
  };
}

export function inferChannel(): string {
  const utm = getUtmParams();
  if (utm.utm_source.includes('facebook') || utm.utm_medium === 'facebook') return 'facebook';
  if (utm.utm_source.includes('tiktok')) return 'tiktok';
  if (utm.utm_source.includes('google') && utm.utm_medium === 'cpc') return 'google_ads';
  if (utm.utm_source.includes('google')) return 'google';
  const ref = typeof document !== 'undefined' ? document.referrer : '';
  if (ref.includes('facebook') || ref.includes('fb.')) return 'facebook';
  if (ref.includes('tiktok')) return 'tiktok';
  if (ref.includes('google')) return 'google';
  return 'direct';
}

export function trackGa4Event(
  eventName: string,
  params: Record<string, string | number | boolean | undefined> = {}
) {
  const page_path = typeof window !== 'undefined' ? window.location.pathname : '';
  const payload = { page_path, ...params };

  if (typeof window !== 'undefined' && window.gtag) {
    window.gtag('event', eventName, payload);
  }

  // Lead capture already records lead_submit server-side with the full form payload.
  if (eventName === 'generate_lead' || eventName === 'lead_submit') return;

  sendPublicEvent(eventName, params, { pagePath: page_path });
}

export function trackPageView(pagePath?: string) {
  if (typeof window === 'undefined') return;
  const path = pagePath || window.location.pathname || '/';
  sendPublicEvent('page_view', { content_type: 'site' }, { pagePath: path });
}

export function trackCtaClick(
  label: string,
  location: string,
  destination?: string,
  extra: Record<string, string | number | boolean | undefined> = {},
) {
  trackGa4Event('cta_click', {
    cta_label: label,
    cta_location: location,
    destination: destination || '',
    ...extra,
  });
}

export function trackPhoneClick(source = 'floating') {
  trackGa4Event('phone_click', {
    link_source: source,
    cta_label: `Gọi điện (${source})`,
    cta_location: source,
    destination: 'tel',
  });
}

export function trackZaloClick(source = 'floating') {
  trackGa4Event('zalo_click', {
    link_source: source,
    cta_label: `Zalo (${source})`,
    cta_location: source,
    destination: 'zalo',
  });
}

export function trackMessengerClick(source = 'floating') {
  trackGa4Event('messenger_click', {
    link_source: source,
    cta_label: `Messenger (${source})`,
    cta_location: source,
    destination: 'messenger',
  });
}

export function trackMenuClick(input: {
  label: string;
  href: string;
  placement: 'desktop' | 'mobile' | 'footer';
  parent?: string;
}) {
  trackGa4Event('menu_click', {
    menu_label: input.label,
    menu_href: input.href,
    menu_placement: input.placement,
    menu_parent: input.parent,
  });
}

export function trackPostListingClick(source: 'header' | 'mobile' | 'menu') {
  trackGa4Event('post_listing_click', { link_source: source });
}

export function trackToolUse(toolId: string, action: 'view' | 'calculate' | 'share' | 'cta') {
  trackGa4Event('tool_use', { tool_id: toolId, tool_action: action });
}

export function trackPropertyShareOpen(propertyId: string, shortSlug?: string) {
  trackGa4Event('property_share_open', { property_id: propertyId, short_slug: shortSlug });
}

export function trackPropertyShareCopy(propertyId: string, shortSlug?: string) {
  trackGa4Event('property_share_copy', { property_id: propertyId, short_slug: shortSlug });
}

export function trackPropertyShareFacebook(propertyId: string, shortSlug?: string) {
  trackGa4Event('property_share_facebook', { property_id: propertyId, short_slug: shortSlug });
}

export function trackPropertyShareZalo(propertyId: string, shortSlug?: string) {
  trackGa4Event('property_share_zalo', { property_id: propertyId, short_slug: shortSlug });
}

export function trackPropertyShareTiktok(propertyId: string, shortSlug?: string) {
  trackGa4Event('property_share_tiktok', { property_id: propertyId, short_slug: shortSlug });
}

export function trackQrView(shortSlug: string) {
  trackGa4Event('qr_view', { short_slug: shortSlug });
}

export function trackQrDownload(shortSlug: string) {
  trackGa4Event('qr_download', { short_slug: shortSlug });
}

export function storeMagnetAccess(slug: string, token: string) {
  localStorage.setItem(`magnet_access_${slug}`, token);
  localStorage.setItem('magnet_access_token', token);
}

export function getMagnetAccess(slug: string): string | null {
  return localStorage.getItem(`magnet_access_${slug}`) || localStorage.getItem('magnet_access_token');
}

export function clearMagnetAccess(slug?: string) {
  if (slug) localStorage.removeItem(`magnet_access_${slug}`);
  localStorage.removeItem('magnet_access_token');
}

export const POPUP_DISMISS_KEY = 'investor_popup_dismissed_at';
export const EXIT_DISMISS_KEY = 'investor_exit_dismissed_at';

export function wasPopupDismissedRecently(key: string, hours = 24): boolean {
  const raw = localStorage.getItem(key);
  if (!raw) return false;
  const dismissed = Number(raw);
  return Date.now() - dismissed < hours * 60 * 60 * 1000;
}

export function markPopupDismissed(key: string) {
  localStorage.setItem(key, String(Date.now()));
}
