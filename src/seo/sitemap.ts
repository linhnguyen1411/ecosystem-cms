import { Property } from '../types';
import { getPublicPropertySlug } from '../utils/propertyShare';
import { listPublishableSeoRoutes } from './publishing/registerSeoRoutes';
import { isPublishableSeoContent } from './publishing/publishableTypes';
import { listSeoContentRecords } from './data/seoContentRegistry';
import { PageType } from './types/PageType';
import type { SeoContent } from './types/SeoContent';
import {
  deriveRoadClusters,
  evaluatePillarIndexability,
  getPillarLastmod,
  isPillarSeoPath,
} from './pillarClusters';

export interface SitemapEntry {
  loc: string;
  changefreq: 'daily' | 'weekly' | 'monthly';
  priority: number;
  lastmod?: string;
}

/**
 * Sitemap generation — driven by SEO Content / Publishing Registry (SSOT).
 * No hardcoded URL lists. Every publishable SeoContent entry is included automatically.
 */
export function buildSitemapEntries(origin: string, properties: Property[]): {
  pages: SitemapEntry[];
  properties: SitemapEntry[];
  projects: SitemapEntry[];
  landings: SitemapEntry[];
  posts: SitemapEntry[];
} {
  const base = origin.replace(/\/+$/, '');
  const indexableProperties = properties.filter(property => {
    if (property.dedupe?.status === 'duplicate') return false;
    return !['sold', 'hidden', 'deposited', 'expired'].includes(property.sale_status || 'available');
  });
  // Only real content dates may be exposed as lastmod — never `new Date()`.
  const latestPropertyDate = indexableProperties
    .map(propertyContentDate)
    .filter(Boolean)
    .sort()
    .pop();

  const pages: SitemapEntry[] = [
    { loc: base, changefreq: 'daily', priority: 1.0, ...(latestPropertyDate ? { lastmod: latestPropertyDate } : {}) },
  ];
  const projects: SitemapEntry[] = [];
  /** Kept for route-handler compat; publishable pages go to `pages`/`projects`. */
  const landings: SitemapEntry[] = [];
  const knownLocs = new Set<string>([base]);

  // 1) Publishing Registry — every publishable SeoContent record
  for (const route of listPublishableSeoRoutes()) {
    if (route.slug === '/') continue;
    if (!pillarInventoryAllows(route.slug, indexableProperties)) continue;
    const loc = `${base}${route.slug}`;
    if (knownLocs.has(loc)) continue;

    const pillarLastmod = getPillarLastmod(route.slug);
    const lastmod = pillarLastmod
      || (route.pageType === PageType.CATALOG && latestPropertyDate ? latestPropertyDate : '');
    const entry: SitemapEntry = {
      loc,
      changefreq: 'weekly',
      priority: clampPriority(route.priority, route.pageType),
      // Catalog pages change when the public inventory changes; static pages have no
      // verifiable edit date, so they omit lastmod instead of claiming "today".
      ...(lastmod ? { lastmod } : {}),
    };

    if (route.pageType === PageType.PROJECT) {
      projects.push(entry);
    } else {
      // CATALOG / FINANCIAL / COMPARISON / LEGAL / LOCATION → sitemap-pages.xml
      pages.push(entry);
    }
    knownLocs.add(loc);
  }

  // 2) Remaining registry pages (e.g. ARTICLE landings) not in publishable types
  for (const content of listSeoContentRecords()) {
    if (content.slug === '/') continue;
    if (isPublishableSeoContent(content)) continue;
    if (!pillarInventoryAllows(content.slug, indexableProperties)) continue;
    const loc = `${base}${normalizeSlug(content.slug)}`;
    if (knownLocs.has(loc)) continue;

    const entry: SitemapEntry = {
      loc,
      changefreq: 'weekly',
      priority: clampPriority(content.priority, content.pageType),
    };

    bucketNonPublishable(content, entry, { pages, projects, landings });
    knownLocs.add(loc);
  }

  // 3) Dynamic road clusters (≥3 listings) — generated only from real inventory.
  for (const cluster of deriveRoadClusters(properties)) {
    const loc = `${base}${cluster.path}`;
    if (knownLocs.has(loc)) continue;
    pages.push({
      loc,
      changefreq: 'weekly',
      priority: 0.6,
      ...(cluster.latestUpdate ? { lastmod: cluster.latestUpdate } : {}),
    });
    knownLocs.add(loc);
  }

  const propertyEntries: SitemapEntry[] = indexableProperties
    .map(property => ({
      loc: `${base}/${encodeURIComponent(getPublicPropertySlug(property))}`,
      changefreq: 'weekly' as const,
      priority: 0.8,
      ...(propertyContentDate(property) ? { lastmod: propertyContentDate(property) } : {}),
    }));

  const posts: SitemapEntry[] = [];

  return { pages, properties: propertyEntries, projects, landings, posts };
}

/**
 * Pillar/cluster pages enter the sitemap only when their inventory gate passes.
 * Non-pillar paths are unaffected.
 */
function pillarInventoryAllows(slug: string, properties: Property[]): boolean {
  if (!isPillarSeoPath(slug)) return true;
  return evaluatePillarIndexability(slug, properties).indexable;
}

/** Real content-update date (never view counters / request time). */
function propertyContentDate(property: Property): string {
  const raw = property.updated_at || property.created_at;
  if (!raw) return '';
  const date = new Date(raw);
  return Number.isNaN(date.getTime()) ? '' : date.toISOString().slice(0, 10);
}

function bucketNonPublishable(
  content: SeoContent,
  entry: SitemapEntry,
  buckets: { pages: SitemapEntry[]; projects: SitemapEntry[]; landings: SitemapEntry[] },
): void {
  if (content.pageType === PageType.PROJECT || content.group === 'project') {
    buckets.projects.push(entry);
    return;
  }
  if (content.group === 'landing') {
    // Still merged into sitemap-pages.xml by the route handler ([...pages, ...landings])
    buckets.landings.push(entry);
    return;
  }
  buckets.pages.push(entry);
}

function clampPriority(priority: number, pageType: PageType): number {
  if (pageType === PageType.LEGAL) return Math.min(priority, 0.3);
  if (pageType === PageType.PROJECT) return Math.min(1, Math.max(0.85, priority));
  return Math.min(1, Math.max(0.3, priority));
}

function normalizeSlug(slug: string): string {
  if (!slug) return '/';
  return slug.startsWith('/') ? slug : `/${slug}`;
}

export function entriesToXml(entries: SitemapEntry[]) {
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...entries.map(entry => [
      '  <url>',
      `    <loc>${escapeXml(entry.loc)}</loc>`,
      entry.lastmod ? `    <lastmod>${entry.lastmod}</lastmod>` : '',
      `    <changefreq>${entry.changefreq}</changefreq>`,
      `    <priority>${entry.priority.toFixed(1)}</priority>`,
      '  </url>',
    ].filter(Boolean).join('\n')),
    '</urlset>',
  ].join('\n');
}

export function sitemapIndexXml(origin: string) {
  const base = origin.replace(/\/+$/, '');
  const maps = ['sitemap-pages.xml', 'sitemap-properties.xml', 'sitemap-projects.xml', 'sitemap-posts.xml'];
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...maps.map(name => [
      '  <sitemap>',
      `    <loc>${escapeXml(`${base}/${name}`)}</loc>`,
      '  </sitemap>',
    ].join('\n')),
    '</sitemapindex>',
  ].join('\n');
}

function escapeXml(value: string) {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}
