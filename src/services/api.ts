import {
  AppSettings,
  AuthUser,
  AutomationTask,
  Customer,
  ChatHistoryRecord,
  GeneratedContentRecord,
  InboxMessage,
  MarketingChannel,
  Post,
  PublicChatGuest,
  Property,
  User
} from '../types';
import {
  CACHE_TTL_MS,
  cacheGetOrSet,
  cacheInvalidate,
  cacheClear,
  invalidateAfterLeadPromote,
  invalidateCrmModule,
} from './queryCache';
import { DEFAULT_SETTINGS } from '../config/defaults';

export { invalidateAfterLeadPromote, invalidateCrmModule, cacheInvalidate, cacheClear };

type ApiStatus = 'success' | 'error';

interface ApiResponse<T> {
  status: ApiStatus;
  data: T;
  message?: string;
}

const AUTH_TOKEN_KEY = 'real_estate_ai_auth_token';

export interface AuthSession {
  token: string;
  user: AuthUser;
}

export function getAuthToken() {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

function notifyAuthTokenChange() {
  window.dispatchEvent(new Event('real-estate-auth-change'));
}

export function setAuthToken(token: string) {
  localStorage.setItem(AUTH_TOKEN_KEY, token);
  notifyAuthTokenChange();
}

export function clearAuthToken() {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  notifyAuthTokenChange();
}

export interface DashboardTrafficItem {
  id: string;
  title: string;
  views: number;
  lastViewAt?: string;
  platform?: string;
  url?: string;
}

export interface ExecutiveKpiCard {
  id: string;
  title: string;
  bigNumber: string;
  trend: string | null;
  trendDirection: 'up' | 'down' | 'flat' | null;
  miniStatus: string[];
  href: string;
}

export interface SnapshotMetric {
  id: string;
  title: string;
  value: string;
  valueNumeric: number | null;
  trendVsYesterday: string | null;
  trendVs7d: string | null;
  trendDirection: 'up' | 'down' | 'flat' | null;
  href: string;
  hasData: boolean;
}

export interface HeroBlock {
  aiStatus: 'Working' | 'Attention' | 'Degraded' | 'Offline';
  aiStatusLabel: string;
  businessHealth: number | null;
  todayGoal: { label: string; current: number; target: number } | null;
  expectedRevenueTy: number | null;
  currentCampaign: string | null;
  confidence: number | null;
}

export interface RecommendationAction {
  id: string;
  action: string;
  detail: string;
  href: string;
}

export interface AttentionItem {
  severity: 'critical' | 'warning' | 'info';
  text: string;
  href: string;
}

export interface QuickAction {
  label: string;
  href: string;
}

/** H0.5.2 — Executive Command Center for main CMS Dashboard */
export interface DashboardData {
  version: 'h052_executive_command' | 'h051_executive_kpis';
  generatedAt: string;
  summary?: string;
  hero?: HeroBlock;
  snapshot?: SnapshotMetric[];
  insights?: string[];
  recommendations?: RecommendationAction[];
  attention?: AttentionItem[];
  quickActions?: QuickAction[];
  kpis: ExecutiveKpiCard[];
}

export interface InitialAppData {
  dashboard: DashboardData;
  customers: Customer[];
  properties: Property[];
  posts: Post[];
  inbox: InboxMessage[];
  automations: AutomationTask[];
  settings: AppSettings;
  channels: MarketingChannel[];
}

async function parseJsonResponse(response: Response) {
  const text = await response.text();
  if (!text.trim()) {
    return {
      status: 'error' as const,
      message: `Server trả về rỗng (${response.status}).`
    };
  }
  try {
    return JSON.parse(text);
  } catch {
    return {
      status: 'error' as const,
      message: response.ok
        ? 'Phản hồi server không đúng định dạng JSON.'
        : `Server trả lỗi ${response.status}.`
    };
  }
}

type MustChangePasswordListener = () => void;
const mustChangePasswordListeners = new Set<MustChangePasswordListener>();

export function onMustChangePassword(listener: MustChangePasswordListener): () => void {
  mustChangePasswordListeners.add(listener);
  return () => {
    mustChangePasswordListeners.delete(listener);
  };
}

export function triggerMustChangePassword(): void {
  for (const listener of mustChangePasswordListeners) {
    try {
      listener();
    } catch {
      // ignore
    }
  }
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAuthToken();
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init?.headers
    }
  });

  const json = (await parseJsonResponse(response)) as ApiResponse<T> & { code?: string };

  if (response.status === 403 && json?.code === 'MUST_CHANGE_PASSWORD') {
    triggerMustChangePassword();
    const err = new Error(json.message || 'Bạn phải đổi mật khẩu trước khi tiếp tục.');
    (err as any).code = 'MUST_CHANGE_PASSWORD';
    throw err;
  }

  if (!response.ok || json.status !== 'success') {
    const err = new Error(json.message || `API request failed: ${response.status} ${response.statusText}`);
    (err as any).code = json?.code;
    (err as any).status = response.status;
    (err as any).payload = json?.data;
    throw err;
  }

  return json.data;
}

export async function login(email: string, password: string, portal?: 'admin' | 'member'): Promise<AuthSession> {
  const session = await apiRequest<AuthSession>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password, portal })
  });
  setAuthToken(session.token);
  return session;
}

export async function register(payload: {
  name: string;
  email: string;
  password: string;
  phone?: string;
  referralCode?: string;
}): Promise<AuthSession> {
  const session = await apiRequest<AuthSession>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  if (session?.token) {
    setAuthToken(session.token);
  }
  return session;
}

export async function requestPasswordReset(email: string): Promise<{ reset_url?: string } | undefined> {
  return apiRequest<{ reset_url?: string } | undefined>('/api/auth/forgot-password', {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export async function resetPassword(token: string, password: string): Promise<void> {
  await apiRequest('/api/auth/reset-password', {
    method: 'POST',
    body: JSON.stringify({ token, password }),
  });
}

export function logout() {
  clearAuthToken();
}

export function getCurrentUser() {
  return apiRequest<AuthUser>('/api/auth/me');
}

export function updateProfile(payload: {
  name?: string;
  email?: string;
  phone?: string;
  bio?: string;
  avatar_url?: string;
  image?: string;
  public_slug?: string;
  show_public_profile?: boolean;
  current_password?: string;
  new_password?: string;
  referred_by?: string;
  referral_code_to_join?: string;
}) {
  return apiRequest<AuthUser>('/api/auth/profile', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function uploadProfileAvatar(imageDataUrl: string) {
  const user = await updateProfile({ image: imageDataUrl });
  return { url: user.avatar_url || '', user };
}

export interface UserTeamSummary {
  id: string;
  referralCode: string;
  leadName: string;
  leadEmail?: string;
  isPlatformRoot: boolean;
  role: 'lead' | 'member';
  status: 'approved' | 'pending' | 'suspended';
  joinedAt?: string;
}

export interface UserTeamInfo {
  inTeam: boolean;
  membership: {
    status: 'approved' | 'pending' | 'suspended';
    joinedAt: string;
    role?: string;
  } | null;
  team: {
    id: string;
    referralCode: string;
    leadName: string;
    leadEmail: string;
    isPlatformRoot: boolean;
  } | null;
  teams?: UserTeamSummary[];
  isTeamLead: boolean;
  ledTeam: {
    id: string;
    referralCode: string;
  } | null;
  myReferralCode?: string;
  referredBy?: string | null;
  canJoinTeam: boolean;
}

export function getMyTeam() {
  return apiRequest<UserTeamInfo>('/api/auth/my-team');
}

export function joinTeam(referralCode: string) {
  return apiRequest<{ team: any; status: string; user: AuthUser; message?: string }>('/api/auth/join-team', {
    method: 'POST',
    body: JSON.stringify({ referralCode }),
  });
}

export interface UserLicenseInfo {
  hasKey: boolean;
  licenseKeyId?: string;
  licenseKey?: string;
  status?: string;
  plan?: string;
  features?: string[];
  expiresAt?: string;
  maxDevices?: number;
  activeDevices?: number;
  devices?: Array<{
    deviceId: string;
    deviceName?: string;
    lastHeartbeatAt?: string;
  }>;
  downloadUrl?: string;
  securityNotice?: string;
  expired?: boolean;
  hasExistingKey?: boolean;
}

export function getMyLicense() {
  return apiRequest<UserLicenseInfo>('/api/license/my-license');
}

export function requestFreeLicenseKey() {
  return apiRequest<UserLicenseInfo>('/api/license/request-pem', {
    method: 'POST',
  });
}

export function upgradeSubscriptionPlan(plan: 'pro' | 'enterprise', periodDays = 30) {
  return apiRequest<{
    plan: string;
    expiresAt: string;
    features: string[];
    licenseKey: string;
    maxDevices: number;
  }>('/api/license/upgrade-plan', {
    method: 'POST',
    body: JSON.stringify({ plan, periodDays }),
  });
}

export interface NavigationCounts {
  crm: number;
  properties: number;
  posts: number;
  pendingInbox: number;
  leadIntelligence: number;
  investorLeads: number;
  externalInventory: number;
  notifications: number;
  jobs: number;
  sources: number;
  /** Public website guest conversations (count only). */
  websiteChat: number;
  /** Distinct chat history sessions in scope (count only). */
  chatHistory: number;
}

export interface ListPagination {
  page: number;
  limit: number;
  total: number;
  totalPages: number;
}

export interface PaginatedList<T> {
  items: T[];
  pagination: ListPagination;
}

export type ListQueryParams = {
  page?: number;
  limit?: number;
  search?: string;
  status?: string;
  sort?: string;
  type?: string;
  transactionType?: string;
  /** Projection preset understood by list endpoints (e.g. "assignment"). */
  view?: string;
  /** Inventory cart scope: personal | team | all-teams. */
  cart?: 'personal' | 'team' | 'all-teams';
  /** Team id used together with cart=team. */
  teamId?: string;
};

function toQueryString(params?: ListQueryParams) {
  if (!params) return '';
  const searchParams = new URLSearchParams();
  if (params.page) searchParams.set('page', String(params.page));
  if (params.limit) searchParams.set('limit', String(params.limit));
  if (params.search) searchParams.set('search', params.search);
  if (params.status) searchParams.set('status', params.status);
  if (params.sort) searchParams.set('sort', params.sort);
  if (params.type) searchParams.set('type', params.type);
  if (params.transactionType) searchParams.set('transactionType', params.transactionType);
  if (params.view) searchParams.set('view', params.view);
  if (params.cart) searchParams.set('cart', params.cart);
  if (params.teamId) searchParams.set('teamId', params.teamId);
  const qs = searchParams.toString();
  return qs ? `?${qs}` : '';
}

async function fetchList<T>(path: string, params?: ListQueryParams): Promise<PaginatedList<T> | T[]> {
  return apiRequest<PaginatedList<T> | T[]>(`${path}${toQueryString(params)}`);
}

export function asPaginatedList<T>(data: PaginatedList<T> | T[], fallbackLimit = 50): PaginatedList<T> {
  if (Array.isArray(data)) {
    return {
      items: data,
      pagination: {
        page: 1,
        limit: fallbackLimit,
        total: data.length,
        totalPages: Math.max(1, Math.ceil(data.length / fallbackLimit) || 1),
      },
    };
  }
  return data;
}

/** Lightweight F5 bootstrap: dashboard metrics + nav badges + settings. No entity lists. */
export async function getBootstrapData(): Promise<{
  dashboard: DashboardData;
  navigationCounts: NavigationCounts;
  settings: AppSettings;
}> {
  const [dashboard, navigationCounts, settings] = await Promise.all([
    cacheGetOrSet('dashboard', CACHE_TTL_MS.dashboard, () => apiRequest<DashboardData>('/api/dashboard')),
    cacheGetOrSet('navigation-counts', CACHE_TTL_MS.navigationCounts, () =>
      apiRequest<NavigationCounts>('/api/navigation-counts'),
    ),
    cacheGetOrSet('settings', CACHE_TTL_MS.settings, () =>
      apiRequest<AppSettings>('/api/settings').catch(() => DEFAULT_SETTINGS)
    ),
  ]);
  return { dashboard, navigationCounts, settings: settings || DEFAULT_SETTINGS };
}

export function getDashboard() {
  return cacheGetOrSet('dashboard', CACHE_TTL_MS.dashboard, () => apiRequest<DashboardData>('/api/dashboard'));
}

export function getNavigationCounts(force = false) {
  if (force) cacheInvalidate('navigation-counts');
  return cacheGetOrSet('navigation-counts', CACHE_TTL_MS.navigationCounts, () =>
    apiRequest<NavigationCounts>('/api/navigation-counts'),
  );
}

export function getSettings() {
  return cacheGetOrSet('settings', CACHE_TTL_MS.settings, () =>
    apiRequest<AppSettings>('/api/settings').catch(() => DEFAULT_SETTINGS)
  );
}

export function getChannels() {
  return cacheGetOrSet('channels', CACHE_TTL_MS.channels, () => apiRequest<MarketingChannel[]>('/api/channels'));
}

export function getAutomations() {
  return cacheGetOrSet('automations', CACHE_TTL_MS.automations, () =>
    apiRequest<AutomationTask[]>('/api/automations'),
  );
}

export async function listCustomers(params?: ListQueryParams) {
  const key = `crm:customers:${toQueryString(params)}`;
  return cacheGetOrSet(key, CACHE_TTL_MS.crm, async () =>
    asPaginatedList(await fetchList<Customer>('/api/customers', params)),
  );
}

export async function listProperties(params?: ListQueryParams) {
  const key = `properties:${toQueryString(params)}`;
  return cacheGetOrSet(key, CACHE_TTL_MS.properties, async () =>
    asPaginatedList(await fetchList<Property>('/api/properties', params)),
  );
}

export interface AssignmentItem {
  id: string;
  title?: string;
  name?: string;
  company_id?: string;
  assigned_member_ids?: string[];
}

/** Danh sách rút gọn cho màn phân quyền — không kèm nội dung/ảnh. */
export async function listPropertyAssignments(params?: ListQueryParams) {
  const withView = { ...params, view: 'assignment' };
  const key = `properties:${toQueryString(withView)}`;
  return cacheGetOrSet(key, CACHE_TTL_MS.properties, async () =>
    asPaginatedList(await fetchList<AssignmentItem>('/api/properties', withView)),
  );
}

export async function listCustomerAssignments(params?: ListQueryParams) {
  const withView = { ...params, view: 'assignment' };
  const key = `crm:customers:${toQueryString(withView)}`;
  return cacheGetOrSet(key, CACHE_TTL_MS.crm, async () =>
    asPaginatedList(await fetchList<AssignmentItem>('/api/customers', withView)),
  );
}

export interface ProjectStatItem {
  name: string;
  count: number;
}

export function getProjectStats() {
  return cacheGetOrSet('properties:project-stats', CACHE_TTL_MS.properties, () =>
    apiRequest<{ visibleTotal: number; projects: ProjectStatItem[] }>('/api/properties/project-stats'),
  );
}

export async function listPosts(params?: ListQueryParams) {
  const key = `posts:${toQueryString(params)}`;
  return asPaginatedList(await fetchList<Post>('/api/posts', params));
}

export async function listInbox(params?: ListQueryParams) {
  const key = `inbox:${toQueryString(params)}`;
  return asPaginatedList(await fetchList<InboxMessage>('/api/inbox', params));
}

/** @deprecated Prefer getBootstrapData + on-demand list* module loaders. */
export async function getInitialAppData(): Promise<InitialAppData> {
  const bootstrap = await getBootstrapData();
  return {
    dashboard: bootstrap.dashboard,
    customers: [],
    properties: [],
    posts: [],
    inbox: [],
    automations: [],
    settings: bootstrap.settings,
    channels: [],
  };
}

/** Poll dashboard metrics only — do not re-download property lists. */
export async function refreshTrafficData() {
  cacheInvalidate('dashboard');
  const [dashboard, settings] = await Promise.all([
    getDashboard(),
    getSettings(),
  ]);
  return { dashboard, settings, properties: [] as Property[] };
}

export function analyzeCustomer(customerId: string) {
  return apiRequest<Customer>('/api/ai/analyze-customer', {
    method: 'POST',
    body: JSON.stringify({ customerId })
  });
}

export function generatePropertyMarketing(propertyId: string, tone: string) {
  return apiRequest<Property>('/api/ai/generate-content', {
    method: 'POST',
    body: JSON.stringify({ propertyId, tone })
  });
}

export function generateInboxReply(messageId: string) {
  return apiRequest<InboxMessage>('/api/ai/generate-reply', {
    method: 'POST',
    body: JSON.stringify({ messageId })
  });
}

export function sendInboxReply(messageId: string, replyText: string) {
  return apiRequest<InboxMessage>(`/api/inbox/${messageId}/reply`, {
    method: 'POST',
    body: JSON.stringify({ replyText })
  });
}

export function createCustomer(customer: Record<string, unknown>) {
  return apiRequest<Customer>('/api/customers', {
    method: 'POST',
    body: JSON.stringify(customer)
  });
}

export function updateCustomer(customerId: string, customer: Record<string, unknown>) {
  return apiRequest<Customer>(`/api/customers/${customerId}`, {
    method: 'PUT',
    body: JSON.stringify(customer)
  });
}

export function deleteCustomer(customerId: string) {
  return apiRequest<null>(`/api/customers/${customerId}`, {
    method: 'DELETE',
  });
}

export function createProperty(property: Record<string, unknown>) {
  return apiRequest<Property>('/api/properties', {
    method: 'POST',
    body: JSON.stringify(property)
  });
}

export function getProperty(propertyId: string) {
  return apiRequest<Property>(`/api/properties/${propertyId}`);
}

export function updateProperty(propertyId: string, property: Record<string, unknown>) {
  return apiRequest<Property>(`/api/properties/${propertyId}`, {
    method: 'PUT',
    body: JSON.stringify(property)
  });
}

export function deleteProperty(propertyId: string, options?: { hard?: boolean }) {
  const suffix = options?.hard ? '?hard=1' : '';
  return apiRequest<Property>(`/api/properties/${propertyId}${suffix}`, {
    method: 'DELETE'
  });
}

export function renewProperty(propertyId: string, reason?: string) {
  return apiRequest<Property>(`/api/properties/${encodeURIComponent(propertyId)}/renew`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {})
  });
}

export interface PropertyPreviewData {
  preview: Partial<Property> & {
    gallery_images?: string[];
    selling_points?: string[];
    description?: string;
    rich_description?: string;
  };
  preview_mode: boolean;
  property_id: string;
  status: string;
  sale_status: string;
  is_public: boolean;
  has_pending_edits: boolean;
  rejection_reason?: string | null;
  public_url: string;
  hotline: string;
}

export function getPropertyPreview(propertyId: string) {
  return apiRequest<PropertyPreviewData>(`/api/properties/${encodeURIComponent(propertyId)}/preview`);
}

export interface PropertyShareTemplate {
  id: string;
  channel: 'fanpage' | 'group' | string;
  label: string;
  content: string;
  status: 'pending_approval' | 'approved' | 'rejected' | string;
  requires_human_approval: boolean;
  auto_publish: boolean;
  generated_at?: string | null;
  generated_by?: string | null;
  reviewed_at?: string | null;
  reviewed_by?: string | null;
  rejection_reason?: string | null;
  history?: Array<{ action: string; actor_id?: string; at?: string | null; reason?: string | null }>;
}

export interface PropertyShareTemplatesData {
  property_id: string;
  templates: PropertyShareTemplate[];
  requires_human_approval: boolean;
  auto_publish: boolean;
}

export interface PropertyShareTemplateReviewData extends PropertyShareTemplatesData {
  template: PropertyShareTemplate;
  posted: boolean;
}

export function getPropertyShareTemplates(propertyId: string) {
  return apiRequest<PropertyShareTemplatesData>(
    `/api/properties/${encodeURIComponent(propertyId)}/share-templates`
  );
}

export function generatePropertyShareTemplates(propertyId: string) {
  return apiRequest<PropertyShareTemplatesData>(
    `/api/properties/${encodeURIComponent(propertyId)}/share-templates/generate`,
    { method: 'POST', body: JSON.stringify({}) }
  );
}

export function reviewPropertyShareTemplate(
  propertyId: string,
  templateId: string,
  action: 'approve' | 'reject',
  reason?: string
) {
  return apiRequest<PropertyShareTemplateReviewData>(
    `/api/properties/${encodeURIComponent(propertyId)}/share-templates/${encodeURIComponent(templateId)}/${action}`,
    {
      method: 'POST',
      body: action === 'reject' ? JSON.stringify({ reason: reason || '' }) : undefined,
    }
  );
}

export interface DedupeMemberSummary {
  id: string;
  title: string;
  type?: string;
  transaction_type?: string;
  location?: string;
  project_name?: string;
  block?: string;
  lot?: string;
  area?: number;
  price?: number;
  direction?: string;
  bedrooms?: number;
  bathrooms?: number;
  floors?: number;
  legal_status?: string;
  images?: string | string[];
  gallery_images?: string[];
  contact_phone?: string;
  phone_hash?: string;
  image_hashes?: string[];
  map_latitude?: number;
  map_longitude?: number;
  created_at?: string;
  updated_at?: string;
  seller_name: string;
  seller_id?: string;
  completeness: number;
  completenessFactors: string[];
  price_history?: Property['price_history'];
  status_history?: Property['status_history'];
  dedupe?: Property['dedupe'];
  sale_status: NonNullable<Property['sale_status']>;
}

export interface DedupeCluster {
  id: string;
  maxScore: number;
  confidence: 'confident' | 'suspected';
  recommendedCanonicalId: string;
  members: DedupeMemberSummary[];
  pairs: { firstId: string; secondId: string; score: number; confidence: string }[];
}

export interface DedupeWarningItem {
  score: number;
  confidence: 'confident' | 'suspected';
  evidence: string[];
  conflicts: string[];
  property: DedupeMemberSummary;
}

export interface DedupeSettingsView {
  enabled: boolean;
  warnOnCreate: boolean;
  confidentThreshold: number;
  suspectedThreshold: number;
  leadAttribution: 'origin_sale' | 'canonical_owner' | 'both';
  expiryDays: number;
}

export interface DedupeCandidatesResponse {
  clusters: DedupeCluster[];
  mergedGroups: Array<{
    group_id: string;
    canonical: DedupeMemberSummary | null;
    duplicates: DedupeMemberSummary[];
    pending_redirect: number;
  }>;
  settings: DedupeSettingsView;
  disabled?: boolean;
  summary?: {
    open_clusters: number;
    confident_clusters: number;
    merged_duplicates: number;
    pending_redirect: number;
  };
}

export interface DedupeWeeklyReportView {
  generated_at: string;
  total_listings: number;
  duplicate_listings: number;
  duplicate_rate: number;
  open_clusters: number;
  missing_data: number;
  stale_listings: number;
  by_seller: Array<{ seller: string; total: number; duplicates: number }>;
  by_area: Array<{ area: string; total: number; duplicates: number }>;
  missing_data_listings: Array<{ id: string; title: string; completeness: number }>;
  stale_listing_ids: string[];
}

export function getDedupeCandidates() {
  return apiRequest<DedupeCandidatesResponse>('/api/properties/dedupe/candidates');
}

export function getDedupePair(firstId: string, secondId: string) {
  return apiRequest<{
    first: DedupeMemberSummary;
    second: DedupeMemberSummary;
    score: number;
    breakdown: { total: number; confidence: string; evidence: string[]; conflicts: string[]; points: Record<string, number>; max: Record<string, number> };
  }>(`/api/properties/dedupe/pair/${encodeURIComponent(firstId)}/${encodeURIComponent(secondId)}`);
}

export function checkDedupeDraft(draft: Partial<Property>) {
  return apiRequest<{
    warnings: DedupeWarningItem[];
    classification: 'confident' | 'suspected' | 'different';
    requires_distinct_reason: boolean;
    lead_preview: Record<string, string | undefined>;
    settings: {
      enabled: boolean;
      warn_on_create: boolean;
      confident_threshold: number;
      suspected_threshold: number;
      lead_attribution: DedupeSettingsView['leadAttribution'];
    };
  }>('/api/properties/dedupe/check', {
    method: 'POST',
    body: JSON.stringify({ draft })
  });
}

export function mergeDedupeListings(input: {
  canonicalId: string;
  duplicateIds: string[];
  reason: string;
  approveRedirect?: boolean;
  supplyNotes?: Record<string, string>;
}) {
  return apiRequest<{ canonical: DedupeMemberSummary; duplicates: DedupeMemberSummary[] }>(
    '/api/properties/dedupe/merge',
    { method: 'POST', body: JSON.stringify(input) },
  );
}

export function unmergeDedupeListing(duplicateId: string, reason?: string) {
  return apiRequest<DedupeMemberSummary>('/api/properties/dedupe/unmerge', {
    method: 'POST',
    body: JSON.stringify({ duplicateId, reason }),
  });
}

export function approveDedupeRedirect(duplicateId: string, approved: boolean) {
  return apiRequest<DedupeMemberSummary>('/api/properties/dedupe/approve-redirect', {
    method: 'POST',
    body: JSON.stringify({ duplicateId, approved }),
  });
}

export function getDedupeSettings() {
  return apiRequest<DedupeSettingsView>('/api/properties/dedupe/settings');
}

export function updateDedupeSettings(patch: Partial<DedupeSettingsView>) {
  return apiRequest<DedupeSettingsView>('/api/properties/dedupe/settings', {
    method: 'PUT',
    body: JSON.stringify(patch),
  });
}

export function getDedupeWeeklyReport() {
  return apiRequest<DedupeWeeklyReportView>('/api/properties/dedupe/report');
}

export function updatePost(postId: string, post: Record<string, unknown>) {
  return apiRequest<Post>(`/api/posts/${postId}`, {
    method: 'PUT',
    body: JSON.stringify(post)
  });
}

export type MemberPermissionCollection = 'customers' | 'properties' | 'posts' | 'leads';

export interface BulkMemberPermissionResult {
  updated: number;
  collection: MemberPermissionCollection;
  member_id: string;
  assign: boolean;
  items: AssignmentItem[];
}

export function bulkMemberPermissions(payload: {
  member_id: string;
  collection: MemberPermissionCollection;
  assign: boolean;
  resource_ids?: string[];
}) {
  return apiRequest<BulkMemberPermissionResult>('/api/member-permissions/bulk', {
    method: 'POST',
    body: JSON.stringify({
      member_id: payload.member_id,
      collection: payload.collection,
      assign: payload.assign,
      resource_ids: payload.resource_ids,
    }),
  });
}

export async function fetchPublicSeoKeywords() {
  const response = await fetch('/api/public/seo');
  if (!response.ok) return [] as string[];
  const json = await parseJsonResponse(response);
  return Array.isArray(json.data?.keywords) ? json.data.keywords as string[] : [];
}

export function toggleAutomation(id: string) {
  return apiRequest<AutomationTask>(`/api/automations/${id}/toggle`, {
    method: 'POST'
  });
}

export function runDemoAutomations() {
  return apiRequest<AutomationTask[]>('/api/automations/run-demo', {
    method: 'POST'
  });
}

export function sendAssistantMessage(message: string) {
  return apiRequest<string>('/api/ai/chat', {
    method: 'POST',
    body: JSON.stringify({ message })
  });
}

export function getAIStatus() {
  return apiRequest<Array<{
    provider: 'ollama' | 'openai' | 'gemini';
    ok: boolean;
    model?: string;
    endpoint?: string;
    message: string;
  }>>('/api/ai/status');
}

export function getChatHistory(scope?: 'mine') {
  return apiRequest<ChatHistoryRecord[]>(`/api/chat/history${scope ? `?scope=${scope}` : ''}`);
}

export function getPublicChatGuests() {
  return apiRequest<PublicChatGuest[]>('/api/chat/guests');
}

export function getPublicChatGuestHistory(sessionId: string) {
  return apiRequest<ChatHistoryRecord[]>(`/api/chat/guests/${encodeURIComponent(sessionId)}/history`);
}

export function updatePublicChatGuestAi(sessionId: string, aiEnabled: boolean) {
  return apiRequest<PublicChatGuest>(`/api/chat/guests/${encodeURIComponent(sessionId)}/ai`, {
    method: 'PUT',
    body: JSON.stringify({ ai_enabled: aiEnabled })
  });
}

export function sendPublicChatGuestMessage(sessionId: string, message: string) {
  return apiRequest<ChatHistoryRecord>(`/api/chat/guests/${encodeURIComponent(sessionId)}/messages`, {
    method: 'POST',
    body: JSON.stringify({ message })
  });
}

export function deleteChatSession(sessionUserId: string) {
  return apiRequest<{ sessionUserId: string; deletedMessages: number; guestDeleted: boolean }>(
    `/api/chat/sessions/${encodeURIComponent(sessionUserId)}/delete`,
    { method: 'POST' }
  );
}

export function getGeneratedContents(params?: { channel?: string; status?: string }) {
  const searchParams = new URLSearchParams();
  if (params?.channel) searchParams.set('channel', params.channel);
  if (params?.status) searchParams.set('status', params.status);
  const suffix = searchParams.toString() ? `?${searchParams.toString()}` : '';
  return apiRequest<GeneratedContentRecord[]>(`/api/content/generated${suffix}`);
}

export function verifyContent(contentId: string, verifiedContent: string) {
  return apiRequest<{ id: string; status: 'verified' }>(`/api/content/generated/${contentId}/verify`, {
    method: 'POST',
    body: JSON.stringify({ verifiedContent })
  });
}

export function getUsers() {
  return apiRequest<User[]>('/api/users');
}

export function createUser(user: Record<string, unknown>) {
  return apiRequest<User>('/api/users', {
    method: 'POST',
    body: JSON.stringify(user)
  });
}

export function updateUser(userId: string, user: Record<string, unknown>) {
  return apiRequest<User>(`/api/users/${userId}`, {
    method: 'PUT',
    body: JSON.stringify(user)
  });
}

export function deleteUser(userId: string) {
  return apiRequest<null>(`/api/users/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
  });
}

export function saveSettings(settings: AppSettings) {
  return apiRequest<AppSettings>('/api/settings', {
    method: 'PUT',
    body: JSON.stringify(settings)
  });
}

export interface TeamMemberItem {
  userId: string;
  name: string;
  email: string;
  phone?: string;
  avatarUrl?: string;
  status: 'approved' | 'pending' | 'suspended';
  joinedAt: string;
  approvedBy?: string | null;
  teamId?: string;
  teamReferralCode?: string;
  leadName?: string;
}

export function getTeamMembers(options?: { teamId?: string; all?: boolean }) {
  const params = new URLSearchParams();
  if (options?.teamId) params.set('teamId', options.teamId);
  if (options?.all) params.set('all', 'true');
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiRequest<TeamMemberItem[]>(`/api/team/members${query}`);
}

export function updateTeamMemberStatus(userId: string, status: 'approved' | 'suspended' | 'pending', teamId?: string) {
  return apiRequest<{ status: string; message: string; data: any }>(`/api/team/members/${userId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status, teamId }),
  });
}

export function removeTeamMember(userId: string, teamId?: string) {
  const query = teamId ? `?teamId=${encodeURIComponent(teamId)}` : '';
  return apiRequest<{ status: string; message: string }>(`/api/team/members/${userId}${query}`, {
    method: 'DELETE',
  });
}

export function leaveTeam(teamId: string) {
  return apiRequest<{ status: string; message: string }>('/api/team/leave', {
    method: 'POST',
    body: JSON.stringify({ teamId }),
  });
}

export function ensureOwnTeam() {
  return apiRequest<{ id: string; referralCode: string; pendingCount: number; memberCount: number }>('/api/team/ensure-own', {
    method: 'POST',
  });
}

export interface TeamDirectoryMember {
  userId: string;
  name: string;
  avatarUrl?: string;
  status: 'approved' | 'pending' | 'suspended';
}

export interface TeamDirectoryEntry {
  id: string;
  referralCode: string;
  isPlatformRoot: boolean;
  leadUserId: string;
  leadName: string;
  role: 'lead' | 'member';
  status: 'approved' | 'pending' | 'suspended';
  members: TeamDirectoryMember[];
}

export function getTeamDirectory() {
  return apiRequest<TeamDirectoryEntry[]>('/api/team/directory');
}

export function rotateTeamReferralCode() {
  return apiRequest<{ referralCode: string }>('/api/team/rotate-referral-code', {
    method: 'POST',
  });
}

export interface RbacMatrixRule {
  roleKey: string;
  permissionKey: string;
  scope: 'all' | 'company' | 'team' | 'own' | 'none';
  premiumOnly?: boolean;
}

export function getRbacMatrix() {
  return apiRequest<RbacMatrixRule[]>('/api/rbac/matrix');
}

export function updateRbacMatrix(rule: RbacMatrixRule) {
  return apiRequest<{ message: string }>('/api/rbac/matrix', {
    method: 'PUT',
    body: JSON.stringify(rule),
  });
}

export interface EntitlementItem {
  id: string;
  subjectType: 'user' | 'team';
  subjectId: string;
  plan: string;
  features: string[];
  startsAt: string;
  expiresAt: string;
  source: string;
  grantedBy: string;
}

export function getEntitlements() {
  return apiRequest<EntitlementItem[]>('/api/entitlements');
}

export function createEntitlement(payload: {
  subjectType: 'user' | 'team';
  subjectId: string;
  plan: string;
  features: string[];
  startsAt?: string;
  expiresAt: string;
}) {
  return apiRequest<EntitlementItem>('/api/entitlements', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export interface GrantUserPlanResult {
  entitlement: EntitlementItem;
  licenseKeyCreated: boolean;
}

export function grantUserPlan(payload: {
  subjectId: string;
  plan: 'pro' | 'enterprise';
  expiresAt: string;
}) {
  return apiRequest<GrantUserPlanResult>('/api/entitlements/grant-plan', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteEntitlement(id: string) {
  return apiRequest<{ message: string }>(`/api/entitlements/${id}`, {
    method: 'DELETE',
  });
}

export interface AdminUserOverview {
  user: User;
  publicProfile: {
    enabled: boolean;
    slug: string;
    url: string;
    reason: 'enabled' | 'disabled' | 'inactive';
  };
  wallet: {
    id: string;
    balance: number;
    lockedBalance: number;
    availableBalance: number;
    status: string;
    updatedAt: string;
  } | null;
  activeEntitlement: EntitlementItem | null;
  entitlements: EntitlementItem[];
  licenseKeys: Array<{
    id: string;
    key: string | null;
    status: string;
    maxDevices: number;
    createdAt: string;
    revokedAt: string | null;
    devices: Array<{
      deviceName: string;
      deviceId: string;
      activatedAt: string;
      lastHeartbeatAt: string;
    }>;
  }>;
  transactions: WalletTransactionItem[];
  topUpRequests: TokenTopUpRequestItem[];
  properties: {
    total: number;
    items: Array<{
      id: string;
      title: string;
      type: string;
      transaction_type: string;
      location: string;
      price: number;
      sale_status: string;
      created_at: string;
    }>;
  };
}

export function getAdminUserOverview(userId: string) {
  return apiRequest<AdminUserOverview>(`/api/users/${encodeURIComponent(userId)}/overview`);
}

export interface UserWalletData {
  id: string;
  userId: string;
  balance: number;
  lockedBalance: number;
  availableBalance: number;
  status: string;
  updatedAt: string;
}

export interface WalletTransactionItem {
  id: string;
  walletId: string;
  userId: string;
  amount: number;
  balanceBefore: number;
  balanceAfter: number;
  type: string;
  status: string;
  referenceId: string | null;
  note: string;
  createdBy: string | null;
  createdAt: string;
}

export interface TopUpBankInfo {
  bankBin: string;
  bankName: string;
  accountNumber: string;
  accountName: string;
}

export interface TopUpConfig {
  tokenRateVnd: number;
  minTokens: number;
  maxTokens: number;
  bank: TopUpBankInfo;
  planCosts: Record<string, number>;
}

export interface TokenTopUpPayment {
  code: string;
  tokens: number;
  amountVnd: number;
  qrUrl: string;
  bank: TopUpBankInfo;
  tokenRateVnd: number;
}

export interface TokenTopUpRequestItem {
  id: string;
  code: string;
  userId: string;
  tokens: number;
  amountVnd: number;
  status: 'pending' | 'approved' | 'rejected' | 'cancelled' | string;
  note: string | null;
  reviewedBy: string | null;
  reviewedAt: string | null;
  walletTransactionId: string | null;
  createdAt: string;
  email?: string;
  name?: string;
}

export interface MyWalletResponse {
  wallet: UserWalletData;
  transactions: WalletTransactionItem[];
  planCosts: Record<string, number>;
  topUpConfig?: TopUpConfig;
}

export function getMyWallet() {
  return apiRequest<MyWalletResponse>('/api/wallet/my');
}

export function upgradeLicenseWithTokens(plan: 'pro' | 'enterprise', periodDays = 30) {
  return apiRequest<{
    plan: string;
    cost: number;
    newBalance: number;
    expiresAt: string;
    licenseKey: string;
    features: string[];
  }>('/api/wallet/upgrade-license', {
    method: 'POST',
    body: JSON.stringify({ plan, periodDays }),
  });
}

export function getAdminWallets(search?: string) {
  const query = search ? `?search=${encodeURIComponent(search)}` : '';
  return apiRequest<Array<UserWalletData & { email?: string; name?: string }>>(`/api/admin/wallets${query}`);
}

export function adminDepositTokens(payload: { userId: string; amount: number; note: string }) {
  return apiRequest<{
    wallet: UserWalletData;
    transaction: WalletTransactionItem;
  }>('/api/admin/wallets/deposit', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getAdminUserTransactions(userId: string) {
  return apiRequest<WalletTransactionItem[]>(`/api/admin/wallets/${encodeURIComponent(userId)}/transactions`);
}

export function getMyTopUpRequests() {
  return apiRequest<TokenTopUpRequestItem[]>('/api/wallet/topup-requests');
}

export function createTokenTopUpRequest(tokens: number) {
  return apiRequest<{ request: TokenTopUpRequestItem; payment: TokenTopUpPayment }>(
    '/api/wallet/topup-requests',
    {
      method: 'POST',
      body: JSON.stringify({ tokens }),
    }
  );
}

export function cancelTokenTopUpRequest(requestId: string) {
  return apiRequest<null>(`/api/wallet/topup-requests/${encodeURIComponent(requestId)}/cancel`, {
    method: 'POST',
  });
}

export function getAdminTopUpRequests(status: 'pending' | 'approved' | 'rejected' | 'cancelled' | 'all' = 'pending', search?: string) {
  const params = new URLSearchParams({ status });
  if (search) params.set('search', search);
  return apiRequest<TokenTopUpRequestItem[]>(`/api/admin/wallet/topup-requests?${params.toString()}`);
}

export function approveTokenTopUpRequest(requestId: string, note?: string) {
  return apiRequest<{ request: TokenTopUpRequestItem; wallet: UserWalletData; transaction: WalletTransactionItem }>(
    `/api/admin/wallet/topup-requests/${encodeURIComponent(requestId)}/approve`,
    {
      method: 'POST',
      body: JSON.stringify({ note }),
    }
  );
}

export function rejectTokenTopUpRequest(requestId: string, reason: string) {
  return apiRequest<TokenTopUpRequestItem>(
    `/api/admin/wallet/topup-requests/${encodeURIComponent(requestId)}/reject`,
    {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }
  );
}

