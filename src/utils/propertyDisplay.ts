import { Property } from '../types';
import { getPropertyThumbnailUrl } from './propertyImage';
import { getPublicPropertySlug, matchesPropertySlug } from './propertyShare';

export function isRentalTransaction(transactionType?: string) {
  return String(transactionType || '').trim().toLowerCase() === 'cho thuê';
}

/** Price is stored in tỷ VND; rentals display as triệu/tháng (1 tỷ = 1.000 triệu). */
export function formatPrice(price: number, transactionType?: string) {
  const value = Number(price);
  if (!Number.isFinite(value) || value <= 0) return 'Liên hệ';
  if (isRentalTransaction(transactionType)) {
    const million = Math.round(value * 1000 * 100) / 100;
    return `${million.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} triệu/tháng`;
  }
  return `${value.toLocaleString('vi-VN')} tỷ`;
}

/** Price per m² in triệu/m² for sale listings; rentals return empty string. */
export function formatPricePerM2(
  property: Pick<Property, 'price' | 'area' | 'price_per_m2' | 'transaction_type'>,
) {
  if (isRentalTransaction(property.transaction_type)) return '';
  const stored = Number(property.price_per_m2);
  if (Number.isFinite(stored) && stored > 0) {
    return `${stored.toLocaleString('vi-VN', { maximumFractionDigits: 1 })} triệu/m²`;
  }
  const price = Number(property.price);
  const area = Number(property.area);
  if (!Number.isFinite(price) || !Number.isFinite(area) || price <= 0 || area <= 0) return '';
  return `${((price * 1000) / area).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} triệu/m²`;
}

export function formatArea(area: unknown) {
  const value = Number(area);
  if (!Number.isFinite(value) || value <= 0) return '';
  return `${value.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} m²`;
}

/**
 * Card titles come from free-text listings that often repeat a price which is
 * stale versus the structured `price` field. Strip the price phrase for display
 * only — never mutate the stored title — so the card shows one price source.
 */
export function getDisplayTitle(property: Pick<Property, 'title'>) {
  const raw = String(property.title || '').trim();
  if (!raw) return '';
  const cleaned = raw
    .replace(
      /(?:^|[\s\-–—|,])(?:giá\s*)?(?:chỉ\s*)?(?:từ\s*|nhỉnh\s*|còn\s*)?\d[\d.,x]*\s*tỷ(?:\s*!+)?/gi,
      ' ',
    )
    // Legacy titles carry a broken address stub like " - : 7 - 100m²".
    .replace(/(?:\s*[-–—|]\s*)?:\s*\d+\s*(?=[-–—|,]|$)/g, ' ')
    .replace(/\s*[-–—|,]\s*(?=[-–—|,]|$)/g, ' ')
    .replace(/\s+/g, ' ')
    .replace(/^[\s\-–—|,:]+|[\s\-–—|,:]+$/g, '')
    .trim();
  return cleaned || raw;
}

/** Drop junk location fragments such as ": 7" left in legacy free-text data. */
export function getDisplayLocation(property: Pick<Property, 'location'>) {
  const raw = String(property.location || '').trim();
  if (!raw) return '';
  return raw
    .split(',')
    .map(part => part.trim())
    .filter(part => part && !/^[:\s\-–—]*\d+[a-zA-Z]?$/.test(part))
    .join(', ');
}

export function getPropertyViewCount(property: Property) {
  return Number(property.public_view_count || 0);
}

export function getPropertyImage(property?: Property) {
  return getPropertyThumbnailUrl(property);
}

export function hasGoogleMap(property: Property) {
  return Number.isFinite(property.map_latitude) && Number.isFinite(property.map_longitude);
}

export function getGoogleMapUrl(property: Property) {
  return `https://maps.google.com/maps?q=${property.map_latitude},${property.map_longitude}&z=16&output=embed`;
}

export function getGoogleMapLink(property: Property) {
  return `https://www.google.com/maps/search/?api=1&query=${property.map_latitude},${property.map_longitude}`;
}

export function getPropertySlug(property: Property) {
  return getPublicPropertySlug(property);
}

export function getPropertyPath(property: Property) {
  return `/${encodeURIComponent(getPropertySlug(property))}`;
}

export function getPropertySlugFromPath(pathname: string) {
  const segment = pathname.replace(/^\/+|\/+$/g, '').split('/')[0] || '';
  if (!segment || segment === 'admin' || segment === 'listings' || segment === 'bds-da-nang') {
    return '';
  }
  try {
    return decodeURIComponent(segment).toLowerCase();
  } catch {
    return segment.toLowerCase();
  }
}

export function findPropertyFromLocation(
  items: Property[],
  pathname: string,
  search: string,
  slugParam?: string,
) {
  const active = items.filter(
    property => !['sold', 'hidden'].includes(property.sale_status || 'available'),
  );
  const propertyId = new URLSearchParams(search).get('property');
  const normalizedSlug =
    getPropertySlugFromPath(pathname) || decodeURIComponent(slugParam || '').toLowerCase();
  if (!propertyId && !normalizedSlug) return null;
  return (
    active.find(
      item => item.id === propertyId || matchesPropertySlug(item, normalizedSlug),
    ) ?? null
  );
}

export { toPlainText, truncateText } from './text';
