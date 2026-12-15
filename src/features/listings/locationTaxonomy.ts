import type { Property } from '../../types';

export interface ListingAreaDef {
  value: string;
  label: string;
  match: RegExp;
}

/**
 * Canonical khu vực taxonomy derived from free-text location/project.
 * Order matters: specific areas (Nam Hòa Xuân) win over parent wards (Hòa Xuân).
 */
export const LISTING_AREAS: ListingAreaDef[] = [
  { value: 'nam-hoa-xuan', label: 'Nam Hòa Xuân', match: /nam\s*h[oò]?[aà]\s*xu[aâ]n/i },
  { value: 'hoa-xuan', label: 'Hòa Xuân', match: /h[oò]?[aà]\s*xu[aâ]n/i },
  { value: 'fpt-city', label: 'FPT City', match: /\bfpt\b|fpt\s*city/i },
  { value: 'hoa-khanh', label: 'Hòa Khánh', match: /h[oò]?[aà]\s*kh[aá]nh/i },
  { value: 'lien-chieu', label: 'Liên Chiểu', match: /li[eê]n\s*chi[eể]u/i },
  { value: 'thanh-khe', label: 'Thanh Khê', match: /thanh\s*kh[eê]/i },
  { value: 'hai-chau', label: 'Hải Châu', match: /h[aả]i\s*ch[aâ]u/i },
  { value: 'son-tra', label: 'Sơn Trà', match: /s[oơ]n\s*tr[aà]/i },
  {
    value: 'ngu-hanh-son',
    label: 'Ngũ Hành Sơn',
    match: /ng[uũ]\s*h[aà]nh\s*s[oơ]n|h[oò]?[aà]\s*qu[yý]|b[aá]\s*t[uù]ng/i,
  },
  { value: 'cam-le', label: 'Cẩm Lệ', match: /c[aẩ]m\s*l[eệ]/i },
  { value: 'dien-ban', label: 'Điện Bàn (Quảng Nam)', match: /đi[eệ]n\s*b[aà]n|qu[aả]ng\s*nam|sentosa/i },
];

export const LISTING_AREA_BY_VALUE = Object.fromEntries(
  LISTING_AREAS.map(area => [area.value, area]),
) as Record<string, ListingAreaDef>;

/** Fallback bucket — rendered only when at least one listing does not match. */
export const OTHER_AREA: ListingAreaDef = {
  value: 'khac',
  label: 'Khu vực khác',
  match: /.*/,
};

type AreaSource = Pick<Property, 'location' | 'project_name'> & { title?: string };

function matchArea(haystack: string): string | undefined {
  return LISTING_AREAS.find(area => area.match.test(haystack))?.value;
}

/** Canonical area value for a listing, or 'khac' when nothing matches. */
export function classifyListingArea(property: AreaSource): string {
  const primary = `${property.location || ''} ${property.project_name || ''}`;
  return matchArea(primary) ?? matchArea(property.title || '') ?? OTHER_AREA.value;
}

/**
 * District matcher used by listing filters.
 * Known taxonomy values match on the canonical classifier; anything else keeps
 * the legacy free-text substring behaviour so old saved links still work.
 */
export function matchListingArea(
  property: AreaSource,
  areaValue: string,
): boolean {
  if (!areaValue || areaValue === 'all') return true;
  const normalized = areaValue.trim().toLowerCase();
  if (normalized === OTHER_AREA.value) return classifyListingArea(property) === OTHER_AREA.value;
  if (LISTING_AREA_BY_VALUE[normalized]) {
    return classifyListingArea(property) === normalized;
  }
  return String(property.location || '').toLowerCase().includes(normalized);
}

function humanizeAreaSlug(value: string): string {
  return value
    .trim()
    .split(/[-_\s]+/)
    .filter(Boolean)
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}

/** Display label for an area slug; falls back to a readable name, never the raw slug. */
export function getListingAreaLabel(value: string): string {
  const normalized = String(value || '').trim().toLowerCase();
  if (!normalized) return '';
  if (LISTING_AREA_BY_VALUE[normalized]) return LISTING_AREA_BY_VALUE[normalized].label;
  if (normalized === OTHER_AREA.value) return OTHER_AREA.label;
  return humanizeAreaSlug(normalized);
}

/** Areas that actually have listings, in canonical order. */
export function getListingAreaOptions(properties: AreaSource[]) {
  const present = new Set(properties.map(classifyListingArea));
  const options = LISTING_AREAS.filter(area => present.has(area.value)).map(
    ({ value, label }) => ({ value, label }),
  );
  if (present.has(OTHER_AREA.value)) {
    options.push({ value: OTHER_AREA.value, label: OTHER_AREA.label });
  }
  return options;
}
