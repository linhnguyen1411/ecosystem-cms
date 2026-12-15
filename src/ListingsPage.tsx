import React, { FormEvent, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, Link } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';
import {
  Bot,
  Building2,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Compass,
  Eye,
  Facebook,
  Heart,
  LayoutGrid,
  List,
  Mail,
  MapPin,
  Maximize2,
  MessageCircle,
  Phone,
  Plus,
  Search,
  Send,
  Star,
  X,
  ZoomIn,
} from 'lucide-react';
import { Property, PublicAgentProfile } from './types';
import MarkdownContent from './components/MarkdownContent';
import AgentPublicCard from './components/agent/AgentPublicCard';
import FloatingContactRail from './components/layout/FloatingContactRail';
import { fetchPublicAgentByUserId, fetchPublicAgentBySlug } from './services/agentApi';
import { getPropertyCreatorId } from './utils/propertyCreator';
import { PropertyShareButton, PropertyShareCompactButton } from './components/PropertyShareModal';
import LeadCaptureForm from './components/LeadCaptureForm';
import { resolveQuickPostEntryPath } from './features/properties/postEntry';
import {
  DEFAULT_SEO_DESCRIPTION,
  DEFAULT_SEO_KEYWORDS,
  DEFAULT_SEO_TITLE,
  limitSeoTitle,
} from './utils/siteSeo';
import {
  findPropertyFromLocation,
  formatArea,
  formatPrice,
  formatPricePerM2,
  getDisplayLocation,
  getDisplayTitle,
  getGoogleMapLink,
  getGoogleMapUrl,
  getPropertyImage,
  getPropertyPath,
  getPropertySlug,
  getPropertySlugFromPath,
  getPropertyViewCount,
  hasGoogleMap,
} from './utils/propertyDisplay';
import { toPlainText, truncateText } from './utils/text';
import { collectSiteSeoKeywords, getPropertySeoKeywordsFromContent } from './utils/hashtags';
import { LISTING_CATALOG_ROOT } from './features/listings';
import { findPillarForProperty } from './seo/pillarClusters';
import SocialProof from './components/leadGen/SocialProof';
import { trackMessengerClick, trackPhoneClick, trackZaloClick } from './leadGen/analytics';
import { getPropertyGalleryUrls, getPropertyThumbnailSrcSet, getPropertyThumbnailUrl } from './utils/propertyImage';
import PublicHeader from './components/layout/PublicHeader';
import PublicSiteFooter from './components/layout/PublicSiteFooter';
import TrustSignalsSection from './components/layout/TrustSignalsSection';
import {
  DEFAULT_MARKET_ZONES,
  compareProjectDisplayOrder,
  getPropertyProjectLabel,
  sortProjectEntries,
  type MarketZoneOption,
} from './seo/propertyCatalog';
import { sortByPropertyRecency } from './utils/propertySort';
import { lookupFaqsForSeoPath } from './seo/publishing';
import { buildFaqSchema } from './seo/schemas';

import PaginationBar from './components/common/PaginationBar';
import {
  AREA_RANGES,
  PRICE_RANGES,
  applyListingFilters,
  collectCanonicalTypes,
  rankBySearchRelevance,
  buildListingPath,
  getTransactionType,
  useListingUrlState,
} from './features/listings';

const MultiStepInvestorForm = React.lazy(() => import('./components/leadGen/MultiStepInvestorForm'));

interface ListingsPageProps {
  properties: Property[];
  propertySlug?: string;
  projectDisplayOrder?: string[];
  marketZones?: MarketZoneOption[];
  loading?: boolean;
}

interface PublicChatMessage {
  role: 'user' | 'model';
  content: string;
}

interface PublicChatGuestProfile {
  sessionId: string;
  name: string;
  phone: string;
}

const PUBLIC_CHAT_SESSION_KEY = 'real_estate_public_chat_session';
const PUBLIC_CHAT_GUEST_KEY = 'real_estate_public_chat_guest';
const PUBLIC_LISTING_VIEW_KEY = 'public-featured-view-mode';
const PUBLIC_SAVED_PROPERTIES_KEY = 'public-saved-properties';
const PUBLIC_LISTING_PAGE_SIZE = 20;
const PUBLIC_CHAT_WELCOME = 'Chào anh/chị, em là Lily AI tư vấn BĐS House & Life. Anh/chị đang tìm nhà phố, đất nền Nam Hòa Xuân, căn hộ mua hay thuê ạ?';

function readStoredGuestProfile(sessionId: string): PublicChatGuestProfile | null {
  try {
    const saved = localStorage.getItem(PUBLIC_CHAT_GUEST_KEY);
    if (!saved) return null;
    const parsed = JSON.parse(saved) as Partial<PublicChatGuestProfile>;
    if (!parsed.name || !parsed.phone) return null;
    if (parsed.sessionId && parsed.sessionId !== sessionId) return null;
    return { sessionId, name: parsed.name, phone: parsed.phone };
  } catch {
    return null;
  }
}
function readSavedPropertyIds(): string[] {
  try {
    const raw = localStorage.getItem(PUBLIC_SAVED_PROPERTIES_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

const SORT_OPTIONS = [
  { value: 'newest', label: 'Mới nhất' },
  { value: 'price-asc', label: 'Giá thấp → cao' },
  { value: 'price-desc', label: 'Giá cao → thấp' },
  { value: 'area-desc', label: 'Diện tích lớn nhất' },
] as const;

type ListingSortMode = (typeof SORT_OPTIONS)[number]['value'];

const zaloUrl = 'https://zalo.me/0905777594';
const facebookUrl = 'https://www.facebook.com/estoria.dn';
const messengerUrl = 'https://m.me/estoria.dn';
const phoneTel = '+84905777594';
const phoneNumber = '0905 777 594';
const publicListingsPath = '/';
const TRANSACTION_TYPES = ['Bán', 'Cho thuê'];

function getPropertySeoTitle(property: Property) {
  const type = String(property.type || '').toLowerCase();
  const title = getDisplayTitle(property);
  if (type.includes('căn') || type.includes('can')) {
    return limitSeoTitle(`${title} | Căn Hộ Đà Nẵng Giá 2026`, 60);
  }
  if (type.includes('shophouse')) {
    return limitSeoTitle(`${title} | Shophouse Đà Nẵng Kinh Doanh`, 60);
  }
  return limitSeoTitle(`${title} | BĐS Đà Nẵng | House & Life`, 60);
}

async function readJsonResponse(response: Response) {
  const text = await response.text();
  if (!text.trim()) {
    return { status: 'error', data: [], guest: null };
  }
  try {
    return JSON.parse(text);
  } catch {
    return {
      status: 'error',
      data: [],
      guest: null,
      message: response.ok ? 'Phản hồi server không đúng định dạng JSON.' : `Server trả lỗi ${response.status}.`
    };
  }
}

interface PropertyCardProps {
  property: Property;
  onSelect: (property: Property) => void;
  viewCount: number;
  priorityLoad?: boolean;
  saved?: boolean;
  onToggleSave?: (property: Property) => void;
}

const SaveButton: React.FC<{
  saved: boolean;
  onToggleSave?: () => void;
  className?: string;
}> = ({ saved, onToggleSave, className = '' }) => {
  if (!onToggleSave) return null;
  return (
    <button
      type="button"
      aria-label={saved ? 'Bỏ lưu tin' : 'Lưu tin'}
      title={saved ? 'Bỏ lưu tin' : 'Lưu tin'}
      aria-pressed={saved}
      onClick={event => {
        event.preventDefault();
        event.stopPropagation();
        onToggleSave();
      }}
      className={`inline-flex h-8 w-8 items-center justify-center rounded-md shadow-sm transition ${
        saved ? 'bg-rose-600 text-white' : 'bg-white/95 text-slate-700 hover:text-rose-600'
      } ${className}`}
    >
      <Heart className={`h-4 w-4 ${saved ? 'fill-current' : ''}`} />
    </button>
  );
};

const PropertyCard: React.FC<PropertyCardProps> = ({
  property,
  onSelect,
  viewCount,
  priorityLoad = false,
  saved = false,
  onToggleSave,
}) => {
  const transactionType = getTransactionType(property);
  const displayTitle = getDisplayTitle(property);
  const displayLocation = getDisplayLocation(property);

  return (
    <a
      href={getPropertyPath(property)}
      onClick={event => {
        event.preventDefault();
        onSelect(property);
      }}
      className="property-card group"
      aria-label={`Xem chi tiết ${displayTitle}${displayLocation ? ` tại ${displayLocation}` : ''}`}
    >
      <div className="relative shrink-0 aspect-[4/3] overflow-hidden bg-slate-100">
        <img
          src={getPropertyThumbnailUrl(property, 0, { width: 640, format: 'webp' })}
          srcSet={getPropertyThumbnailSrcSet(property, 0)}
          sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
          alt={displayTitle}
          width={800}
          height={600}
          loading={priorityLoad ? 'eager' : 'lazy'}
          fetchPriority={priorityLoad ? 'high' : 'auto'}
          decoding="async"
          className="block h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
        />
        <div className="absolute left-3 top-3 rounded-md bg-white/95 px-2.5 py-1 text-xs font-bold text-slate-900 shadow-sm">
          {transactionType} • {property.type}
        </div>
        {property.is_featured && (
          <div className="absolute left-3 top-12 inline-flex items-center gap-1 rounded-md bg-invest-gold px-2 py-1 text-2xs font-extrabold text-invest-blue shadow-sm">
            <Star className="h-3 w-3 fill-current" /> Nổi bật
          </div>
        )}
        <div className="absolute right-3 top-3 rounded-md bg-invest-blue px-2.5 py-1 text-xs font-bold text-white shadow-sm">
          {formatPrice(property.price, property.transaction_type)}
        </div>
        <SaveButton
          saved={saved}
          onToggleSave={onToggleSave ? () => onToggleSave(property) : undefined}
          className="absolute bottom-3 right-3"
        />
        <div className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-md bg-white/95 px-2.5 py-1 text-xs font-semibold text-invest-text shadow-sm">
          <Eye className="h-3.5 w-3.5" />
          {viewCount.toLocaleString('vi-VN')} lượt xem
        </div>
      </div>

      <div className="flex flex-1 flex-col space-y-3 p-4">
        <div>
          <h3 className="line-clamp-2 text-base font-bold text-slate-950">{displayTitle}</h3>
          {displayLocation && (
            <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-500">
              <MapPin className="h-4 w-4 text-invest-gold" />
              {displayLocation}
            </p>
          )}
          <p className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-slate-400">
            <Eye className="h-3.5 w-3.5" />
            {viewCount.toLocaleString('vi-VN')} lượt xem
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 text-xs">
          <div className="rounded-md bg-slate-50 p-2">
            <Maximize2 className="mb-1 h-3.5 w-3.5 text-slate-400" />
            <div className="font-bold text-slate-900">{formatArea(property.area) || '--'}</div>
          </div>
          <div className="rounded-md bg-slate-50 p-2">
            <Compass className="mb-1 h-3.5 w-3.5 text-slate-400" />
            <div className="font-bold text-slate-900">{property.direction || 'Đang cập nhật'}</div>
          </div>
          <div className="rounded-md bg-slate-50 p-2">
            <Building2 className="mb-1 h-3.5 w-3.5 text-slate-400" />
            <div className="truncate font-bold text-slate-900">{property.legal_status || 'Đang cập nhật'}</div>
          </div>
        </div>

        <MarkdownContent
          content={property.rich_description || property.description}
          compact
          className="line-clamp-2 text-sm leading-6 text-slate-600"
        />

        <div className="flex flex-wrap gap-1.5">
          {(property.selling_points || []).slice(0, 3).map(point => (
            <span key={point} className="rounded-md bg-invest-gold-muted px-2 py-1 text-xs font-semibold text-invest-blue">
              {point}
            </span>
          ))}
        </div>
      </div>
    </a>
  );
};

const PropertyListRow: React.FC<PropertyCardProps> = ({
  property,
  onSelect,
  viewCount,
  priorityLoad = false,
  saved = false,
  onToggleSave,
}) => {
  const transactionType = getTransactionType(property);
  const displayTitle = getDisplayTitle(property);
  const displayLocation = getDisplayLocation(property);

  return (
    <a
      href={getPropertyPath(property)}
      onClick={event => {
        event.preventDefault();
        onSelect(property);
      }}
      className="property-row group flex gap-2.5 rounded-lg border border-slate-200 bg-white p-2.5 shadow-sm transition hover:border-invest-gold/50 hover:shadow-md sm:gap-3 sm:p-3"
      aria-label={`Xem chi tiết ${displayTitle}${displayLocation ? ` tại ${displayLocation}` : ''}`}
    >
      <div className="relative h-20 w-20 shrink-0 overflow-hidden rounded-md bg-slate-100 sm:h-24 sm:w-32">
        <img
          src={getPropertyThumbnailUrl(property, 0, { width: 256, format: 'webp' })}
          srcSet={getPropertyThumbnailSrcSet(property, 0, [160, 256, 384])}
          sizes="(max-width: 640px) 80px, 128px"
          alt={displayTitle}
          width={256}
          height={192}
          loading={priorityLoad ? 'eager' : 'lazy'}
          fetchPriority={priorityLoad ? 'high' : 'auto'}
          decoding="async"
          className="block h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
        />
        {property.is_featured && (
          <div className="absolute left-1 top-1 inline-flex items-center gap-0.5 rounded bg-invest-gold px-1 py-0.5 text-[9px] font-extrabold uppercase leading-none text-invest-blue shadow-sm">
            <Star className="h-2.5 w-2.5 fill-current" /> Nổi bật
          </div>
        )}
      </div>

      <div className="flex min-w-0 flex-1 flex-col justify-center gap-1">
        <div className="flex items-start justify-between gap-2">
          <h3 className="line-clamp-2 text-sm font-bold leading-snug text-slate-950 transition-colors group-hover:text-invest-blue sm:text-[15px]">
            {displayTitle}
          </h3>
          <span className="hidden shrink-0 rounded bg-invest-blue px-1.5 py-0.5 text-xs font-bold text-white sm:inline-block sm:text-sm">
            {formatPrice(property.price, property.transaction_type)}
          </span>
        </div>
        {displayLocation && (
          <p className="flex items-center gap-1 truncate text-xs text-slate-500">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-invest-gold" />
            <span className="truncate">{displayLocation}</span>
          </p>
        )}
        <p className="truncate text-[11px] text-slate-500 sm:text-xs">
          {transactionType} • {property.type}
          {formatArea(property.area) ? ` · ${formatArea(property.area)}` : ''}
          {formatPricePerM2(property) ? ` · ${formatPricePerM2(property)}` : ''}
          {property.direction ? ` · ${property.direction}` : ''}
          {property.legal_status ? ` · ${property.legal_status}` : ''}
        </p>
        <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px] sm:text-xs">
          <span className="inline-flex min-w-0 items-center gap-2">
            <span className="shrink-0 text-sm font-bold text-invest-blue sm:hidden">
              {formatPrice(property.price, property.transaction_type)}
            </span>
            <span className="hidden shrink-0 items-center gap-1 text-slate-400 sm:inline-flex">
              <Eye className="h-3.5 w-3.5" />
              {viewCount.toLocaleString('vi-VN')} lượt xem
            </span>
          </span>
          <span className="inline-flex shrink-0 items-center gap-1.5">
            <SaveButton
              saved={saved}
              onToggleSave={onToggleSave ? () => onToggleSave(property) : undefined}
            />
            <span className="inline-flex items-center gap-0.5 font-bold text-invest-blue">
              Xem chi tiết
              <ChevronRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </span>
          </span>
        </div>
      </div>
    </a>
  );
};

export default function ListingsPage({
  properties,
  propertySlug,
  projectDisplayOrder,
  marketZones = DEFAULT_MARKET_ZONES,
  loading = false,
}: ListingsPageProps) {
  const navigate = useNavigate();
  const pageScrollRef = React.useRef<HTMLDivElement | null>(null);
  const listingsScrollTopRef = React.useRef(0);
  const restoreListingsScrollRef = React.useRef(false);
  const chatEndRef = React.useRef<HTMLDivElement | null>(null);
  const chatScrollRef = React.useRef<HTMLDivElement | null>(null);
  const isAtBottomRef = React.useRef<boolean>(true);
  const prevMessagesLengthRef = React.useRef<number>(1);

  const scrollToBottom = React.useCallback((behavior: ScrollBehavior = 'smooth') => {
    if (chatScrollRef.current) {
      chatScrollRef.current.scrollTo({
        top: chatScrollRef.current.scrollHeight,
        behavior,
      });
    } else if (chatEndRef.current) {
      chatEndRef.current.scrollIntoView({ behavior, block: 'end' });
    }
    isAtBottomRef.current = true;
  }, []);

  const handleChatScroll = React.useCallback(() => {
    const el = chatScrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    isAtBottomRef.current = distanceFromBottom <= 60;
  }, []);
  const [chatSessionId] = useState(() => {
    const existing = localStorage.getItem(PUBLIC_CHAT_SESSION_KEY);
    if (existing) return existing;
    const created = `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem(PUBLIC_CHAT_SESSION_KEY, created);
    return created;
  });
  const [listingViewMode, setListingViewMode] = useState<'list' | 'grid'>(() => {
    try {
      return localStorage.getItem(PUBLIC_LISTING_VIEW_KEY) === 'grid' ? 'grid' : 'list';
    } catch {
      return 'list';
    }
  });
  const { filters, setFilters } = useListingUrlState();
  const listingPageSize = PUBLIC_LISTING_PAGE_SIZE;
  const searchQuery = filters.q;
  const selectedType = filters.type;
  const selectedTransactionType = filters.transaction;
  const selectedPriceRange = filters.price;
  const selectedAreaRange = filters.area;
  const selectedMarketZone = filters.marketZone;
  const selectedProject = filters.project;
  const listingPage = filters.page;
  const setSearchQuery = (value: string) => setFilters({ q: value }, { replace: true });
  const setSelectedType = (value: string) => setFilters({ type: value });
  const setSelectedTransactionType = (value: string) => setFilters({ transaction: value });
  const setSelectedPriceRange = (value: string) => setFilters({ price: value });
  const setSelectedAreaRange = (value: string) => setFilters({ area: value });
  const setSelectedProject = (value: string) => setFilters({ project: value });
  const setSelectedMarketZone = (value: string) => setFilters({ marketZone: value });
  const setListingPage = (page: number) => setFilters({ page }, { resetPage: false });
  const setListingView = (mode: 'list' | 'grid') => {
    setListingViewMode(mode);
    try {
      localStorage.setItem(PUBLIC_LISTING_VIEW_KEY, mode);
    } catch {
      /* ignore */
    }
  };
  const initialRouteProperty = findPropertyFromLocation(properties, location.pathname, location.search, propertySlug);
  const [selectedProperty, setSelectedProperty] = useState<Property | null>(() => initialRouteProperty);
  const [detailFallback, setDetailFallback] = useState<{
    similar: Property[];
    canonicalPath?: string;
  } | null>(null);
  const [detailViewCount, setDetailViewCount] = useState(() => Number(initialRouteProperty?.public_view_count || 0));
  const [galleryIndex, setGalleryIndex] = useState(0);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [sortMode, setSortMode] = useState<ListingSortMode>('newest');
  const [savedIds, setSavedIds] = useState<string[]>(() => readSavedPropertyIds());
  const toggleSavedProperty = React.useCallback((property: Property) => {
    setSavedIds(prev => {
      const next = prev.includes(property.id)
        ? prev.filter(id => id !== property.id)
        : [...prev, property.id];
      try {
        localStorage.setItem(PUBLIC_SAVED_PROPERTIES_KEY, JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  useEffect(() => {
    if (!selectedProperty && !lightboxOpen) return;
    const onGalleryKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && lightboxOpen) {
        event.preventDefault();
        setLightboxOpen(false);
        return;
      }
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      if (!selectedProperty) return;
      const target = event.target as HTMLElement | null;
      if (target && (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable)) return;
      const urls = getPropertyGalleryUrls(selectedProperty);
      if (urls.length < 2) return;
      event.preventDefault();
      setGalleryIndex(index => (
        event.key === 'ArrowLeft'
          ? (index === 0 ? urls.length - 1 : index - 1)
          : (index + 1) % urls.length
      ));
    };
    window.addEventListener('keydown', onGalleryKeyDown);
    return () => window.removeEventListener('keydown', onGalleryKeyDown);
  }, [selectedProperty, lightboxOpen]);
  const [listingAgent, setListingAgent] = useState<PublicAgentProfile | null>(null);
  const selectedPropertyIdRef = React.useRef<string | null>(initialRouteProperty?.id ?? null);
  const localPropertiesRef = React.useRef(properties);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [guestProfileReady, setGuestProfileReady] = useState(false);
  const [guestProfile, setGuestProfile] = useState<PublicChatGuestProfile | null>(null);
  const [guestName, setGuestName] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [guestError, setGuestError] = useState('');
  const [chatMessages, setChatMessages] = useState<PublicChatMessage[]>([
    {
      role: 'model',
      content: PUBLIC_CHAT_WELCOME
    }
  ]);
  const [contactStatus, setContactStatus] = useState('');
  const [localProperties, setLocalProperties] = useState<Property[]>(properties);

  React.useEffect(() => {
    setLocalProperties(properties);
  }, [properties]);

  React.useEffect(() => {
    localPropertiesRef.current = localProperties;
  }, [localProperties]);

  const applyPropertyViewUpdate = React.useCallback((update: { id: string; public_view_count?: number; last_public_view_at?: string }) => {
    if (!update?.id) return;
    const nextCount = Number(update.public_view_count || 0);
    setLocalProperties(prev => prev.map(property =>
      property.id === update.id
        ? { ...property, public_view_count: nextCount, last_public_view_at: update.last_public_view_at }
        : property
    ));
    if (selectedPropertyIdRef.current === update.id) {
      setDetailViewCount(nextCount);
    }
  }, []);

  const trackPropertyView = React.useCallback((property: Property) => {
    const timestamp = new Date().toISOString();
    const optimisticCount = Number(property.public_view_count || 0) + 1;

    setLocalProperties(prev => prev.map(item => {
      if (item.id !== property.id) return item;
      return {
        ...item,
        public_view_count: optimisticCount,
        last_public_view_at: timestamp
      };
    }));

    if (selectedPropertyIdRef.current === property.id) {
      setDetailViewCount(optimisticCount);
    }

    fetch('/api/public/track-view', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'property', propertyId: property.id })
    })
      .then(async (response) => {
        const text = await response.text();
        if (!response.ok || !text.trim()) return;
        const json = JSON.parse(text) as { data?: { property?: { id: string; public_view_count?: number; last_public_view_at?: string } } };
        if (json.data?.property) {
          applyPropertyViewUpdate(json.data.property);
        }
      })
      .catch(() => undefined);
  }, [applyPropertyViewUpdate]);

  const resetGuestProfile = React.useCallback(() => {
    localStorage.removeItem(PUBLIC_CHAT_GUEST_KEY);
    setGuestProfile(null);
    setGuestError('');
    setChatMessages([{ role: 'model', content: PUBLIC_CHAT_WELCOME }]);
  }, []);

  React.useEffect(() => {
    let cancelled = false;
    const stored = readStoredGuestProfile(chatSessionId);
    if (stored) {
      setGuestName(stored.name);
      setGuestPhone(stored.phone);
    }

    fetch(`/api/public/chat/history?sessionId=${encodeURIComponent(chatSessionId)}`)
      .then(readJsonResponse)
      .then(json => {
        if (cancelled) return;

        const profile = json.status === 'success' && json.guest?.name && json.guest?.phone
          ? {
              sessionId: chatSessionId,
              name: String(json.guest.name),
              phone: String(json.guest.phone)
            }
          : null;

        if (profile) {
          localStorage.setItem(PUBLIC_CHAT_GUEST_KEY, JSON.stringify(profile));
          setGuestProfile(profile);
          setGuestName(profile.name);
          setGuestPhone(profile.phone);
        } else {
          localStorage.removeItem(PUBLIC_CHAT_GUEST_KEY);
          setGuestProfile(null);
        }

        if (Array.isArray(json.data) && json.data.length > 0) {
          const loaded = json.data.map((item: { role: 'user' | 'model'; message: string }) => ({
            role: item.role,
            content: item.message
          }));
          setChatMessages(loaded);
          prevMessagesLengthRef.current = loaded.length;
          isAtBottomRef.current = true;
        }
      })
      .catch(() => {
        if (!cancelled && stored) {
          setGuestProfile(stored);
        }
      })
      .finally(() => {
        if (!cancelled) setGuestProfileReady(true);
      });

    return () => {
      cancelled = true;
    };
  }, [chatSessionId]);

  React.useEffect(() => {
    if (!guestProfile || !chatOpen) return;
    const timer = window.setInterval(() => {
      fetch(`/api/public/chat/history?sessionId=${encodeURIComponent(chatSessionId)}`)
        .then(readJsonResponse)
        .then(json => {
          if (Array.isArray(json.data)) {
            const incoming = json.data.map((item: { role: 'user' | 'model'; message: string }) => ({
              role: item.role,
              content: item.message
            }));
            setChatMessages(prev => {
              if (prev.length === incoming.length) {
                const isIdentical = prev.every((msg, idx) =>
                  msg.role === incoming[idx]?.role && msg.content === incoming[idx]?.content
                );
                if (isIdentical) return prev;
              }
              return incoming;
            });
          }
        })
        .catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [chatSessionId, guestProfile, chatOpen]);

  // Khi mở chat hoặc refresh: scroll xuống cuối để xem tin mới nhất
  React.useEffect(() => {
    if (chatOpen) {
      isAtBottomRef.current = true;
      const timer = window.setTimeout(() => {
        scrollToBottom('auto');
      }, 60);
      return () => window.clearTimeout(timer);
    }
  }, [chatOpen, scrollToBottom]);

  // Khi có tin nhắn mới: CHỈ tự động scroll nếu người dùng đang đứng ở đáy
  React.useEffect(() => {
    if (!chatOpen) return;
    const currentLen = chatMessages.length;
    const prevLen = prevMessagesLengthRef.current;
    prevMessagesLengthRef.current = currentLen;

    if (currentLen > prevLen) {
      if (isAtBottomRef.current) {
        const timer = window.setTimeout(() => {
          scrollToBottom('smooth');
        }, 50);
        return () => window.clearTimeout(timer);
      }
    }
  }, [chatMessages, chatOpen, scrollToBottom]);

  // Khi Lily đang gõ/tải: chỉ scroll theo nếu người dùng đang ở đáy
  React.useEffect(() => {
    if (chatLoading && chatOpen && isAtBottomRef.current) {
      const timer = window.setTimeout(() => {
        scrollToBottom('smooth');
      }, 50);
      return () => window.clearTimeout(timer);
    }
  }, [chatLoading, chatOpen, scrollToBottom]);

  React.useEffect(() => {
    const trackingKey = 'real_estate_site_view_tracked';
    if (sessionStorage.getItem(trackingKey)) return;
    sessionStorage.setItem(trackingKey, '1');
    fetch('/api/public/track-view', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'site' })
    }).catch(() => undefined);
  }, []);

  React.useEffect(() => {
    setLightboxOpen(false);
  }, [selectedProperty?.id]);

  const activeProperties = useMemo(
    () =>
      sortByPropertyRecency(
        localProperties.filter(
          property => !['sold', 'hidden', 'deposited', 'expired'].includes(property.sale_status || 'available'),
        ),
      ),
    [localProperties]
  );

  const propertiesReady = localProperties.length > 0;

  React.useEffect(() => {
    const propertyId = new URLSearchParams(location.search).get('property');
    const normalizedSlug = getPropertySlugFromPath(location.pathname)
      || decodeURIComponent(propertySlug || '').toLowerCase();
    if (!propertyId && !normalizedSlug) {
      selectedPropertyIdRef.current = null;
      setSelectedProperty(null);
      setDetailFallback(null);
      return;
    }
    const property = findPropertyFromLocation(
      localPropertiesRef.current,
      location.pathname,
      location.search,
      propertySlug
    );
    if (property) {
      setDetailFallback(null);
      if (selectedPropertyIdRef.current === property.id) return;
      selectedPropertyIdRef.current = property.id;
      setSelectedProperty(property);
      setDetailViewCount(Number(property.public_view_count || 0));
      setGalleryIndex(0);
      return;
    }
    if (!normalizedSlug) return;

    // Duplicate/inactive listings are hidden from the public list but direct URLs
    // must still open (noindex page with similar suggestions) instead of a blank screen.
    let cancelled = false;
    fetch(`/api/public/listing/${encodeURIComponent(normalizedSlug)}`)
      .then(response => (response.ok ? response.json() : null))
      .then((json: any) => {
        if (cancelled || !json || json.status !== 'success') return;
        const data = json.data;
        if (data.redirect_approved && data.canonical_path) {
          window.location.replace(data.canonical_path);
          return;
        }
        selectedPropertyIdRef.current = data.property.id;
        setSelectedProperty(data.property as Property);
        setDetailViewCount(Number(data.property.public_view_count || 0));
        setGalleryIndex(0);
        setDetailFallback({
          similar: (data.similar || []) as Property[],
          canonicalPath: data.canonical_path,
        });
      })
      .catch(() => {
        /* keep the not-found state */
      });
    return () => {
      cancelled = true;
    };
  }, [location.pathname, location.search, propertySlug, propertiesReady]);

  React.useEffect(() => {
    if (!selectedProperty) return;
    const sessionKey = `property-view-${selectedProperty.id}`;
    if (sessionStorage.getItem(sessionKey)) return;
    sessionStorage.setItem(sessionKey, '1');
    trackPropertyView(selectedProperty);
  }, [selectedProperty?.id, trackPropertyView]);

  React.useEffect(() => {
    if (!selectedProperty) {
      setListingAgent(null);
      return;
    }
    let cancelled = false;
    const agentSlug = selectedProperty.agent_slug;
    if (agentSlug) {
      fetchPublicAgentBySlug(agentSlug).then(agent => {
        if (!cancelled) setListingAgent(agent);
      });
      return () => {
        cancelled = true;
      };
    }
    const creatorId = getPropertyCreatorId(selectedProperty);
    if (!creatorId) {
      setListingAgent(null);
      return;
    }
    fetchPublicAgentByUserId(creatorId).then(agent => {
      if (!cancelled) setListingAgent(agent);
    });
    return () => {
      cancelled = true;
    };
  }, [selectedProperty?.id, selectedProperty?.agent_slug]);

  const isBrokerProperty = useMemo(() => {
    if (!selectedProperty || !listingAgent) return false;
    const role = listingAgent.role;
    if (role === 'owner' || (role as string) === 'super_admin') {
      return false;
    }
    return true;
  }, [selectedProperty, listingAgent]);

  const brokerPhoneRaw = useMemo(() => {
    if (!isBrokerProperty) return null;
    return listingAgent?.phone || selectedProperty?.contact_phone || null;
  }, [isBrokerProperty, listingAgent?.phone, selectedProperty?.contact_phone]);

  const brokerPhoneClean = useMemo(() => {
    if (!brokerPhoneRaw) return '';
    return brokerPhoneRaw.replace(/\D/g, '');
  }, [brokerPhoneRaw]);

  const brokerPhoneFormatted = useMemo(() => {
    if (!brokerPhoneClean) return brokerPhoneRaw || '';
    if (brokerPhoneClean.length === 10) {
      return `${brokerPhoneClean.slice(0, 4)} ${brokerPhoneClean.slice(4, 7)} ${brokerPhoneClean.slice(7)}`;
    }
    return brokerPhoneRaw || brokerPhoneClean;
  }, [brokerPhoneClean, brokerPhoneRaw]);

  const brokerZaloUrl = useMemo(() => {
    if (!brokerPhoneClean) return zaloUrl;
    return `https://zalo.me/${brokerPhoneClean}`;
  }, [brokerPhoneClean]);

  const featuredProperties = useMemo(() => {
    const flagged = activeProperties.filter(property => property.is_featured);
    return (flagged.length ? flagged : activeProperties).slice(0, 3);
  }, [activeProperties]);

  const filteredProperties = useMemo(
    () => applyListingFilters(activeProperties, filters),
    [activeProperties, filters],
  );

  const sortedFilteredProperties = useMemo(() => {
    const base = sortByPropertyRecency(filteredProperties);
    if (sortMode === 'newest') return rankBySearchRelevance(base, filters.q);
    const sorted = [...base];
    if (sortMode === 'price-asc') sorted.sort((a, b) => (a.price || 0) - (b.price || 0));
    else if (sortMode === 'price-desc') sorted.sort((a, b) => (b.price || 0) - (a.price || 0));
    else if (sortMode === 'area-desc') sorted.sort((a, b) => (b.area || 0) - (a.area || 0));
    return sorted;
  }, [filteredProperties, sortMode]);

  const similarProperties = useMemo(() => {
    if (!selectedProperty) return [];
    const project = getPropertyProjectLabel(selectedProperty);
    const zone = selectedProperty.market_zone;
    return activeProperties
      .filter(property => property.id !== selectedProperty.id)
      .map(property => {
        const sameProject = project && getPropertyProjectLabel(property) === project ? 2 : 0;
        const sameType = property.type === selectedProperty.type ? 2 : 0;
        const sameZone = zone && property.market_zone === zone ? 1 : 0;
        return { property, score: sameProject + sameType + sameZone };
      })
      .filter(item => item.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 3)
      .map(item => item.property);
  }, [activeProperties, selectedProperty]);

  const projectGroups = useMemo(() => {
    const groups = new Map<string, Property[]>();
    activeProperties.forEach(property => {
      const key = getPropertyProjectLabel(property);
      if (!key) return;
      groups.set(key, [...(groups.get(key) || []), property]);
    });
    return sortProjectEntries(Array.from(groups.entries()), projectDisplayOrder);
  }, [activeProperties, projectDisplayOrder]);

  const projectFilterOptions = useMemo(() => {
    const names = Array.from(
      new Set(activeProperties.map(p => getPropertyProjectLabel(p)).filter(Boolean)),
    ) as string[];
    return names.sort((a, b) => compareProjectDisplayOrder(a, b, projectDisplayOrder));
  }, [activeProperties, projectDisplayOrder]);

  const listingTotalPages = Math.max(1, Math.ceil(sortedFilteredProperties.length / listingPageSize));
  const safeListingPage = Math.min(listingPage, listingTotalPages);

  React.useEffect(() => {
    if (listingPage !== safeListingPage) {
      setListingPage(safeListingPage);
    }
  }, [listingPage, safeListingPage]);

  const paginatedFilteredProperties = useMemo(() => {
    const start = (safeListingPage - 1) * listingPageSize;
    return sortedFilteredProperties.slice(start, start + listingPageSize);
  }, [sortedFilteredProperties, safeListingPage, listingPageSize]);

  const propertyTypes = React.useMemo(() => collectCanonicalTypes(activeProperties), [activeProperties]);
  const siteOrigin = window.location.origin;
  const canonicalUrl = selectedProperty
    ? `${siteOrigin}${getPropertyPath(selectedProperty)}`
    : `${siteOrigin}/`;
  const seoTitle = selectedProperty
    ? limitSeoTitle(selectedProperty.ai_posts?.seo?.title || getPropertySeoTitle(selectedProperty))
    : DEFAULT_SEO_TITLE;
  const seoDescription = selectedProperty
    ? selectedProperty.ai_posts?.seo?.meta_description || truncateText(
        `${getDisplayTitle(selectedProperty)} tại ${selectedProperty.location}, diện tích ${selectedProperty.area} m2, giá ${formatPrice(selectedProperty.price, selectedProperty.transaction_type)}, pháp lý ${selectedProperty.legal_status}. ${selectedProperty.rich_description || selectedProperty.description}`
      )
    : DEFAULT_SEO_DESCRIPTION;
  const seoKeywords = useMemo(() => {
    const keywords = selectedProperty
      ? getPropertySeoKeywordsFromContent(selectedProperty, DEFAULT_SEO_KEYWORDS)
      : collectSiteSeoKeywords(activeProperties, DEFAULT_SEO_KEYWORDS);
    return keywords.join(', ');
  }, [activeProperties, selectedProperty]);
  const seoImage = selectedProperty ? getPropertyImage(selectedProperty) : getPropertyImage(featuredProperties[0]);
  const pillarBacklink = useMemo(
    () => (selectedProperty ? findPillarForProperty(selectedProperty) : undefined),
    [selectedProperty],
  );
  const homeFaqs = lookupFaqsForSeoPath('/');

  const structuredData = useMemo(() => {
    const schemas: Record<string, unknown>[] = [
      {
        '@context': 'https://schema.org',
        '@type': 'RealEstateAgent',
        name: 'House & Life',
        url: siteOrigin,
        telephone: '+84905777594',
        areaServed: { '@type': 'City', name: 'Đà Nẵng' },
        sameAs: [zaloUrl, facebookUrl]
      }
    ];

    if (!selectedProperty) {
      const itemList = activeProperties.slice(0, 50).map((property, index) => ({
        '@type': 'ListItem',
        position: index + 1,
        name: property.title,
        url: `${siteOrigin}${getPropertyPath(property)}`
      }));
      schemas.push(
        {
          '@context': 'https://schema.org',
          '@type': 'CollectionPage',
          name: 'Danh sách bất động sản Đà Nẵng bán/cho thuê',
          description: seoDescription,
          url: `${siteOrigin}/`,
          mainEntity: {
            '@type': 'ItemList',
            numberOfItems: activeProperties.length,
            itemListElement: itemList
          }
        },
        ...(homeFaqs.length ? [buildFaqSchema(homeFaqs)] : [])
      );
    }

    if (selectedProperty) {
      schemas.push(
        {
          '@context': 'https://schema.org',
          '@type': 'BreadcrumbList',
          itemListElement: [
            { '@type': 'ListItem', position: 1, name: 'Trang chủ', item: `${siteOrigin}/` },
            { '@type': 'ListItem', position: 2, name: 'Bất động sản', item: `${siteOrigin}${LISTING_CATALOG_ROOT}` },
            { '@type': 'ListItem', position: 3, name: selectedProperty.title, item: canonicalUrl }
          ]
        },
        {
          '@context': 'https://schema.org',
          '@type': 'Product',
          name: selectedProperty.title,
          image: getPropertyGalleryUrls(selectedProperty),
          description: seoDescription,
          category: selectedProperty.type,
          url: canonicalUrl,
          offers: {
            '@type': 'Offer',
            url: canonicalUrl,
            priceCurrency: 'VND',
            price: Math.round(selectedProperty.price * 1_000_000_000),
            availability: 'https://schema.org/InStock'
          },
          additionalProperty: [
            { '@type': 'PropertyValue', name: 'Vị trí', value: selectedProperty.location },
            { '@type': 'PropertyValue', name: 'Diện tích', value: `${selectedProperty.area} m2` },
            { '@type': 'PropertyValue', name: 'Pháp lý', value: selectedProperty.legal_status }
          ]
        }
      );
    }

    return schemas;
  }, [activeProperties, canonicalUrl, selectedProperty, seoDescription, siteOrigin]);

  const handleContactSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(event.currentTarget);
    const name = String(formData.get('name') || '').trim();
    const phone = String(formData.get('phone') || '').trim();
    const budget = String(formData.get('budget') || '').trim();
    const area = String(formData.get('area') || '').trim();
    const note = String(formData.get('note') || '').trim();

    if (!name || !phone) {
      setContactStatus('Vui lòng nhập tên và số điện thoại.');
      return;
    }

    try {
      const response = await fetch('/api/public/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, phone, budget, area, note })
      });
      const json = await readJsonResponse(response);
      if (!json.data) json.message = '';
      if (!response.ok) {
        throw new Error(json.message || 'Không thể gửi thông tin liên hệ.');
      }
      setContactStatus('Đã nhận thông tin. Tư vấn viên sẽ liên hệ lại ngay.');
      form.reset();
    } catch (error) {
      setContactStatus(error instanceof Error ? error.message : 'Không thể gửi thông tin liên hệ. Anh/chị vui lòng gọi hotline hoặc Zalo.');
    }
  };

  const handleGuestSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const name = guestName.trim();
    const phone = guestPhone.trim();
    if (!name || !phone) {
      setGuestError('Vui lòng nhập họ tên và số điện thoại để bắt đầu chat.');
      return;
    }

    try {
      const response = await fetch('/api/public/chat/guest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sessionId: chatSessionId, name, phone })
      });
      const json = await readJsonResponse(response);
      if (!response.ok) throw new Error(json.message || 'Không thể bắt đầu chat.');
      const profile = { sessionId: chatSessionId, name, phone };
      localStorage.setItem(PUBLIC_CHAT_GUEST_KEY, JSON.stringify(profile));
      setGuestProfile(profile);
      setGuestError('');
    } catch (error) {
      setGuestError(error instanceof Error ? error.message : 'Không thể bắt đầu chat.');
    }
  };

  const handleChatSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!guestProfile) {
      setGuestError('Vui lòng nhập họ tên và số điện thoại để bắt đầu chat.');
      return;
    }
    const message = chatInput.trim();
    if (!message || chatLoading) return;

    setChatMessages(prev => [...prev, { role: 'user', content: message }]);
    setChatInput('');
    setChatLoading(true);
    isAtBottomRef.current = true;
    window.setTimeout(() => scrollToBottom('smooth'), 30);

    try {
      const response = await fetch('/api/public/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, sessionId: chatSessionId })
      });
      const json = await readJsonResponse(response);
      if (!response.ok) {
        if (response.status === 403) {
          resetGuestProfile();
          setGuestError(json.message || 'Vui lòng nhập họ tên và số điện thoại để bắt đầu chat.');
          return;
        }
        if (response.status === 429) {
          setChatMessages(prev => [...prev, {
            role: 'model',
            content: json.message || 'Bạn gửi tin nhắn hơi nhanh, vui lòng đợi vài giây rồi thử lại nhé.'
          }]);
          return;
        }
        throw new Error(json.message || 'Không thể gửi tin nhắn.');
      }
      if (json.aiPaused) {
        return;
      }
      const answer = json.data || json.message || 'Em chưa trả lời được câu này, anh/chị để lại số điện thoại để tư vấn viên hỗ trợ.';
      if (answer) {
        setChatMessages(prev => [...prev, { role: 'model', content: answer }]);
      }
    } catch (error: any) {
      setChatMessages(prev => [...prev, {
        role: 'model',
        content: error?.message?.includes('quá nhanh')
          ? error.message
          : 'Kết nối AI đang bận. Anh/chị có thể bấm Zalo/Facebook để được tư vấn ngay.'
      }]);
    } finally {
      setChatLoading(false);
    }
  };

  const openProperty = (property: Property) => {
    listingsScrollTopRef.current = pageScrollRef.current?.scrollTop ?? 0;
    selectedPropertyIdRef.current = property.id;
    setSelectedProperty(property);
    setDetailViewCount(Number(property.public_view_count || 0));
    setGalleryIndex(0);
    navigate(getPropertyPath(property), { preventScrollReset: true });
    pageScrollRef.current?.scrollTo({ top: 0 });
  };

  const closeProperty = () => {
    selectedPropertyIdRef.current = null;
    setSelectedProperty(null);
    restoreListingsScrollRef.current = true;
    navigate(publicListingsPath, { preventScrollReset: true });
  };

  React.useEffect(() => {
    if (selectedProperty || !restoreListingsScrollRef.current) return;
    restoreListingsScrollRef.current = false;
    // setTimeout, not rAF: background tabs never fire animation frames.
    const timer = window.setTimeout(() => {
      pageScrollRef.current?.scrollTo({ top: listingsScrollTopRef.current });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [selectedProperty]);

  const openPropertyChat = () => {
    setChatOpen(true);
    if (selectedProperty) {
      setChatInput(`Tôi quan tâm tin "${selectedProperty.title}" tại ${selectedProperty.location}. Cho tôi biết thêm về giá và pháp lý.`);
    }
  };

  const applyProjectFilter = (projectName: string) => {
    setSelectedProject(projectName);
    document.getElementById('listings')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div ref={pageScrollRef} className="app-viewport overflow-y-auto overflow-x-hidden bg-slate-50 text-slate-950 app-scroll">
      <Helmet>
        <html lang="vi" />
        <title>{seoTitle}</title>
        <meta name="description" content={seoDescription} />
        <meta name="keywords" content={seoKeywords} />
        <link rel="canonical" href={canonicalUrl} />
        <meta property="og:locale" content="vi_VN" />
        <meta property="og:type" content={selectedProperty ? 'product' : 'website'} />
        <meta property="og:site_name" content="House & Life" />
        <meta property="og:url" content={canonicalUrl} />
        <meta property="og:title" content={seoTitle} />
        <meta property="og:description" content={seoDescription} />
        <meta property="og:image" content={seoImage} />
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:title" content={seoTitle} />
        <meta name="twitter:description" content={seoDescription} />
        <meta name="twitter:image" content={seoImage} />
        <script type="application/ld+json">{JSON.stringify(structuredData)}</script>
      </Helmet>

      <PublicHeader />

      {!selectedProperty && (
      <main id="main-content" className="public-shell">
        <section className="hero-investment">
          <picture>
            <source
              type="image/avif"
              srcSet="/hero-da-nang-900.avif 900w, /hero-da-nang-1600.avif 1600w"
              sizes="100vw"
            />
            <source
              type="image/webp"
              srcSet="/hero-da-nang-900.webp 900w, /hero-da-nang-1600.webp 1600w"
              sizes="100vw"
            />
            <img
              src="/hero-da-nang.jpg"
              alt="Cảnh quan Đà Nẵng — Nam Đà Nẵng và ven biển"
              width={1600}
              height={1000}
              fetchPriority="high"
              loading="eager"
              decoding="async"
              className="absolute inset-0 h-full w-full object-cover"
            />
          </picture>
          <div className="hero-investment__overlay" />
          <div className="relative mx-auto flex max-w-7xl flex-col justify-center px-4 py-9 md:py-12">
            <div className="max-w-2xl">
              <h1 className="heading-hero">
                Nhà phố &amp; đất nền Nam Hòa Xuân, Đà Nẵng
              </h1>
              <p className="mt-3 max-w-xl text-sm leading-6 text-invest-muted md:text-base">
                {loading
                  ? 'Đang tải danh sách bất động sản…'
                  : `${activeProperties.length} sản phẩm đang bán và cho thuê, cập nhật giá và pháp lý mỗi ngày.`}
              </p>
              <form
                onSubmit={event => {
                  event.preventDefault();
                  document.getElementById('listings')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }}
                className="mt-5 flex max-w-xl gap-2"
              >
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
                  <input
                    value={searchQuery}
                    onChange={event => setSearchQuery(event.target.value)}
                    placeholder="Khu vực, dự án, loại hình..."
                    aria-label="Tìm bất động sản"
                    className="w-full rounded-lg border border-slate-200 bg-white py-2.5 pl-10 pr-3 text-sm outline-none focus:border-invest-cta"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-invest-cta px-4 py-2.5 text-sm font-bold text-white hover:bg-invest-cta-hover"
                >
                  Tìm
                </button>
              </form>
              <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
                <Link
                  to={resolveQuickPostEntryPath()}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-invest-cta px-3 py-1.5 font-bold text-white hover:bg-invest-cta-hover"
                >
                  <Plus className="h-4 w-4" />
                  Đăng tin BĐS
                </Link>
                <a href="#listings" className="inline-flex min-h-8 items-center py-1 font-bold text-invest-blue hover:underline">
                  Xem tất cả BĐS
                </a>
                <a href="#contact" className="inline-flex min-h-8 items-center py-1 font-semibold text-invest-blue hover:underline">
                  Tư vấn miễn phí
                </a>
              </div>
            </div>
          </div>
        </section>

        <section id="listings" className="mx-auto max-w-7xl px-4 py-16">
          <div className="mb-6 space-y-3">
            <h2 className="text-2xl font-extrabold text-slate-950 sm:text-3xl">BĐS mới nhất</h2>
            <div className="flex flex-wrap items-center gap-1.5">
              <div
                className="inline-flex h-10 shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white p-1"
                role="group"
                aria-label="Kiểu hiển thị"
              >
                <button
                  type="button"
                  onClick={() => setListingView('list')}
                  aria-pressed={listingViewMode === 'list'}
                  title="Xem dạng danh sách"
                  className={`inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-xs font-bold transition ${
                    listingViewMode === 'list'
                      ? 'bg-invest-blue text-white'
                      : 'text-slate-600 hover:text-invest-blue'
                  }`}
                >
                  <List className="h-4 w-4" />
                  <span className="hidden sm:inline">Danh sách</span>
                </button>
                <button
                  type="button"
                  onClick={() => setListingView('grid')}
                  aria-pressed={listingViewMode === 'grid'}
                  title="Xem dạng lưới"
                  className={`inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-xs font-bold transition ${
                    listingViewMode === 'grid'
                      ? 'bg-invest-blue text-white'
                      : 'text-slate-600 hover:text-invest-blue'
                  }`}
                >
                  <LayoutGrid className="h-4 w-4" />
                  <span className="hidden sm:inline">Lưới</span>
                </button>
              </div>
              <div className="relative min-w-[9rem] flex-1 sm:w-40 sm:flex-none">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  value={searchQuery}
                  onChange={event => setSearchQuery(event.target.value)}
                  placeholder="Tìm vị trí, tiêu đề..."
                  className="h-10 w-full rounded-lg border border-slate-200 bg-white pl-10 pr-3 text-sm outline-none focus:border-invest-cta"
                />
              </div>
              <select
                value={selectedTransactionType}
                onChange={event => setSelectedTransactionType(event.target.value)}
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                <option value="all">Bán / Cho thuê</option>
                {TRANSACTION_TYPES.map(type => (
                  <option key={type} value={type}>{type}</option>
                ))}
              </select>
              <select
                value={selectedType}
                onChange={event => setSelectedType(event.target.value)}
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                <option value="all">Tất cả loại hình</option>
                {propertyTypes.map(type => (
                  <option key={type} value={type}>{type}</option>
                ))}
              </select>
              <select
                value={selectedMarketZone}
                onChange={event => setSelectedMarketZone(event.target.value)}
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                <option value="all">Tất cả khu vực</option>
                {marketZones.map(zone => (
                  <option key={zone.value} value={zone.value}>{zone.label}</option>
                ))}
              </select>
              <select
                value={selectedProject}
                onChange={event => setSelectedProject(event.target.value)}
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                <option value="all">Tất cả dự án</option>
                {projectFilterOptions.map(project => (
                  <option key={project} value={project}>{project}</option>
                ))}
              </select>
              <select
                value={selectedPriceRange}
                onChange={event => setSelectedPriceRange(event.target.value)}
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                {PRICE_RANGES.map(range => (
                  <option key={range.value} value={range.value}>{range.label}</option>
                ))}
              </select>
              <select
                value={selectedAreaRange}
                onChange={event => setSelectedAreaRange(event.target.value)}
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                {AREA_RANGES.map(range => (
                  <option key={range.value} value={range.value}>{range.label}</option>
                ))}
              </select>
              <select
                value={sortMode}
                onChange={event => setSortMode(event.target.value as ListingSortMode)}
                aria-label="Sắp xếp kết quả"
                className="h-10 min-w-[8.5rem] max-w-[9rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 text-sm outline-none focus:border-invest-cta sm:flex-none"
              >
                {SORT_OPTIONS.map(option => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </div>
          </div>

          {loading ? (
            <div className="rounded-xl border border-slate-200 bg-white px-6 py-12 text-center text-sm text-slate-500">
              Đang tải danh sách bất động sản…
            </div>
          ) : paginatedFilteredProperties.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 bg-white px-6 py-12 text-center text-sm text-slate-500">
              Chưa có BĐS phù hợp bộ lọc. Anh/chị thử bỏ bớt điều kiện hoặc xem toàn bộ danh sách.
            </div>
          ) : listingViewMode === 'list' ? (
            <div className="space-y-2">
              {paginatedFilteredProperties.map((property, index) => (
                <PropertyListRow
                  key={property.id}
                  property={property}
                  onSelect={openProperty}
                  viewCount={getPropertyViewCount(property)}
                  priorityLoad={safeListingPage === 1 && index === 0}
                  saved={savedIds.includes(property.id)}
                  onToggleSave={toggleSavedProperty}
                />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
              {paginatedFilteredProperties.map((property, index) => (
                <PropertyCard
                  key={property.id}
                  property={property}
                  onSelect={openProperty}
                  viewCount={getPropertyViewCount(property)}
                  priorityLoad={safeListingPage === 1 && index === 0}
                  saved={savedIds.includes(property.id)}
                  onToggleSave={toggleSavedProperty}
                />
              ))}
            </div>
          )}

          <PaginationBar
            className="mt-8"
            page={safeListingPage}
            pageSize={listingPageSize}
            totalItems={sortedFilteredProperties.length}
            onPageChange={setListingPage}
          />

          <div className="mt-6 text-center">
            <Link
              to={buildListingPath(null, filters)}
              className="inline-flex min-h-11 items-center py-1 text-sm font-bold text-invest-blue hover:underline"
            >
              Xem toàn bộ danh sách trên /bat-dong-san
            </Link>
          </div>

          {!loading && filteredProperties.length === 0 && (
            <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center text-slate-500">
              Chưa có sản phẩm phù hợp với bộ lọc hiện tại.
            </div>
          )}
        </section>

        <section id="projects" className="bg-white py-10">
          <div className="mx-auto max-w-7xl px-4">
            <div className="mb-5">
              <p className="text-xs font-bold uppercase tracking-wide text-invest-gold">Chuyên dự án</p>
              <h2 className="mt-1 text-2xl font-extrabold text-slate-950">Danh sách theo dự án</h2>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {projectGroups.map(([name, group]) => (
                <button
                  key={name}
                  type="button"
                  onClick={() => applyProjectFilter(name)}
                  className="flex min-h-14 items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-left transition-all hover:border-invest-gold/40 hover:bg-invest-gold-muted"
                >
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-invest-blue text-white">
                    <Building2 className="h-4 w-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-bold text-slate-950" title={name}>{name}</span>
                    <span className="block truncate text-xs text-slate-600">
                      {group.length} sản phẩm · <span className="font-bold text-invest-blue">Lọc theo dự án</span>
                    </span>
                  </span>
                </button>
              ))}
            </div>
          </div>
        </section>

        <section className="border-y border-slate-200 bg-white py-16" aria-labelledby="seo-guide-heading">
          <div className="mx-auto grid max-w-7xl gap-10 px-4 lg:grid-cols-[1.1fr_0.9fr]">
            <article>
              <p className="text-xs font-bold uppercase tracking-wide text-invest-gold">Kinh nghiệm tìm nhà đất</p>
              <h2 id="seo-guide-heading" className="mt-2 text-3xl font-extrabold text-slate-950">
                Tìm bất động sản phù hợp tại Đà Nẵng
              </h2>
              <p className="mt-5 leading-7 text-slate-600">
                Danh sách BĐS House & Life tập trung các loại hình nhà phố, đất nền Nam Hòa Xuân, căn hộ bán và cho thuê tại Đà Nẵng.
                Mỗi sản phẩm được trình bày rõ vị trí, mức giá, diện tích và tình trạng pháp lý để người mua
                dễ so sánh trước khi đặt lịch xem thực tế.
              </p>
              <p className="mt-4 leading-7 text-slate-600">
                Khi chọn bất động sản, nên xác định trước ngân sách, mục tiêu ở hay đầu tư, khu vực ưu tiên
                và yêu cầu pháp lý. Đội ngũ tư vấn sẽ dựa trên các tiêu chí này để lọc danh sách sát nhu cầu,
                hạn chế mất thời gian xem những sản phẩm không phù hợp.
              </p>
            </article>
            <div>
              <h2 className="text-2xl font-extrabold text-slate-950">Câu hỏi thường gặp</h2>
              <div className="mt-5 space-y-4">
                {homeFaqs.map(faq => (
                  <details key={faq.question} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                    <summary className="cursor-pointer font-bold text-slate-950">{faq.question}</summary>
                    <p className="mt-3 text-sm leading-6 text-slate-600">{faq.answer}</p>
                  </details>
                ))}
              </div>
            </div>
          </div>
        </section>

        <TrustSignalsSection />

        <SocialProof />

        <section id="contact" className="section-alt border-t border-invest-border py-16">
          <div className="mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 lg:grid-cols-[0.9fr_1.1fr]">
            <div>
              <p className="label-section">Nhà đầu tư trung và dài hạn</p>
              <h2 className="heading-section mt-2">Nhận danh sách cơ hội đầu tư Nam Đà Nẵng</h2>
              <p className="text-body mt-4 max-w-xl text-invest-muted">
                Báo cáo thị trường 2026, khung 20 nhóm cơ hội và bản đồ đầu tư — miễn phí sau khi để lại thông tin.
              </p>
              <Link
                to="/tai-lieu-dau-tu"
                className="mt-4 inline-flex min-h-11 items-center text-sm font-bold text-invest-cta hover:underline"
              >
                Xem tài liệu đầu tư →
              </Link>
              <div className="mt-8 grid gap-3 text-sm">
                <a href={`tel:${phoneNumber}`} onClick={() => trackPhoneClick('contact_section')} className="flex min-h-11 items-center gap-3 text-invest-text">
                  <Phone className="h-5 w-5 text-invest-blue" />
                  {phoneNumber}
                </a>
                <a href={zaloUrl} onClick={() => trackZaloClick('contact_section')} className="flex min-h-11 items-center gap-3 text-invest-text">
                  <MessageCircle className="h-5 w-5 text-blue-600" />
                  Zalo tư vấn nhanh
                </a>
                <a href={facebookUrl} onClick={() => trackMessengerClick('contact_section')} className="flex min-h-11 items-center gap-3 text-invest-text">
                  <Facebook className="h-5 w-5 text-sky-600" />
                  Facebook Messenger
                </a>
              </div>
            </div>

            <div className="min-w-0">
            <React.Suspense fallback={<div className="h-48 animate-pulse rounded-lg bg-slate-100" aria-hidden />}>
              <MultiStepInvestorForm source="homepage_contact" />
            </React.Suspense>
            </div>
          </div>
        </section>
      </main>
      )}

      <FloatingContactRail hidden={chatOpen || !!selectedProperty} trackingSource="listings_floating" />

      {!selectedProperty && (
      <div
        data-mobile-floating={chatOpen ? undefined : 'true'}
        className={`fixed z-50 ${
          chatOpen
            ? 'bottom-4 left-3 right-3 sm:bottom-5 sm:left-auto sm:right-5 sm:w-[min(380px,calc(100vw-24px))]'
            : 'bottom-[calc(env(safe-area-inset-bottom)+0.75rem)] right-3'
        }`}
      >
        {chatOpen ? (
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between bg-slate-950 px-4 py-3 text-white">
              <div className="flex items-center gap-2">
                <Bot className="h-5 w-5 text-invest-gold" />
                <div>
                  <div className="text-sm font-bold">Lily AI tư vấn bán hàng</div>
                  <div className="text-xs text-slate-400">Trả lời theo danh sách BĐS bán/cho thuê</div>
                </div>
              </div>
              <button type="button" onClick={() => setChatOpen(false)} className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white">
                <X className="h-4 w-4" />
              </button>
            </div>
            {!guestProfileReady ? (
              <div className="space-y-3 bg-slate-50 p-4 text-center text-sm text-slate-500">
                Đang tải thông tin chat...
              </div>
            ) : !guestProfile ? (
              <form onSubmit={handleGuestSubmit} className="space-y-3 bg-slate-50 p-4">
                <div>
                  <div className="text-sm font-bold text-slate-950">Thông tin nhanh trước khi chat</div>
                  <p className="mt-1 text-xs leading-5 text-slate-500">Anh/chị nhập họ tên và số điện thoại để bên em lưu lại nhu cầu và hỗ trợ xuyên suốt.</p>
                </div>
                <input
                  value={guestName}
                  onChange={event => setGuestName(event.target.value)}
                  placeholder="Họ tên"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-invest-cta"
                />
                <input
                  value={guestPhone}
                  onChange={event => setGuestPhone(event.target.value)}
                  placeholder="Số điện thoại / Zalo"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-invest-cta"
                />
                {guestError && <div className="rounded-lg bg-invest-gold-muted px-3 py-2 text-xs text-invest-blue">{guestError}</div>}
                <button type="submit" className="w-full rounded-lg bg-invest-cta px-4 py-2.5 text-sm font-bold text-white hover:bg-invest-cta-hover">
                  Bắt đầu chat
                </button>
              </form>
            ) : (
            <>
            <div className="flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-2 text-xs text-slate-600">
              <span className="truncate">{guestProfile.name} · {guestProfile.phone}</span>
              <button
                type="button"
                onClick={resetGuestProfile}
                className="shrink-0 font-semibold text-invest-gold hover:text-invest-cta-hover"
              >
                Đổi thông tin
              </button>
            </div>
            <div
              ref={chatScrollRef}
              onScroll={handleChatScroll}
              className="h-[50vh] max-h-80 min-h-64 space-y-3 overflow-y-auto bg-slate-50 p-4 app-scroll"
            >
              {chatMessages.map((message, index) => (
                <div key={`${message.role}-${index}`} className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div className={`max-w-[82%] rounded-lg px-3 py-2 text-sm leading-6 ${
                    message.role === 'user' ? 'bg-invest-cta text-white' : 'bg-white text-slate-700 border border-slate-200'
                  }`}>
                    {message.role === 'model' ? (
                      <MarkdownContent
                        content={message.content}
                        compact
                        className="break-words [&_h3]:mt-3 [&_h3]:border-t [&_h3]:border-slate-100 [&_h3]:pt-3 [&_h3:first-child]:mt-0 [&_h3:first-child]:border-0 [&_h3:first-child]:pt-0 [&_li]:my-1"
                      />
                    ) : message.content}
                  </div>
                </div>
              ))}
              {chatLoading && (
                <div className="flex justify-start">
                  <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-500">
                    Lily đang trả lời...
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>
            <form onSubmit={handleChatSubmit} className="flex gap-2 border-t border-slate-200 bg-white p-3">
              <input
                value={chatInput}
                onChange={event => setChatInput(event.target.value)}
                placeholder="Hỏi giá, vị trí, pháp lý..."
                className="min-w-0 flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-invest-cta"
              />
              <button type="submit" disabled={chatLoading} className="rounded-lg bg-invest-cta px-3 py-2 text-white disabled:opacity-50">
                <Send className="h-4 w-4" />
              </button>
            </form>
            </>
            )}
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setChatOpen(true)}
            className="ml-auto flex items-center gap-2 rounded-full bg-slate-950 px-4 py-3 text-sm font-bold text-white shadow-xl"
          >
            <Bot className="h-5 w-5 text-invest-gold" />
            Tư vấn bán hàng
          </button>
        )}
      </div>
      )}

      {selectedProperty && (
        <>
        <main id="main-content" className="bg-slate-100" aria-label="Chi tiết bất động sản">
          <div key={selectedProperty.id} className="mx-auto w-full max-w-6xl overflow-hidden bg-white pb-24 shadow-sm sm:my-6 sm:rounded-xl lg:pb-0">
            <nav
              aria-label="Breadcrumb"
              className="flex items-center gap-1 overflow-x-auto border-b border-slate-200 px-4 py-3 text-sm sm:px-6"
            >
              <Link to="/" className="shrink-0 font-semibold text-invest-blue hover:underline">
                Trang chủ
              </Link>
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden />
              <button
                type="button"
                onClick={closeProperty}
                className="shrink-0 font-semibold text-invest-blue hover:underline"
              >
                Danh sách BĐS
              </button>
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden />
              {pillarBacklink && (
                <>
                  <Link
                    to={pillarBacklink.path}
                    className="shrink-0 font-semibold text-invest-blue hover:underline"
                  >
                    {pillarBacklink.title}
                  </Link>
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden />
                </>
              )}
              <span className="truncate font-semibold text-slate-800" aria-current="page">
                {getDisplayTitle(selectedProperty)}
              </span>
            </nav>
            {(() => {
              const saleStatus = selectedProperty.sale_status || 'available';
              const isDuplicate = selectedProperty.dedupe?.status === 'duplicate';
              if (!isDuplicate && !['sold', 'deposited', 'expired'].includes(saleStatus)) return null;
              const label = saleStatus === 'sold'
                ? 'Tin đã bán'
                : saleStatus === 'deposited'
                  ? 'Tin đã cọc'
                  : saleStatus === 'expired'
                    ? 'Tin đã hết hạn'
                    : 'Tin trùng nguồn hàng';
              return (
                <div className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900 sm:px-6">
                  <strong>{label}.</strong>{' '}
                  {isDuplicate
                    ? 'Tin này được gộp nội bộ cho cùng một tài sản; dữ liệu sale và nguồn hàng vẫn được giữ.'
                    : 'Tin không còn giao dịch. Xem các bất động sản tương tự bên dưới.'}
                  {detailFallback?.canonicalPath && (
                    <Link to={detailFallback.canonicalPath} className="ml-1 font-semibold underline">
                      Xem tin chính
                    </Link>
                  )}
                </div>
              );
            })()}
            <div className="relative flex h-[62vh] max-h-[680px] min-h-[280px] items-center justify-center overflow-hidden bg-slate-950 sm:aspect-[16/9] sm:h-auto">
              <button
                type="button"
                onClick={() => setLightboxOpen(true)}
                title="Phóng to ảnh"
                className="group block h-full w-full cursor-zoom-in"
              >
                <img
                  src={getPropertyThumbnailUrl(selectedProperty, galleryIndex, { width: 1280, format: 'webp' })}
                  srcSet={getPropertyThumbnailSrcSet(selectedProperty, galleryIndex, [640, 960, 1280, 1600])}
                  sizes="(max-width: 1024px) 100vw, 60vw"
                  alt={selectedProperty.title}
                  width={1280}
                  height={853}
                  decoding="async"
                  className="block h-full w-full object-contain"
                />
                <span className="pointer-events-none absolute right-4 top-4 inline-flex items-center gap-1 rounded-md bg-black/50 px-2 py-1 text-xs font-semibold text-white opacity-0 transition group-hover:opacity-100">
                  <ZoomIn className="h-3.5 w-3.5" /> Phóng to
                </span>
              </button>
              {getPropertyGalleryUrls(selectedProperty).length > 0 && (
                <span className="pointer-events-none absolute bottom-4 right-4 rounded-md bg-black/60 px-2.5 py-1 text-xs font-semibold text-white">
                  {galleryIndex + 1} / {getPropertyGalleryUrls(selectedProperty).length}
                </span>
              )}
              {getPropertyGalleryUrls(selectedProperty).length > 1 && (
                <>
                  <button
                    type="button"
                    aria-label="Ảnh trước"
                    onClick={() => {
                      const urls = getPropertyGalleryUrls(selectedProperty);
                      setGalleryIndex(index => (index === 0 ? urls.length - 1 : index - 1));
                    }}
                    className="absolute left-4 top-1/2 -translate-y-1/2 rounded-lg bg-white/90 p-2 text-slate-900"
                  >
                    <ChevronLeft className="h-5 w-5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Ảnh sau"
                    onClick={() => {
                      const urls = getPropertyGalleryUrls(selectedProperty);
                      setGalleryIndex(index => (index + 1) % urls.length);
                    }}
                    className="absolute right-4 top-1/2 -translate-y-1/2 rounded-lg bg-white/90 p-2 text-slate-900"
                  >
                    <ChevronRight className="h-5 w-5" />
                  </button>
                </>
              )}
            </div>

            {getPropertyGalleryUrls(selectedProperty).length > 1 && (
              <div className="flex gap-2 overflow-x-auto border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
                {getPropertyGalleryUrls(selectedProperty).map((url, index) => (
                  <button
                    key={`${url}-${index}`}
                    type="button"
                    onClick={() => setGalleryIndex(index)}
                    aria-label={`Xem ảnh ${index + 1}`}
                    aria-pressed={galleryIndex === index}
                    className={`h-14 w-20 shrink-0 overflow-hidden rounded-md border-2 transition sm:h-16 sm:w-24 ${
                      galleryIndex === index
                        ? 'border-invest-blue ring-2 ring-invest-blue/20'
                        : 'border-transparent opacity-70 hover:opacity-100'
                    }`}
                  >
                    <img
                      src={getPropertyThumbnailUrl(selectedProperty, index, { width: 192, format: 'webp' })}
                      alt={`${selectedProperty.title} - ảnh ${index + 1}`}
                      width={192}
                      height={128}
                      loading="lazy"
                      decoding="async"
                      className="h-full w-full object-cover"
                    />
                  </button>
                ))}
              </div>
            )}

            {lightboxOpen && (
              <div
                role="dialog"
                aria-modal="true"
                aria-label="Ảnh bất động sản"
                className="fixed inset-0 z-[120] flex items-center justify-center bg-black/90 p-4"
                onClick={() => setLightboxOpen(false)}
              >
                <button
                  type="button"
                  aria-label="Đóng ảnh"
                  onClick={() => setLightboxOpen(false)}
                  className="absolute right-4 top-4 rounded-lg bg-white/90 p-2 text-slate-900"
                >
                  <X className="h-5 w-5" />
                </button>
                {getPropertyGalleryUrls(selectedProperty).length > 0 && (
                  <span className="absolute left-4 top-4 rounded-md bg-white/90 px-2.5 py-1 text-xs font-semibold text-slate-900">
                    {galleryIndex + 1} / {getPropertyGalleryUrls(selectedProperty).length}
                  </span>
                )}
                {(() => {
                  const urls = getPropertyGalleryUrls(selectedProperty);
                  if (urls.length <= 1) return null;
                  return (
                    <>
                      <button
                        type="button"
                        aria-label="Ảnh trước"
                        onClick={event => {
                          event.stopPropagation();
                          setGalleryIndex(index => (index === 0 ? urls.length - 1 : index - 1));
                        }}
                        className="absolute left-4 top-1/2 -translate-y-1/2 rounded-lg bg-white/90 p-2 text-slate-900"
                      >
                        <ChevronLeft className="h-5 w-5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Ảnh sau"
                        onClick={event => {
                          event.stopPropagation();
                          setGalleryIndex(index => (index + 1) % urls.length);
                        }}
                        className="absolute right-4 top-1/2 -translate-y-1/2 rounded-lg bg-white/90 p-2 text-slate-900"
                      >
                        <ChevronRight className="h-5 w-5" />
                      </button>
                    </>
                  );
                })()}
                <img
                  src={getPropertyGalleryUrls(selectedProperty)[galleryIndex] || getPropertyThumbnailUrl(selectedProperty, galleryIndex, { width: 1600, format: 'webp' })}
                  alt={`${selectedProperty.title} - ảnh ${galleryIndex + 1}`}
                  className="max-h-full max-w-full object-contain"
                  onClick={event => event.stopPropagation()}
                />
              </div>
            )}

            <div className="grid gap-6 p-4 sm:p-6 lg:grid-cols-[1fr_320px] lg:gap-8">
              <div>
                <div className="mb-4 flex flex-wrap items-center gap-2">
                  <span className="rounded-md bg-invest-cta px-2.5 py-1 text-xs font-bold text-white">{getTransactionType(selectedProperty)}</span>
                  <span className="rounded-md bg-invest-gold-muted px-2.5 py-1 text-xs font-bold text-invest-blue">{selectedProperty.type}</span>
                  <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-bold text-slate-700">{selectedProperty.legal_status}</span>
                  <span className="inline-flex items-center gap-1 rounded-md bg-sky-50 px-2.5 py-1 text-xs font-bold text-sky-700">
                    <Eye className="h-3.5 w-3.5" />
                    {detailViewCount.toLocaleString('vi-VN')} lượt xem
                  </span>
                  <button
                    type="button"
                    onClick={() => toggleSavedProperty(selectedProperty)}
                    aria-pressed={savedIds.includes(selectedProperty.id)}
                    className={`ml-auto inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-bold transition ${
                      savedIds.includes(selectedProperty.id)
                        ? 'border-rose-200 bg-rose-50 text-rose-600'
                        : 'border-slate-200 bg-white text-slate-600 hover:border-rose-200 hover:text-rose-600'
                    }`}
                  >
                    <Heart className={`h-3.5 w-3.5 ${savedIds.includes(selectedProperty.id) ? 'fill-current' : ''}`} />
                    {savedIds.includes(selectedProperty.id) ? 'Đã lưu' : 'Lưu tin'}
                  </button>
                </div>
                <h2 className="text-2xl font-extrabold text-slate-950 sm:text-3xl">{getDisplayTitle(selectedProperty)}</h2>
                {getDisplayLocation(selectedProperty) && (
                  <p className="mt-3 flex items-center gap-2 text-slate-600">
                    <MapPin className="h-4 w-4 text-invest-gold" />
                    {getDisplayLocation(selectedProperty)}
                  </p>
                )}
                <MarkdownContent
                  content={selectedProperty.rich_description || selectedProperty.description}
                  className="mt-5 text-base text-slate-700"
                />
                <div className="mt-6 flex flex-wrap gap-2">
                  {(selectedProperty.selling_points || []).map(point => (
                    <span key={point} className="inline-flex items-center gap-1.5 rounded-md bg-emerald-50 px-3 py-1.5 text-sm font-semibold text-emerald-700">
                      <CheckCircle2 className="h-4 w-4" />
                      {point}
                    </span>
                  ))}
                </div>
              </div>

              <aside className="rounded-lg border border-slate-200 bg-slate-50 p-5">
                <div className="text-sm text-slate-500">{getTransactionType(selectedProperty) === 'Cho thuê' ? 'Giá thuê' : 'Giá bán'}</div>
                <div className="mt-1 text-3xl font-extrabold text-invest-gold">{formatPrice(selectedProperty.price, selectedProperty.transaction_type)}</div>
                {formatPricePerM2(selectedProperty) ? (
                  <div className="mt-1 text-sm font-semibold text-slate-600">
                    {formatPricePerM2(selectedProperty)}
                  </div>
                ) : null}

                {isBrokerProperty && listingAgent ? (
                  <div className="mt-5 rounded-lg border border-slate-200 bg-white p-3">
                    <div className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">Môi giới phụ trách</div>
                    <AgentPublicCard agent={listingAgent} compact className="border-0 bg-transparent p-0 shadow-none" />
                  </div>
                ) : (
                  <div className="mt-5 rounded-lg border border-slate-200 bg-white p-3">
                    <div className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">Liên hệ nhanh</div>
                    <div className="space-y-2">
                      <a
                        href="tel:0905777594"
                        onClick={() => trackPhoneClick('property_sidebar')}
                        className="flex items-center justify-between gap-3 rounded-lg bg-invest-gold-muted px-3 py-2.5 text-sm text-slate-800 transition hover:bg-invest-gold-muted"
                      >
                        <span className="inline-flex items-center gap-2 font-semibold">
                          <Phone className="h-4 w-4 text-invest-gold" />
                          Gọi Mr Linh
                        </span>
                        <span className="font-bold text-invest-blue">0905 777 594</span>
                      </a>
                      <a
                        href="tel:0984755258"
                        onClick={() => trackPhoneClick('property_sidebar')}
                        className="flex items-center justify-between gap-3 rounded-lg bg-invest-gold-muted px-3 py-2.5 text-sm text-slate-800 transition hover:bg-invest-gold-muted"
                      >
                        <span className="inline-flex items-center gap-2 font-semibold">
                          <Phone className="h-4 w-4 text-invest-gold" />
                          Gọi Ms Hằng
                        </span>
                        <span className="font-bold text-invest-blue">0984 755 258</span>
                      </a>
                      <a
                        href={zaloUrl}
                        target="_blank"
                        rel="noreferrer"
                        onClick={() => trackZaloClick('property_sidebar')}
                        className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2.5 text-sm font-bold text-white transition hover:bg-blue-700"
                      >
                        <MessageCircle className="h-4 w-4" />
                        Nhắn Zalo
                      </a>
                    </div>
                  </div>
                )}

                <a
                  href="#property-lead-form"
                  className="btn-cta mt-4 block w-full py-3 text-center text-sm"
                >
                  Đăng ký nhận bảng hàng
                </a>

                <div className="mt-3">
                  <PropertyShareButton property={selectedProperty} />
                </div>

                <div className="mt-5 grid grid-cols-2 gap-3 text-sm">
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-slate-500">Diện tích</div>
                    <div className="font-bold text-slate-950">{formatArea(selectedProperty.area) || 'Đang cập nhật'}</div>
                  </div>
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-slate-500">Hướng</div>
                    <div className="font-bold text-slate-950">{selectedProperty.direction || 'Đang cập nhật'}</div>
                  </div>
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-slate-500">Đường</div>
                    <div className="font-bold text-slate-950">{selectedProperty.road_width ? `${selectedProperty.road_width} m` : 'Đang cập nhật'}</div>
                  </div>
                  <div className="rounded-lg bg-white p-3">
                    <div className="text-slate-500">Pháp lý</div>
                    <div className="font-bold text-slate-950">{selectedProperty.legal_status || 'Đang cập nhật'}</div>
                  </div>
                </div>
              </aside>
            </div>

            <div id="property-lead-form" className="border-t border-slate-200 p-4 sm:p-6">
              <h3 className="text-xl font-extrabold text-slate-950">Đăng ký nhận bảng hàng</h3>
              <p className="mt-2 text-sm text-slate-600">Để lại thông tin để nhận bảng hàng và tư vấn chi tiết cho {getDisplayTitle(selectedProperty)}.</p>
              <div className="mt-4 max-w-xl">
                <LeadCaptureForm
                  source={`property:${selectedProperty.id}`}
                  submitLabel="Đăng ký nhận bảng hàng"
                />
              </div>
            </div>

            {hasGoogleMap(selectedProperty) && (
              <div className="border-t border-slate-200 p-4 sm:p-6">
                <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wide text-invest-gold">Google Map</p>
                    <h3 className="mt-1 text-xl font-extrabold text-slate-950">Vị trí bất động sản</h3>
                    <p className="mt-1 text-sm text-slate-600">{getDisplayLocation(selectedProperty)}</p>
                  </div>
                  <a
                    href={getGoogleMapLink(selectedProperty)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-bold text-slate-700 hover:border-invest-gold/40 hover:bg-invest-gold-muted hover:text-invest-blue"
                  >
                    Mở Google Map
                  </a>
                </div>
                <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
                  <iframe
                    title={`Google Map ${selectedProperty.title}`}
                    src={getGoogleMapUrl(selectedProperty)}
                    className="h-[320px] w-full border-0 sm:h-[420px]"
                    loading="lazy"
                    referrerPolicy="no-referrer-when-downgrade"
                  />
                </div>
              </div>
            )}

            {!!detailFallback?.similar.length && (
              <div className="border-t border-slate-200 p-4 sm:p-6">
                <h3 className="text-lg font-extrabold text-slate-950">Bất động sản tương tự</h3>
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {detailFallback.similar.map(similar => (
                    <Link
                      key={similar.id}
                      to={getPropertyPath(similar)}
                      className="group overflow-hidden rounded-xl border border-slate-200 bg-white transition hover:border-invest-gold/50 hover:shadow-md"
                    >
                      <img
                        src={getPropertyThumbnailUrl(similar, 0, { width: 640, format: 'webp' })}
                        alt={`${getDisplayTitle(similar)}${getDisplayLocation(similar) ? ` — ${getDisplayLocation(similar)}` : ''}`}
                        className="h-36 w-full object-cover"
                        loading="lazy"
                      />
                      <div className="space-y-1 p-3">
                        <p className="line-clamp-2 text-sm font-bold text-slate-900 group-hover:text-invest-blue">{getDisplayTitle(similar)}</p>
                        <p className="text-sm font-bold text-rose-600">{formatPrice(similar.price || 0, similar.transaction_type)}</p>
                        <p className="text-xs text-slate-500">
                          {formatArea(similar.area) || '--'} · {getDisplayLocation(similar) || similar.project_name || '--'}
                        </p>
                      </div>
                    </Link>
                  ))}
                </div>
              </div>
            )}

            {!detailFallback?.similar.length && similarProperties.length > 0 && (
              <div className="border-t border-slate-200 p-4 sm:p-6">
                <h3 className="text-lg font-extrabold text-slate-950">Bất động sản liên quan</h3>
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {similarProperties.map(similar => (
                    <Link
                      key={similar.id}
                      to={getPropertyPath(similar)}
                      className="group overflow-hidden rounded-xl border border-slate-200 bg-white transition hover:border-invest-gold/50 hover:shadow-md"
                    >
                      <img
                        src={getPropertyThumbnailUrl(similar, 0, { width: 640, format: 'webp' })}
                        alt={`${getDisplayTitle(similar)}${getDisplayLocation(similar) ? ` — ${getDisplayLocation(similar)}` : ''}`}
                        className="h-36 w-full object-cover"
                        loading="lazy"
                      />
                      <div className="space-y-1 p-3">
                        <p className="line-clamp-2 text-sm font-bold text-slate-900 group-hover:text-invest-blue">{getDisplayTitle(similar)}</p>
                        <p className="text-sm font-bold text-invest-blue">{formatPrice(similar.price || 0, similar.transaction_type)}</p>
                        <p className="text-xs text-slate-500">
                          {formatArea(similar.area) || '--'} · {getDisplayLocation(similar) || similar.project_name || '--'}
                        </p>
                      </div>
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>
        </main>

        <div
          className="fixed inset-x-0 bottom-0 z-[80] border-t border-slate-200 bg-white/95 shadow-[0_-4px_24px_rgba(15,23,42,0.12)] backdrop-blur lg:hidden"
          style={{ paddingBottom: 'max(0.5rem, env(safe-area-inset-bottom))' }}
        >
          <div className="mx-auto grid max-w-5xl grid-cols-4 gap-2 px-3 pt-2">
            <a
              href={isBrokerProperty && brokerPhoneClean ? `tel:${brokerPhoneClean}` : "tel:0905777594"}
              onClick={() => trackPhoneClick('property_mobile_bar')}
              className="flex min-h-[52px] flex-col items-center justify-center rounded-xl bg-slate-950 px-2 py-2 text-center text-[11px] font-bold leading-tight text-white"
            >
              <Phone className="mb-0.5 h-4 w-4" />
              Gọi {isBrokerProperty && listingAgent?.name ? listingAgent.name.split(' ').slice(-1)[0] : 'Tư vấn'}
            </a>
            <a
              href={isBrokerProperty && brokerPhoneClean ? brokerZaloUrl : zaloUrl}
              target="_blank"
              rel="noreferrer"
              onClick={() => trackZaloClick('property_mobile_bar')}
              className="flex min-h-[52px] flex-col items-center justify-center rounded-xl bg-blue-600 px-2 py-2 text-center text-[11px] font-bold leading-tight text-white"
            >
              <MessageCircle className="mb-0.5 h-4 w-4" />
              Zalo
            </a>
            <a
              href="#property-lead-form"
              className="flex min-h-[52px] flex-col items-center justify-center rounded-xl bg-invest-cta px-2 py-2 text-center text-[11px] font-bold leading-tight text-white"
            >
              Bảng hàng
            </a>
            <PropertyShareCompactButton
              property={selectedProperty}
              className="flex min-h-[52px] w-full flex-col items-center justify-center rounded-xl bg-slate-700 px-2 py-2 text-[11px] font-bold leading-tight text-white"
            />
          </div>
        </div>
        </>
      )}

      <PublicSiteFooter />
    </div>
  );
}
