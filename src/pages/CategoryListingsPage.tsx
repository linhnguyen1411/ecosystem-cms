import React, { useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useLocation, useParams } from 'react-router-dom';
import { Heart } from 'lucide-react';

import { Property } from '../types';
import { getPublicPropertySlug } from '../utils/propertyShare';
import { getPropertyThumbnailSrcSet, getPropertyThumbnailUrl } from '../utils/propertyImage';
import {
  formatArea,
  formatPrice,
  formatPricePerM2,
  getDisplayLocation,
  getDisplayTitle,
} from '../utils/propertyDisplay';
import { sortByPropertyRecency } from '../utils/propertySort';
import SeoHead from '../components/seo/SeoHead';
import Breadcrumbs from '../components/seo/Breadcrumbs';
import LeadCaptureForm from '../components/LeadCaptureForm';
import PaginationBar from '../components/common/PaginationBar';
import { getPageMetaByPath } from '../seo/pageMeta';
import { buildBreadcrumbSchema, buildDefaultPageSchemas, buildFaqSchema } from '../seo/schemas';
import { lookupFaqsForSeoPath } from '../seo/publishing';
import { PRIMARY_CTA, getSiteOrigin } from '../seo/siteConfig';
import {
  DEFAULT_MARKET_ZONES,
  getPropertyProjectLabel,
  type MarketZoneOption,
} from '../seo/propertyCatalog';
import {
  AREA_RANGES,
  EMPTY_LISTING_FILTERS,
  LISTING_CATALOG_ROOT,
  PRICE_RANGES,
  applyListingFilters,
  rankBySearchRelevance,
  buildListingPath,
  collectCanonicalTypes,
  getListingCategoryPath,
  getListingAreaLabel,
  getListingAreaOptions,
  getListingFacet,
  getListingFacetFromPath,
  getTransactionType,
  useListingPageSize,
  useListingUrlState,
} from '../features/listings';

interface CategoryListingsPageProps {
  /** When rendered from a top-level SEO hub route */
  forcedFacetSlug?: string;
}

const SAVED_PROPERTIES_KEY = 'public-saved-properties';

const SORT_OPTIONS = [
  { value: 'newest', label: 'Mới nhất' },
  { value: 'price-asc', label: 'Giá thấp → cao' },
  { value: 'price-desc', label: 'Giá cao → thấp' },
  { value: 'area-desc', label: 'Diện tích lớn nhất' },
] as const;

type SortMode = (typeof SORT_OPTIONS)[number]['value'];

function readSavedIds(): string[] {
  try {
    const raw = localStorage.getItem(SAVED_PROPERTIES_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

export default function CategoryListingsPage({ forcedFacetSlug }: CategoryListingsPageProps = {}) {
  const location = useLocation();
  const { facet: facetSlugParam } = useParams<{ facet?: string }>();
  const facetFromPath = getListingFacetFromPath(location.pathname);
  const facetSlug = forcedFacetSlug || facetFromPath?.slug || facetSlugParam;
  const facet = getListingFacet(facetSlug);

  if ((facetSlugParam || forcedFacetSlug) && !facet && !facetFromPath) {
    return <Navigate to={LISTING_CATALOG_ROOT} replace />;
  }

  const categoryPath = getListingCategoryPath(facet, facetSlug);

  // Nested /bat-dong-san/:facet → canonical SEO hub when configured
  if (
    facet?.seoPath &&
    location.pathname.replace(/\/+$/, '') === `${LISTING_CATALOG_ROOT}/${facet.slug}`
  ) {
    return <Navigate to={facet.seoPath} replace />;
  }

  const [properties, setProperties] = useState<Property[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [marketZones, setMarketZones] = useState<MarketZoneOption[]>(DEFAULT_MARKET_ZONES);
  const [sortMode, setSortMode] = useState<SortMode>('newest');
  const [savedIds, setSavedIds] = useState<string[]>(() => readSavedIds());
  const toggleSaved = (propertyId: string) => {
    setSavedIds(prev => {
      const next = prev.includes(propertyId) ? prev.filter(id => id !== propertyId) : [...prev, propertyId];
      try {
        localStorage.setItem(SAVED_PROPERTIES_KEY, JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  };
  const { filters, setFilters, resetFilters } = useListingUrlState();
  const pageSize = useListingPageSize(3);
  const hasActiveFilters =
    filters.q !== EMPTY_LISTING_FILTERS.q ||
    filters.type !== EMPTY_LISTING_FILTERS.type ||
    filters.transaction !== EMPTY_LISTING_FILTERS.transaction ||
    filters.price !== EMPTY_LISTING_FILTERS.price ||
    filters.area !== EMPTY_LISTING_FILTERS.area ||
    filters.project !== EMPTY_LISTING_FILTERS.project ||
    filters.district !== EMPTY_LISTING_FILTERS.district ||
    filters.marketZone !== EMPTY_LISTING_FILTERS.marketZone ||
    filters.page !== EMPTY_LISTING_FILTERS.page;

  const meta = getPageMetaByPath(categoryPath) || getPageMetaByPath(LISTING_CATALOG_ROOT);
  const origin = getSiteOrigin();
  const breadcrumbs = [
    { name: 'Trang chủ', path: '/' },
    { name: 'Bất động sản', path: LISTING_CATALOG_ROOT },
    ...(facet
      ? [{ name: facet.label, path: categoryPath }]
      : []),
  ];

  useEffect(() => {
    let cancelled = false;
    fetch('/api/public/properties', { cache: 'no-store' })
      .then(r => r.json())
      .then(json => {
        if (cancelled) return;
        const list: Property[] = Array.isArray(json.data) ? json.data : [];
        setProperties(list);
        if (Array.isArray(json.meta?.marketZones) && json.meta.marketZones.length) {
          setMarketZones(json.meta.marketZones);
        }
        setLoaded(true);
      })
      .catch(() => {
        if (!cancelled) {
          setProperties([]);
          setLoaded(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const projectOptions = useMemo(() => {
    const fromData = Array.from(
      new Set(properties.map(p => getPropertyProjectLabel(p)).filter(Boolean)),
    ) as string[];
    return fromData.sort((a, b) => a.localeCompare(b, 'vi'));
  }, [properties]);

  const propertyTypes = useMemo(() => collectCanonicalTypes(properties), [properties]);

  const areaOptions = useMemo(() => {
    const options = getListingAreaOptions(properties);
    if (filters.district && !options.some(option => option.value === filters.district)) {
      return [...options, { value: filters.district, label: getListingAreaLabel(filters.district) }];
    }
    return options;
  }, [properties, filters.district]);

  const filtered = useMemo(() => {
    const base = sortByPropertyRecency(applyListingFilters(properties, filters, facet));
    if (sortMode === 'newest') return rankBySearchRelevance(base, filters.q);
    const sorted = [...base];
    if (sortMode === 'price-asc') sorted.sort((a, b) => (a.price || 0) - (b.price || 0));
    else if (sortMode === 'price-desc') sorted.sort((a, b) => (b.price || 0) - (a.price || 0));
    else if (sortMode === 'area-desc') sorted.sort((a, b) => (b.area || 0) - (a.area || 0));
    return sorted;
  }, [properties, filters, facet, sortMode]);

  const faqs = useMemo(() => lookupFaqsForSeoPath(categoryPath), [categoryPath]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(filters.page, totalPages);

  useEffect(() => {
    if (filters.page !== safePage) {
      setFilters({ page: safePage }, { resetPage: false, replace: true });
    }
  }, [filters.page, safePage, setFilters]);

  const paginated = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filtered.slice(start, start + pageSize);
  }, [filtered, safePage, pageSize]);

  const heading =
    facet?.label
    || meta?.title?.split('|')[0]?.trim()
    || 'Bất động sản Đà Nẵng';

  return (
    <>
      <SeoHead
        title={meta?.title || `${heading} | House & Life`}
        description={meta?.description || ''}
        path={categoryPath}
        noindex={hasActiveFilters}
        schemas={[
          ...buildDefaultPageSchemas(breadcrumbs, origin),
          buildBreadcrumbSchema(breadcrumbs, origin),
          ...(faqs.length ? [buildFaqSchema(faqs)] : []),
        ]}
      />
      <div className="mx-auto max-w-7xl px-4 py-10">
        <Breadcrumbs items={breadcrumbs} className="mb-6" />
        <div className="flex flex-col gap-8 lg:flex-row lg:items-start">
          <div className="min-w-0 flex-1">
            <h1 className="text-3xl font-extrabold text-slate-950">{heading}</h1>
            <p className="mt-3 text-slate-600">{meta?.description}</p>

            <div className="mt-6 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              <label className="block text-2xs font-semibold text-slate-500 sm:col-span-2">
                Từ khóa
                <input
                  type="search"
                  value={filters.q}
                  onChange={e => setFilters({ q: e.target.value }, { replace: true })}
                  placeholder="Dự án, đường, khu vực…"
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                />
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Loại hình
                <select
                  value={filters.type}
                  onChange={e => setFilters({ type: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  <option value="all">Tất cả loại hình</option>
                  {propertyTypes.map(type => (
                    <option key={type} value={type}>{type}</option>
                  ))}
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Hình thức
                <select
                  value={filters.transaction}
                  onChange={e => setFilters({ transaction: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  <option value="all">Bán / Cho thuê</option>
                  <option value="Bán">Bán</option>
                  <option value="Cho thuê">Cho thuê</option>
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Khu vực thị trường
                <select
                  value={filters.marketZone}
                  onChange={e => setFilters({ marketZone: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  <option value="all">Tất cả khu vực</option>
                  {marketZones.map(zone => (
                    <option key={zone.value} value={zone.value}>{zone.label}</option>
                  ))}
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Dự án
                <select
                  value={filters.project}
                  onChange={e => setFilters({ project: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  <option value="all">Tất cả dự án</option>
                  {projectOptions.map(project => (
                    <option key={project} value={project}>{project}</option>
                  ))}
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Khoảng giá
                <select
                  value={filters.price}
                  onChange={e => setFilters({ price: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  {PRICE_RANGES.map(item => (
                    <option key={item.value} value={item.value}>{item.label}</option>
                  ))}
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Diện tích
                <select
                  value={filters.area}
                  onChange={e => setFilters({ area: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  {AREA_RANGES.map(item => (
                    <option key={item.value} value={item.value}>{item.label}</option>
                  ))}
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Phường / Xã
                <select
                  value={filters.district}
                  onChange={e => setFilters({ district: e.target.value }, { replace: true })}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  <option value="">Tất cả phường/xã</option>
                  {areaOptions.map(area => (
                    <option key={area.value} value={area.value}>{area.label}</option>
                  ))}
                </select>
              </label>
              <label className="block text-2xs font-semibold text-slate-500">
                Sắp xếp
                <select
                  value={sortMode}
                  onChange={e => setSortMode(e.target.value as SortMode)}
                  aria-label="Sắp xếp kết quả"
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                >
                  {SORT_OPTIONS.map(option => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                onClick={() => {
                  resetFilters();
                  setSortMode('newest');
                }}
                className="self-end rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:border-invest-blue/30"
              >
                Xóa bộ lọc
              </button>
            </div>

            <div className="mt-4 flex flex-wrap gap-2 text-xs font-semibold">
              <Link
                to={buildListingPath()}
                className={`inline-flex min-h-11 items-center rounded-full border px-3 py-1 ${!facetSlug ? 'border-invest-blue bg-invest-blue text-white' : 'border-slate-200 text-slate-600 hover:border-invest-blue/40'}`}
              >
                Tất cả
              </Link>
              {(['can-ho', 'dat-nen', 'shophouse', 'nam-da-nang', 'mai-dang-chon', 'fpt-city', 'sun-symphony'] as const).map(slug => {
                const def = getListingFacet(slug);
                if (!def) return null;
                return (
                  <Link
                    key={slug}
                    to={getListingCategoryPath(def)}
                    className={`inline-flex min-h-11 items-center rounded-full border px-3 py-1 ${facetSlug === slug ? 'border-invest-blue bg-invest-blue text-white' : 'border-slate-200 text-slate-600 hover:border-invest-blue/40'}`}
                  >
                    {def.label}
                  </Link>
                );
              })}
            </div>

            <p className="mt-4 text-sm font-semibold text-slate-600">
              {loaded ? `${filtered.length} sản phẩm phù hợp` : 'Đang tải danh sách…'}
            </p>

            <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {!loaded && (
                <div className="col-span-full rounded-lg border border-slate-200 bg-slate-50 p-8 text-center text-sm text-slate-500">
                  Đang tải danh sách bất động sản…
                </div>
              )}
              {paginated.map(property => (
                <div
                  key={property.id}
                  className="relative overflow-hidden rounded-lg border border-slate-200 bg-white transition hover:shadow-lg"
                >
                  <Link
                    to={`/${encodeURIComponent(getPublicPropertySlug(property))}`}
                    className="block"
                  >
                    <img
                      src={getPropertyThumbnailUrl(property, 0, { width: 640, format: 'webp' })}
                      srcSet={getPropertyThumbnailSrcSet(property, 0)}
                      sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                      alt={`${getDisplayTitle(property)}${getDisplayLocation(property) ? ` — ${getDisplayLocation(property)}` : ''} — ${property.type}`}
                      width={800}
                      height={600}
                      loading="lazy"
                      decoding="async"
                      className="aspect-[4/3] w-full object-cover"
                    />
                    <div className="p-4">
                      {getPropertyProjectLabel(property) && (
                        <p className="text-xs font-bold uppercase tracking-wide text-invest-gold">
                          {getPropertyProjectLabel(property)}
                        </p>
                      )}
                      <h2 className="line-clamp-2 font-bold text-slate-950">{getDisplayTitle(property)}</h2>
                      <p className="mt-1 text-sm text-slate-500">
                        {[getDisplayLocation(property), formatArea(property.area), getTransactionType(property)]
                          .filter(Boolean)
                          .join(' · ')}
                      </p>
                      <div className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                        <p className="font-bold text-invest-gold">
                          {formatPrice(property.price, property.transaction_type)}
                        </p>
                        {formatPricePerM2(property) ? (
                          <span className="text-xs font-semibold text-slate-500">
                            · {formatPricePerM2(property)}
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </Link>
                  <button
                    type="button"
                    aria-label={savedIds.includes(property.id) ? 'Bỏ lưu tin' : 'Lưu tin'}
                    title={savedIds.includes(property.id) ? 'Bỏ lưu tin' : 'Lưu tin'}
                    aria-pressed={savedIds.includes(property.id)}
                    onClick={() => toggleSaved(property.id)}
                    className={`absolute right-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-md shadow-sm transition ${
                      savedIds.includes(property.id)
                        ? 'bg-rose-600 text-white'
                        : 'bg-white/95 text-slate-700 hover:text-rose-600'
                    }`}
                  >
                    <Heart className={`h-4 w-4 ${savedIds.includes(property.id) ? 'fill-current' : ''}`} />
                  </button>
                </div>
              ))}
            </div>

            <PaginationBar
              className="mt-8"
              page={safePage}
              pageSize={pageSize}
              totalItems={filtered.length}
              onPageChange={page => setFilters({ page }, { resetPage: false })}
            />

            {loaded && filtered.length === 0 && (
              <p className="mt-8 text-slate-500">Chưa có sản phẩm phù hợp. Liên hệ để nhận danh sách riêng.</p>
            )}

            {faqs.length > 0 && (
              <section className="mt-10">
                <h2 className="text-2xl font-extrabold text-slate-950">Câu hỏi thường gặp</h2>
                <div className="mt-5 space-y-3">
                  {faqs.map(faq => (
                    <details key={faq.question} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <summary className="cursor-pointer font-bold text-slate-950">{faq.question}</summary>
                      <p className="mt-3 text-sm leading-6 text-slate-600">{faq.answer}</p>
                    </details>
                  ))}
                </div>
              </section>
            )}
          </div>

          <aside className="w-full shrink-0 lg:sticky lg:top-24 lg:w-80">
            <LeadCaptureForm source={categoryPath} submitLabel={PRIMARY_CTA} compact />
          </aside>
        </div>
      </div>
    </>
  );
}
