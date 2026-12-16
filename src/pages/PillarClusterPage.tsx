import { useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { Check, ExternalLink, MapPin, Share2 } from 'lucide-react';

import type { Property } from '../types';
import SeoHead from '../components/seo/SeoHead';
import Breadcrumbs from '../components/seo/Breadcrumbs';
import LeadCaptureForm from '../components/LeadCaptureForm';
import PaginationBar from '../components/common/PaginationBar';
import { ToolCalculator } from '../components/tools/PropertyToolCalculators';
import {
  buildBreadcrumbSchema,
  buildDefaultPageSchemas,
  buildFaqSchema,
  buildWebApplicationSchema,
} from '../seo/schemas';
import { PRIMARY_CTA, getSiteOrigin } from '../seo/siteConfig';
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
import {
  AREA_RANGES,
  EMPTY_LISTING_FILTERS,
  PRICE_RANGES,
  applyListingFilters,
  getTransactionType,
  useListingPageSize,
  useListingUrlState,
} from '../features/listings';
import {
  evaluatePillarIndexability,
  filterPillarProperties,
  getPillarBreadcrumbs,
  getPillarPageByPath,
  getPillarRelatedLinks,
  getRoadClusterByPath,
  roadClusterToDef,
  type PillarContentOverride,
  type PillarPageDef,
} from '../seo/pillarClusters';
import {
  OCCULT_DISCLAIMER,
  TOOL_BASE,
  TOOL_DISCLAIMER,
  TOOL_GROUPS,
  isOccultTool,
} from '../features/tools/toolCatalog';
import { trackCtaClick, trackToolUse } from '../leadGen/analytics';

function formatAsOf(iso?: string) {
  if (!iso) return 'Đang cập nhật';
  const [year, month, day] = iso.split('-');
  if (!year || !month || !day) return iso;
  return `${day}/${month}/${year}`;
}

function mapEmbedUrl(map: NonNullable<PillarPageDef['map']>) {
  const zoom = map.zoom || 14;
  const pb = `!1m3!2m1!1s${map.lat},${map.lng}!6i${zoom}!3m1!1svi!5m1!1svi`;
  return `https://www.google.com/maps/embed?origin=mfe&pb=${pb}`;
}

export default function PillarClusterPage() {
  const location = useLocation();
  const pathname = location.pathname.replace(/\/+$/, '') || '/';
  const [properties, setProperties] = useState<Property[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [activeToolSlugs, setActiveToolSlugs] = useState<Set<string> | null>(null);
  const [overrides, setOverrides] = useState<Record<string, PillarContentOverride>>({});
  const [shareCopied, setShareCopied] = useState(false);
  const { filters, setFilters, resetFilters } = useListingUrlState();
  const pageSize = useListingPageSize(2);

  useEffect(() => {
    let cancelled = false;
    fetch('/api/public/properties', { cache: 'no-store' })
      .then(response => response.json())
      .then(json => {
        if (cancelled) return;
        setProperties(Array.isArray(json.data) ? json.data : []);
      })
      .catch(() => {
        if (!cancelled) setProperties([]);
      })
      .finally(() => {
        if (!cancelled) setLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch('/api/public/utilities', { cache: 'no-store' })
      .then(response => response.json())
      .then(json => {
        if (cancelled) return;
        if (Array.isArray(json?.data)) {
          setActiveToolSlugs(
            new Set(
              json.data
                .map((item: { slug?: string; key?: string }) => String(item?.slug || item?.key || ''))
                .filter(Boolean),
            ),
          );
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch('/api/public/pillar-content')
      .then(response => response.json())
      .then(json => {
        if (!cancelled && json?.data && typeof json.data === 'object') {
          setOverrides(json.data);
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const staticDef = getPillarPageByPath(pathname);
  const roadCluster = staticDef ? undefined : getRoadClusterByPath(pathname, properties);
  const def = staticDef || (roadCluster ? roadClusterToDef(roadCluster) : undefined);

  const origin = getSiteOrigin();
  const override = overrides[pathname];

  const scopedProperties = useMemo(
    () => (def ? filterPillarProperties(properties, def.listingCriteria) : []),
    [properties, def],
  );

  const filtered = useMemo(() => {
    if (!def?.listingCriteria) return [];
    return sortByPropertyRecency(applyListingFilters(scopedProperties, filters, null));
  }, [scopedProperties, filters, def]);

  const hasActiveFilters =
    filters.type !== EMPTY_LISTING_FILTERS.type ||
    filters.transaction !== EMPTY_LISTING_FILTERS.transaction ||
    filters.price !== EMPTY_LISTING_FILTERS.price ||
    filters.area !== EMPTY_LISTING_FILTERS.area ||
    filters.q !== EMPTY_LISTING_FILTERS.q;

  const indexability = useMemo(
    () => (def ? evaluatePillarIndexability(pathname, properties) : { indexable: false, availableCount: 0 }),
    [def, pathname, properties],
  );

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(filters.page, totalPages);
  const paginated = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filtered.slice(start, start + pageSize);
  }, [filtered, safePage, pageSize]);

  useEffect(() => {
    if (filters.page !== safePage) {
      setFilters({ page: safePage }, { resetPage: false, replace: true });
    }
  }, [filters.page, safePage, setFilters]);

  const toolId = def?.kind === 'tool' ? def.toolId : undefined;
  useEffect(() => {
    if (toolId) trackToolUse(toolId, 'view');
  }, [toolId]);

  if (!def) {
    return <Navigate to="/" replace />;
  }

  const title = override?.metaTitle || def.metaTitle;
  const description = override?.metaDescription || def.metaDescription;
  const heading = override?.h1 || def.title;
  const intro = override?.intro || def.intro;
  const priceNote = override?.priceNote || def.priceBlock?.note;
  const faqs = override?.faqs?.length ? override.faqs : def.faqs;
  const ctas = def.ctas.map((cta, index) =>
    index === 0 && override?.ctaLabel ? { ...cta, label: override.ctaLabel } : cta,
  );
  const breadcrumbs = getPillarBreadcrumbs(def);
  const relatedLinks = getPillarRelatedLinks(def);
  const isListingPage = Boolean(def.listingCriteria);
  const isToolPage = def.kind === 'tool' && Boolean(toolId);
  const isToolHub = pathname === TOOL_BASE;
  const currentToolSlug = pathname.startsWith(`${TOOL_BASE}/`) ? pathname.slice(TOOL_BASE.length + 1) : '';
  const isToolActive = (slug: string) => activeToolSlugs === null || activeToolSlugs.has(slug);
  const visibleToolGroups = TOOL_GROUPS
    .map(group => ({ ...group, tools: group.tools.filter(tool => isToolActive(tool.slug)) }))
    .filter(group => group.tools.length > 0);
  const noindex = loaded && (!indexability.indexable || hasActiveFilters);
  const propertyTypes = Array.from(new Set(scopedProperties.map(item => item.type).filter(Boolean))).sort();

  const shareTool = async () => {
    if (!toolId) return;
    trackToolUse(toolId, 'share');
    const shareUrl = `${origin}${def.path}`;
    if (typeof navigator !== 'undefined' && navigator.share) {
      try {
        await navigator.share({ title: heading, text: description, url: shareUrl });
        return;
      } catch {
        return;
      }
    }
    try {
      await navigator.clipboard.writeText(shareUrl);
      setShareCopied(true);
      window.setTimeout(() => setShareCopied(false), 2000);
    } catch {
      // Clipboard unavailable (insecure context); user can copy the URL manually.
    }
  };

  return (
    <>
      <SeoHead
        title={title}
        description={description}
        path={def.path}
        keywords={[def.primaryKeyword, ...def.highlights]}
        noindex={noindex}
        ogType={def.kind === 'knowledge' ? 'article' : 'website'}
        publishedTime={def.priceBlock?.asOf}
        schemas={[
          ...buildDefaultPageSchemas(breadcrumbs, origin),
          buildBreadcrumbSchema(breadcrumbs, origin),
          ...(isToolPage
            ? [buildWebApplicationSchema({ name: title, description, path: def.path, origin })]
            : []),
          ...(faqs.length ? [buildFaqSchema(faqs)] : []),
        ]}
      />
      <div className="mx-auto max-w-7xl px-4 py-10">
        <Breadcrumbs items={breadcrumbs} className="mb-6" />

        <div className="flex flex-col gap-8 lg:flex-row lg:items-start">
          <div className="min-w-0 flex-1">
            <p className="text-xs font-bold uppercase tracking-wide text-invest-gold">{def.eyebrow}</p>
            <h1 className="mt-2 text-3xl font-extrabold text-slate-950 sm:text-4xl">{heading}</h1>
            <p className="mt-4 max-w-3xl text-slate-600">{intro}</p>

            <div className="mt-5 flex flex-wrap items-center gap-2">
              {def.highlights.map(item => (
                <span key={item} className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-700">
                  {item}
                </span>
              ))}
              {isToolPage ? (
                <button
                  type="button"
                  onClick={shareTool}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-invest-blue/30 px-3 text-xs font-bold text-invest-blue hover:bg-invest-blue-muted"
                >
                  {shareCopied ? <Check className="h-3.5 w-3.5" /> : <Share2 className="h-3.5 w-3.5" />}
                  {shareCopied ? 'Đã sao chép liên kết' : 'Chia sẻ công cụ'}
                </button>
              ) : null}
            </div>

            {isToolPage ? (
              <div className="mt-5 space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs leading-relaxed text-amber-900">
                <p>{TOOL_DISCLAIMER}</p>
                {toolId && isOccultTool(toolId) ? <p>{OCCULT_DISCLAIMER}</p> : null}
              </div>
            ) : null}

            {isToolHub ? (
              <section className="mt-8" aria-labelledby="tien-ich-groups">
                <h2 id="tien-ich-groups" className="text-xl font-extrabold text-slate-950">
                  4 nhóm công cụ
                </h2>
                <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  {visibleToolGroups.map(group => (
                    <div key={group.id} className="rounded-xl border border-slate-200 bg-white p-4">
                      <h3 className="text-sm font-extrabold text-slate-950">{group.title}</h3>
                      <p className="mt-1 text-xs leading-relaxed text-slate-500">{group.description}</p>
                      <ul className="mt-3 space-y-1">
                        {group.tools.map(tool => (
                          <li key={tool.id}>
                            <Link
                              to={`${TOOL_BASE}/${tool.slug}`}
                              onClick={() => trackToolUse(tool.id, 'cta')}
                              className="block rounded-md px-1.5 py-1.5 text-xs font-semibold text-invest-text hover:bg-invest-blue-muted hover:text-invest-blue"
                            >
                              {tool.title}
                            </Link>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
                {visibleToolGroups.length === 0 && (
                  <p className="mt-4 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-500">
                    Các công cụ đang tạm bảo trì. Vui lòng quay lại sau.
                  </p>
                )}
              </section>
            ) : null}

            {def.priceBlock ? (
              <section className="mt-8 rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="text-xl font-extrabold text-slate-950">Dữ liệu giá tham chiếu</h2>
                  <p className="text-xs font-semibold text-slate-500">
                    Cập nhật {formatAsOf(def.priceBlock.asOf)}
                  </p>
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {def.priceBlock.stats.map(stat => (
                    <div key={stat.label} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{stat.label}</p>
                      <p className="mt-1 text-lg font-bold text-slate-950">{stat.value}</p>
                      {stat.note ? <p className="mt-1 text-xs text-slate-500">{stat.note}</p> : null}
                    </div>
                  ))}
                </div>
                {priceNote ? <p className="mt-3 text-xs text-slate-500">{priceNote}</p> : null}
                <p className="mt-1 text-xs text-slate-400">Nguồn: {def.priceBlock.source}.</p>
              </section>
            ) : null}

            {def.map ? (
              <section className="mt-8 overflow-hidden rounded-xl border border-slate-200">
                <div className="flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-4 py-3">
                  <MapPin className="h-4 w-4 text-invest-gold" />
                  <p className="text-sm font-semibold text-slate-700">{def.map.label}</p>
                </div>
                <iframe
                  title={`Bản đồ ${def.map.label}`}
                  src={mapEmbedUrl(def.map)}
                  loading="lazy"
                  className="h-72 w-full border-0"
                />
              </section>
            ) : null}

            {def.toolId ? (
              <section className="mt-8 rounded-xl border border-invest-blue/20 bg-white p-5">
                <h2 className="text-xl font-extrabold text-slate-950">Công cụ tính toán</h2>
                {currentToolSlug && !isToolActive(currentToolSlug) ? (
                  <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                    Công cụ này đang tạm tắt. Vui lòng quay lại sau hoặc chọn công cụ khác tại mục Tiện ích.
                  </p>
                ) : (
                  <>
                    <p className="mt-1 text-sm text-slate-500">Nhập số liệu để xem ước tính. Kết quả mang tính tham khảo.</p>
                    <div className="mt-4">
                      <ToolCalculator toolId={def.toolId} />
                    </div>
                  </>
                )}
              </section>
            ) : null}

            {isListingPage ? (
              <section className="mt-10">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="text-2xl font-extrabold text-slate-950">
                    {def.listingCriteria?.transaction === 'Cho thuê'
                      ? 'Tin cho thuê trong khu vực'
                      : 'Tin đang bán trong khu vực'}
                  </h2>
                  <p className="text-sm font-semibold text-slate-600">
                    {loaded ? `${filtered.length} tin còn hàng` : 'Đang tải danh sách…'}
                  </p>
                </div>

                <div className="mt-4 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2 lg:grid-cols-4">
                  <input
                    type="search"
                    value={filters.q}
                    onChange={event => setFilters({ q: event.target.value }, { replace: true })}
                    placeholder="Từ khóa (đường, dự án…)"
                    className="min-w-0 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm sm:col-span-2"
                  />
                  <select
                    value={filters.type}
                    onChange={event => setFilters({ type: event.target.value })}
                    className="min-w-0 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                  >
                    <option value="all">Tất cả loại hình</option>
                    {propertyTypes.map(type => (
                      <option key={type} value={type}>{type}</option>
                    ))}
                  </select>
                  <select
                    value={filters.price}
                    onChange={event => setFilters({ price: event.target.value })}
                    className="min-w-0 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                  >
                    {PRICE_RANGES.map(item => (
                      <option key={item.value} value={item.value}>{item.label}</option>
                    ))}
                  </select>
                  <select
                    value={filters.area}
                    onChange={event => setFilters({ area: event.target.value })}
                    className="min-w-0 rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm"
                  >
                    {AREA_RANGES.map(item => (
                      <option key={item.value} value={item.value}>{item.label}</option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => resetFilters()}
                    className="rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:border-invest-blue/30"
                  >
                    Xóa bộ lọc
                  </button>
                </div>

                {!loaded ? (
                  <div className="mt-6 rounded-lg border border-slate-200 bg-slate-50 p-8 text-center text-sm text-slate-500">
                    Đang tải danh sách bất động sản…
                  </div>
                ) : paginated.length ? (
                  <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {paginated.map(property => {
                      const displayTitle = getDisplayTitle(property);
                      const displayLocation = getDisplayLocation(property);
                      const perM2 = formatPricePerM2(property);
                      return (
                      <Link
                        key={property.id}
                        to={`/${encodeURIComponent(getPublicPropertySlug(property))}`}
                        className="overflow-hidden rounded-lg border border-slate-200 bg-white transition hover:shadow-lg"
                      >
                        <img
                          src={getPropertyThumbnailUrl(property, 0, { width: 640, format: 'webp' })}
                          srcSet={getPropertyThumbnailSrcSet(property, 0)}
                          sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                          alt={`${displayTitle}${displayLocation ? ` — ${displayLocation}` : ''} — ${property.type}`}
                          width={800}
                          height={600}
                          loading="lazy"
                          decoding="async"
                          className="aspect-[4/3] w-full object-cover"
                        />
                        <div className="p-4">
                          <h3 className="line-clamp-2 font-bold text-slate-950">{displayTitle}</h3>
                          <p className="mt-1 text-sm text-slate-500">
                            {[displayLocation, formatArea(property.area), getTransactionType(property)]
                              .filter(Boolean)
                              .join(' · ')}
                          </p>
                          <div className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                            <p className="font-bold text-invest-gold">
                              {formatPrice(property.price, property.transaction_type)}
                            </p>
                            {perM2 ? <span className="text-xs font-semibold text-slate-500">· {perM2}</span> : null}
                          </div>
                        </div>
                      </Link>
                      );
                    })}
                  </div>
                ) : (
                  <p className="mt-6 text-slate-500">
                    Chưa có tin phù hợp bộ lọc. Liên hệ để nhận danh sách riêng theo ngân sách.
                  </p>
                )}

                <PaginationBar
                  className="mt-8"
                  page={safePage}
                  pageSize={pageSize}
                  totalItems={filtered.length}
                  onPageChange={page => setFilters({ page }, { resetPage: false })}
                />

                {def.catalogHref ? (
                  <Link
                    to={def.catalogHref}
                    className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-lg border border-invest-blue/30 px-4 py-2 text-sm font-semibold text-invest-blue hover:bg-invest-blue/5"
                  >
                    Mở danh sách đầy đủ <ExternalLink className="h-4 w-4" />
                  </Link>
                ) : null}
              </section>
            ) : null}

            {def.sections.map(section => (
              <section key={section.id} className="mt-10">
                <h2 className="text-2xl font-extrabold text-slate-950">{section.title}</h2>
                <div className="mt-3 space-y-3 text-slate-600">
                  {section.paragraphs.map(paragraph => (
                    <p key={paragraph}>{paragraph}</p>
                  ))}
                </div>
                {section.bullets?.length ? (
                  <ul className="mt-3 list-disc space-y-2 pl-5 text-slate-600">
                    {section.bullets.map(item => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                ) : null}
              </section>
            ))}

            {ctas.length ? (
              <section className="mt-10">
                <h2 className="text-2xl font-extrabold text-slate-950">Bước tiếp theo theo ngân sách</h2>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {ctas.map(cta => (
                    <Link
                      key={`${cta.href}-${cta.label}`}
                      to={cta.href}
                      onClick={() => trackCtaClick(cta.label, `pillar:${def.path}`, cta.href)}
                      className="rounded-xl border border-slate-200 bg-white p-4 transition hover:border-invest-blue/40 hover:shadow-sm"
                    >
                      <p className="text-xs font-bold uppercase tracking-wide text-invest-gold">{cta.budget}</p>
                      <p className="mt-1 font-bold text-slate-950">{cta.label}</p>
                      <p className="mt-1 text-sm text-slate-500">{cta.description}</p>
                    </Link>
                  ))}
                </div>
              </section>
            ) : null}

            {faqs.length ? (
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
            ) : null}

            {relatedLinks.length ? (
              <section className="mt-10">
                <h2 className="text-2xl font-extrabold text-slate-950">Trang liên quan</h2>
                <div className="mt-4 flex flex-wrap gap-2">
                  {relatedLinks.map(link => (
                    <Link
                      key={link.path}
                      to={link.path}
                      className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 hover:border-invest-blue/40 hover:text-invest-blue"
                    >
                      {link.name}
                    </Link>
                  ))}
                </div>
              </section>
            ) : null}
          </div>

          <aside className="w-full shrink-0 lg:sticky lg:top-24 lg:w-80">
            <LeadCaptureForm source={def.path} submitLabel={PRIMARY_CTA} compact />
          </aside>
        </div>
      </div>
    </>
  );
}
