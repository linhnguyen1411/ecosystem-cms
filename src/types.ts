export type UserRole = 'owner' | 'super_admin' | 'company' | 'member';
export type AgentTier = 'legendary' | 'diamond' | 'gold' | 'silver' | 'bronze' | 'normal';
export type AccountTier = 'admin' | 'vip' | 'normal';

export interface Company {
  id: string;
  name: string;
  status: 'active' | 'inactive';
  created_at: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
  password?: string;
  password_hash?: string;
  must_change_password?: boolean;
  token_version?: number;
  version?: number;
  role: UserRole;
  company_id?: string;
  phone?: string;
  avatar_url?: string;
  bio?: string;
  agent_tier?: AgentTier;
  account_tier?: AccountTier;
  public_slug?: string;
  show_public_profile?: boolean;
  status: 'active' | 'inactive';
  referral_code?: string;
  referred_by?: string;
  created_at: string;
}

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  token_version?: number;
  company_id?: string;
  company_name?: string;
  phone?: string;
  avatar_url?: string;
  bio?: string;
  agent_tier?: AgentTier;
  account_tier?: AccountTier;
  public_slug?: string;
  show_public_profile?: boolean;
  must_change_password?: boolean;
  referral_code?: string;
  referred_by?: string;
  roleKey?: string;
  teamId?: string;
  isPlatformRootTeam?: boolean;
  isTeamLead?: boolean;
  permissions?: Record<string, any>;
  entitlements?: string[];
}

export interface PublicAgentProfile {
  id: string;
  name: string;
  role?: UserRole;
  phone?: string;
  avatar_url?: string;
  bio?: string;
  agent_tier: AgentTier;
  public_slug: string;
  company_name?: string;
  property_count: number;
  profile_url: string;
}

export interface AccessControlledResource {
  company_id?: string;
  owner_user_id?: string;
  assigned_member_ids?: string[];
}

export interface Customer {
  id: string;
  name: string;
  phone: string;
  email: string;
  source: 'facebook' | 'zalo' | 'tiktok' | 'website' | 'referral';
  budget: number; // in VND billions (tỷ)
  interested_area: string;
  property_type: 'Đất nền' | 'Nhà Phố' | 'Căn Hộ' | 'Shophouse' | 'Kho xưởng' | 'Nhà hàng' | 'Khách sạn' | 'Biệt thự' | 'Villa' | 'Khác';
  status: 'new' | 'warm' | 'hot' | 'closed' | 'lost';
  notes: string;
  ai_summary: string;
  lead_score: number; // 0 - 100
  created_at: string;
  company_id?: string;
  owner_user_id?: string;
  assigned_member_ids?: string[];
}

export type ListingSaleStatus = 'available' | 'sold' | 'hidden' | 'deposited' | 'expired';

export interface ListingDedupeMeta {
  group_id: string;
  status: 'canonical' | 'duplicate';
  canonical_property_id?: string;
  score?: number;
  reviewed_by?: string;
  reviewed_at?: string;
  reason?: string;
  /** Approved duplicates answer 301 to the canonical listing instead of a noindex page. */
  redirect_approved?: boolean;
  /** Sale/user whose supply record this duplicate represents. */
  source_sale_user_id?: string;
  supply_note?: string;
}

export interface ListingPriceHistoryEntry {
  price: number;
  previous_price?: number;
  changed_by: string;
  changed_at: string;
  note?: string;
}

export interface ListingStatusHistoryEntry {
  from: ListingSaleStatus;
  to: ListingSaleStatus;
  changed_by: string;
  changed_at: string;
  reason?: string;
}

export interface Property {
  id: string;
  title: string;
  type: 'Đất nền' | 'Nhà Phố' | 'Căn Hộ' | 'Shophouse' | 'Kho xưởng' | 'Nhà hàng' | 'Khách sạn' | 'Biệt thự' | 'Villa' | 'Khác';
  transaction_type?: 'Bán' | 'Cho thuê';
  location: string;
  area: number; // square meters (m2)
  floor_area?: number; // gross floor area (m2)
  price: number; // in VND billions (tỷ)
  price_per_m2?: number | null; // triệu/m² (computed server-side for sale listings)
  legal_status: string; // Sổ hồng riêng, HĐMB, Đang chờ sổ
  direction: string; // Đông, Tây, Nam, Bắc, Đông Nam, Tây Nam, Đông Bắc, Tây Bắc
  road_width: number; // meters (m)
  floors?: number;
  bedrooms?: number;
  bathrooms?: number;
  garage?: boolean;
  pool?: boolean;
  description: string;
  rich_description?: string;
  internal_notes?: string;
  sale_status?: ListingSaleStatus;
  is_featured?: boolean;
  public_view_count?: number;
  last_public_view_at?: string;
  images: string; // Image placeholder URL or string
  gallery_images?: string[];
  map_latitude?: number;
  map_longitude?: number;
  selling_points: string[]; // Key selling highligts
  project_name?: string;
  market_zone?: string;
  block?: string;
  lot?: string;
  street?: string;
  contact_phone?: string;
  agent_slug?: string;
  slug?: string;
  seo_title?: string;
  meta_description?: string;
  schema_json_ld?: Record<string, unknown>;
  /** Internal duplicate detection + sale attribution. */
  dedupe?: ListingDedupeMeta;
  /** First sale/user who posted this supply record — never overwritten. */
  first_sale_user_id?: string;
  last_updated_by?: string;
  /** Hashed seller/owner phone for duplicate matching (never the raw phone). */
  phone_hash?: string;
  /** 64-bit dHash of the first images, used for perceptual matching. */
  image_hashes?: string[];
  price_history?: ListingPriceHistoryEntry[];
  status_history?: ListingStatusHistoryEntry[];
  supply_note?: string;
  /** Why a sale confirmed this listing is a different asset despite duplicate warnings. */
  distinctness_reason?: string;
  distinctness_confirmed_by?: string;
  distinctness_confirmed_at?: string;
  ai_posts?: {
    strategy?: {
      target_customer: string;
      customer_insight: string;
      campaign_angle: string;
      creative_concept: string;
      key_message: string;
    };
    image_prompts?: {
      facebook: string;
      zalo: string;
      tiktok: string;
    };
    seo?: {
      title: string;
      meta_description: string;
      keywords: string[];
      hashtags: string[];
    };
    facebook?: string;
    zalo?: string;
    tiktok?: string;
    website?: string;
    image_prompt?: string;
    video_prompt?: string;
  };
  company_id?: string;
  owner_user_id?: string;
  created_by_user_id?: string;
  /** Previous public slugs, kept so old shared URLs can 301 to the new slug. */
  slug_history?: string[];
  assigned_member_ids?: string[];
  team_id?: string;
  listing_source?: 'broker' | 'owner';
  created_at?: string;
  updated_at?: string;
}

export interface PropertyAssignment {
  id: string;
  property_id: string;
  assigned_by: string;
  assigned_to: string;
  assigned_at: string;
}

export interface Post {
  id: string;
  title: string;
  platform: 'facebook' | 'zalo' | 'tiktok' | 'website';
  content: string;
  status: 'draft' | 'scheduled' | 'published';
  scheduled_at?: string;
  property_id?: string;
  property_title?: string;
  seo_title?: string;
  meta_description?: string;
  keywords?: string[];
  hashtags?: string[];
  created_by_ai: boolean;
  engagement?: {
    views: number;
    likes: number;
    shares: number;
    comments: number;
  };
  created_at: string;
  company_id?: string;
  owner_user_id?: string;
  assigned_member_ids?: string[];
}

export interface BlogCategory {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  hubPath: string;
  legacyHubPath?: string | null;
  sortOrder?: number;
  postCount?: number;
}

export interface BlogInternalLink {
  id?: string;
  label: string;
  href: string;
  sortOrder?: number;
  isAuto?: boolean;
}

export interface SeoAuditReport {
  passed: boolean;
  score: number;
  checks: { id: string; label: string; passed: boolean; severity: string; message: string }[];
  warnings: string[];
  errors: string[];
  wordCount: number;
}

export interface DuplicateCheckReport {
  passed: boolean;
  blockers: string[];
  warnings: string[];
}

export interface BlogAuthor {
  id: string;
  name: string;
  slug: string;
}

export interface BlogTag {
  id: string;
  name: string;
  slug: string;
}

export interface BlogFaq {
  id?: string;
  question: string;
  answer: string;
  sortOrder?: number;
}

export interface BlogArticle {
  id: string;
  title: string;
  slug: string;
  excerpt: string;
  content?: string;
  contentMarkdown?: string;
  contentHtml?: string | null;
  metaTitle: string;
  metaDescription: string;
  canonicalUrl?: string | null;
  coverImage?: string | null;
  status: 'draft' | 'review' | 'published' | 'archived';
  categoryId: string;
  authorId: string;
  publishedAt?: string | null;
  readingTime?: number | null;
  wordCount?: number | null;
  seoScore?: number | null;
  contentQualityScore?: number | null;
  sourceType?: string;
  primaryKeyword?: string | null;
  secondaryKeywords?: string[] | null;
  targetIntent?: string | null;
  cluster?: string | null;
  articleType?: string | null;
  isPillar?: boolean;
  isIndexable?: boolean;
  relatedSuggestions?: string[];
  relatedPostIds?: string[];
  createdAt: string;
  updatedAt: string;
  category?: BlogCategory;
  author?: BlogAuthor;
  tags?: BlogTag[];
  faqs?: BlogFaq[];
  internalLinks?: BlogInternalLink[];
}

export interface InboxMessage {
  id: string;
  sender_name: string;
  platform: 'facebook' | 'zalo' | 'tiktok' | 'website';
  avatar?: string;
  message: string;
  intent?: 'hỏi giá' | 'hỏi vị trí' | 'thương lượng' | 'đặt lịch xem' | 'không tiềm năng' | 'chưa rõ';
  status: 'pending' | 'replied' | 'ignored';
  customer_id?: string;
  ai_reply_suggestion?: string;
  created_at: string;
  company_id?: string;
  owner_user_id?: string;
  assigned_member_ids?: string[];
}

export interface AutomationTask {
  id: string;
  name: string;
  trigger_event: string;
  action_description: string;
  status: 'active' | 'inactive';
  last_run?: string;
  run_count: number;
  logs: string[];
  company_id?: string;
  owner_user_id?: string;
  assigned_member_ids?: string[];
}

export interface ChatMessage {
  role: 'user' | 'model';
  content: string;
  timestamp: string;
}

export interface MarketingChannel {
  name: string;
  platform: 'facebook' | 'zalo' | 'tiktok' | 'website';
  connected: boolean;
  last_sync: string;
  messages_count: number;
  comments_count: number;
  metrics: {
    followers: number;
    reach: number;
    conversions: number;
  };
}

export interface ProjectCatalogGroup {
  zone: string;
  label: string;
  projects: string[];
}

export interface AppSettings {
  ai_mode: 'auto' | 'ollama' | 'openai' | 'gemini';
  ollama_endpoint: string;
  ollama_model: string;
  openai_model: string;
  agent_tone: string;
  site_view_count?: number;
  last_site_view_at?: string;
  seo_keywords?: string[];
  /** Thứ tự thẻ dự án trên trang BĐS công khai */
  project_display_order?: string[];
  /** Danh mục dự án tùy chỉnh (ghi đè PROPERTY_PROJECT_GROUPS khi có) */
  project_groups?: ProjectCatalogGroup[];
  /** Danh mục khu vực thị trường tùy chỉnh (ghi đè DEFAULT_MARKET_ZONES khi có) */
  market_zones?: Array<{ value: string; label: string }>;
  /** General system configuration (applies to all users / public site) */
  site_name?: string;
  site_url?: string;
  hotline_display?: string;
  require_sale_approval?: boolean;
  require_phone_verified_to_publish?: boolean;
  phone_otp_ttl_minutes?: number;
  phone_otp_resend_seconds?: number;
  phone_otp_max_attempts?: number;
  /** Contact & Brand info */
  hotline?: string;
  phone?: string;
  zalo_phone?: string;
  /** Telegram lead alerts */
  telegram_enabled?: boolean;
  telegram_bot_token?: string;
  telegram_chat_id?: string;
  telegram_min_score?: number;
  telegram_classifications?: string[];
  telegram_only_with_phone?: boolean;
  telegram_include_phone?: boolean;
  telegram_include_budget?: boolean;
  telegram_include_location?: boolean;
  telegram_include_link?: boolean;
  telegram_quiet_hours_start?: string;
  telegram_quiet_hours_end?: string;
  /** Control Plane Telegram Console */
  telegram_console_enabled?: boolean;
  telegram_console_mode?: 'polling' | 'webhook';
  telegram_allowed_user_ids?: string;
  telegram_allowed_chat_ids?: string;
  telegram_admin_user_ids?: string;
  telegram_webhook_secret?: string;
  /** AI Agent → VPS sync */
  agent_sync_enabled?: boolean;
  agent_sync_vps_url?: string;
  agent_sync_key_id?: string;
  agent_sync_secret?: string;
  agent_sync_company_id?: string;
  agent_sync_worker_id?: string;
  agent_sync_batch_size?: number;
  agent_sync_timeout_ms?: number;
  agent_sync_verify_tls?: boolean;
  /** Gemini API key (stored in settings; masked on GET) */
  gemini_api_key?: string;
  /** OpenAI / Kira-compatible API key (stored in settings; masked on GET) */
  openai_api_key?: string;
  /**
   * Finding pipeline: keyword screen → AI check → create lead.
   * When true (default), AI must accept before creating AgentFinding.
   * Keyword/rules only used when AI fails or this is false.
   */
  finding_ai_gate_enabled?: boolean;
  /** Listing duplicate detection + supply attribution. */
  dedupe_enabled?: boolean;
  dedupe_warn_on_create?: boolean;
  dedupe_confident_threshold?: number;
  dedupe_suspected_threshold?: number;
  /** Where a lead from a merged duplicate is attributed. */
  dedupe_lead_attribution?: 'origin_sale' | 'canonical_owner' | 'both';
  /** Days without an update before a listing is flagged as stale/expired. */
  listing_expiry_days?: number;
  /** Editorial overrides for pillar/cluster pages (keyed by canonical path). */
  pillar_content_overrides?: Record<string, {
    metaTitle?: string;
    metaDescription?: string;
    h1?: string;
    intro?: string;
    priceNote?: string;
    ctaLabel?: string;
    faqs?: Array<{ question: string; answer: string }>;
    updatedAt: string;
    updatedBy?: string;
  }>;
}

export interface ChatHistoryRecord {
  id: string;
  user_id: string;
  company_id?: string;
  role: 'user' | 'model';
  message: string;
  created_at: string;
}

export interface PublicChatGuest {
  session_id: string;
  name: string;
  phone: string;
  customer_id?: string;
  ai_enabled: 0 | 1 | boolean;
  created_at: string;
  updated_at: string;
  last_message?: string;
  last_message_at?: string;
  message_count?: number;
}

export interface GeneratedContentRecord {
  id: string;
  company_id?: string;
  user_id?: string;
  property_id?: string;
  property_title?: string;
  channel: 'facebook' | 'zalo' | 'tiktok' | 'website' | 'image_prompt' | 'video_prompt';
  raw_content: string;
  verified_content?: string;
  status: 'raw' | 'verified';
  created_at: string;
  verified_at?: string;
}
