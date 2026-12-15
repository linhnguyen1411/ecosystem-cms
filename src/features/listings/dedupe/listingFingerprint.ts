/**
 * Listing duplicate fingerprint + scoring.
 *
 * Pure module (no Node/browser APIs) shared by server routes, scripts and UI.
 * Score is 0-100: >=85 confident duplicate, >=55 suspected, else different.
 *
 * Signals: asset key (project/block/lot), coordinates, street/location text,
 * area, price, type/transaction, direction, rooms, phone hash, title/description
 * similarity and image perceptual hashes.
 */

export const LISTING_DEDUPE_VERSION = 1;
export const CONFIDENT_DUPLICATE_SCORE = 85;
export const SUSPECTED_DUPLICATE_SCORE = 55;

export type DedupeConfidence = 'confident' | 'suspected' | 'different';

export interface DedupePropertyLike {
  id: string;
  title?: string;
  type?: string;
  transaction_type?: string;
  location?: string;
  project_name?: string;
  block?: string;
  lot?: string;
  street?: string;
  area?: number;
  price?: number;
  direction?: string;
  bedrooms?: number;
  bathrooms?: number;
  floors?: number;
  road_width?: number;
  description?: string;
  rich_description?: string;
  selling_points?: string[];
  gallery_images?: string[];
  images?: string | string[];
  map_latitude?: number;
  map_longitude?: number;
  contact_phone?: string;
  phone_hash?: string;
  image_hashes?: string[];
  legal_status?: string;
  updated_at?: string;
  created_at?: string;
}

export interface ListingFingerprint {
  version: number;
  assetKey?: string;
  streetKey?: string;
  locationKey?: string;
  projectKey?: string;
  coordinates?: { lat: number; lng: number };
  area?: number;
  price?: number;
  type?: string;
  transaction?: string;
  direction?: string;
  bedrooms?: number;
  bathrooms?: number;
  phoneHash?: string;
  titleFingerprint: string;
  descriptionFingerprint: string;
  imageHashes: string[];
}

export interface DedupeScoreBreakdown {
  total: number;
  confidence: DedupeConfidence;
  points: Record<string, number>;
  max: Record<string, number>;
  evidence: string[];
  conflicts: string[];
}

const SIGNAL_MAX = {
  location: 30,
  area: 18,
  price: 12,
  type: 8,
  direction: 3,
  rooms: 4,
  phone: 12,
  title: 10,
  description: 8,
  image: 15,
} as const;

const STOP_WORDS = new Set([
  'va', 'cua', 'cho', 'cac', 'mot', 'nhung', 'la', 'co', 'duoc', 'voi', 'tai',
  'the', 'and', 'for', 'with', 'this', 'that', 'ban', 'can', 'nha', 'dat',
]);

export function normalizeListingText(value: unknown): string {
  return String(value || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

function tokens(value: string): string[] {
  return normalizeListingText(value)
    .split(' ')
    .filter(token => token.length >= 2 && !STOP_WORDS.has(token));
}

function fnv1a(value: string): number {
  let hash = 0x811c9dc5;
  for (let i = 0; i < value.length; i++) {
    hash ^= value.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return hash >>> 0;
}

/** 16 hex chars = 64-bit simhash over 3-gram shingles. */
export function computeSimhash(value: string): string {
  const list = tokens(value);
  if (list.length === 0) return '0'.repeat(16);
  const shingles: string[] = [];
  if (list.length < 3) {
    shingles.push(list.join(' '));
  } else {
    for (let i = 0; i <= list.length - 3; i++) {
      shingles.push(`${list[i]} ${list[i + 1]} ${list[i + 2]}`);
    }
  }
  const bits = new Array<number>(64).fill(0);
  for (const shingle of shingles) {
    const first = fnv1a(shingle);
    const second = fnv1a(`~${shingle}`);
    for (let bit = 0; bit < 32; bit++) {
      bits[bit] += (first >>> bit) & 1 ? 1 : -1;
      bits[bit + 32] += (second >>> bit) & 1 ? 1 : -1;
    }
  }
  let high = 0;
  let low = 0;
  for (let bit = 0; bit < 32; bit++) {
    if (bits[bit] >= 0) low |= 1 << bit;
    if (bits[bit + 32] >= 0) high |= 1 << bit;
  }
  return `${(high >>> 0).toString(16).padStart(8, '0')}${(low >>> 0).toString(16).padStart(8, '0')}`;
}

export function hammingSimilarity(first: string, second: string): number {
  if (!first || !second || first.length !== second.length) return 0;
  let high = 0;
  let low = 0;
  try {
    high = parseInt(first.slice(0, 8), 16) ^ parseInt(second.slice(0, 8), 16);
    low = parseInt(first.slice(8), 16) ^ parseInt(second.slice(8), 16);
  } catch {
    return 0;
  }
  const popcount = (value: number) => {
    let n = value - ((value >>> 1) & 0x55555555);
    n = (n & 0x33333333) + ((n >>> 2) & 0x33333333);
    return (((n + (n >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24;
  };
  const distance = popcount(high >>> 0) + popcount(low >>> 0);
  return Math.max(0, 1 - distance / 64);
}

function tokenJaccard(first: string, second: string): number {
  const a = new Set(tokens(first));
  const b = new Set(tokens(second));
  if (!a.size || !b.size) return 0;
  let intersection = 0;
  a.forEach(token => {
    if (b.has(token)) intersection += 1;
  });
  return intersection / (a.size + b.size - intersection);
}

function textSimilarity(first: string, second: string): number {
  return Math.max(hammingSimilarity(computeSimhash(first), computeSimhash(second)), tokenJaccard(first, second));
}

function normalizeKey(value: unknown): string {
  return normalizeListingText(value).replace(/\s+/g, ' ').trim();
}

function coordinatePair(property: DedupePropertyLike): { lat: number; lng: number } | undefined {
  const lat = Number(property.map_latitude);
  const lng = Number(property.map_longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng) || lat === 0 || lng === 0) return undefined;
  if (Math.abs(lat) > 90 || Math.abs(lng) > 180) return undefined;
  return { lat, lng };
}

function collectImageHashes(property: DedupePropertyLike): string[] {
  return (property.image_hashes || []).filter(hash => typeof hash === 'string' && hash.length === 16);
}

export function buildListingFingerprint(property: DedupePropertyLike): ListingFingerprint {
  const projectKey = normalizeKey(property.project_name) || undefined;
  const blockKey = normalizeKey(property.block) || undefined;
  const lotKey = normalizeKey(property.lot) || undefined;
  const streetKey = normalizeKey(property.street) || undefined;
  const assetKey = blockKey && lotKey
    ? `${projectKey || '?'}|${blockKey}|${lotKey}`
    : undefined;
  const description = [property.description, property.rich_description, ...(property.selling_points || [])]
    .filter(Boolean)
    .join(' ');
  return {
    version: LISTING_DEDUPE_VERSION,
    assetKey,
    streetKey,
    locationKey: normalizeKey(property.location) || undefined,
    projectKey,
    coordinates: coordinatePair(property),
    area: Number(property.area) > 0 ? Number(property.area) : undefined,
    price: Number(property.price) > 0 ? Number(property.price) : undefined,
    type: normalizeKey(property.type) || undefined,
    transaction: normalizeKey(property.transaction_type) || undefined,
    direction: normalizeKey(property.direction) || undefined,
    bedrooms: Number(property.bedrooms) > 0 ? Number(property.bedrooms) : undefined,
    bathrooms: Number(property.bathrooms) > 0 ? Number(property.bathrooms) : undefined,
    phoneHash: property.phone_hash || undefined,
    titleFingerprint: computeSimhash(property.title || ''),
    descriptionFingerprint: computeSimhash(description),
    imageHashes: collectImageHashes(property),
  };
}

export function haversineMeters(
  first: { lat: number; lng: number },
  second: { lat: number; lng: number },
): number {
  const radius = 6371000;
  const toRad = (value: number) => (value * Math.PI) / 180;
  const deltaLat = toRad(second.lat - first.lat);
  const deltaLng = toRad(second.lng - first.lng);
  const lat1 = toRad(first.lat);
  const lat2 = toRad(second.lat);
  const a = Math.sin(deltaLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(deltaLng / 2) ** 2;
  return radius * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function relativeDiff(first?: number, second?: number): number | undefined {
  if (!first || !second || first <= 0 || second <= 0) return undefined;
  return Math.abs(first - second) / Math.max(first, second);
}

function locationPoints(
  first: ListingFingerprint,
  second: ListingFingerprint,
): { points: number; available: boolean; evidence: string; conflict?: string } {
  const evidence: string[] = [];
  let best = 0;
  let available = false;

  if (first.assetKey && second.assetKey) {
    available = true;
    if (first.assetKey === second.assetKey) {
      best = SIGNAL_MAX.location;
      evidence.push('cung block/lo');
    } else {
      return { points: 0, available, evidence: 'block/lo khac', conflict: 'block/lo khac nhau' };
    }
  }

  if (first.coordinates && second.coordinates) {
    available = true;
    const distance = haversineMeters(first.coordinates, second.coordinates);
    if (distance <= 25) {
      best = Math.max(best, SIGNAL_MAX.location);
      evidence.push(`toa do cach ${Math.round(distance)}m`);
    } else if (distance <= 80) {
      best = Math.max(best, 22);
      evidence.push(`toa do cach ${Math.round(distance)}m`);
    } else if (distance <= 200) {
      best = Math.max(best, 12);
      evidence.push(`toa do cach ${Math.round(distance)}m`);
    } else if (distance <= 500) {
      best = Math.max(best, 6);
      evidence.push(`toa do cach ${Math.round(distance)}m`);
    } else if (distance > 1000) {
      return { points: 0, available, evidence: 'toa do qua xa', conflict: `toa do cach ${Math.round(distance)}m` };
    }
  }

  if (!best && first.streetKey && second.streetKey) {
    available = true;
    if (first.streetKey === second.streetKey) {
      best = 16;
      evidence.push('cung duong');
    }
  }

  if (!best && first.projectKey && second.projectKey) {
    available = true;
    if (first.projectKey === second.projectKey) {
      best = 8;
      evidence.push('cung du an');
    }
  }

  if (!best && first.locationKey && second.locationKey) {
    available = true;
    if (first.locationKey === second.locationKey) {
      best = 20;
      evidence.push('cung dia chi');
    } else {
      const similarity = textSimilarity(first.locationKey, second.locationKey);
      if (similarity >= 0.75) {
        best = Math.round(similarity * 20);
        evidence.push(`dia chi tuong tu ${Math.round(similarity * 100)}%`);
      }
    }
  }

  return { points: best, available, evidence: evidence.join('; ') };
}

export function scoreListingPair(
  firstProperty: DedupePropertyLike,
  secondProperty: DedupePropertyLike,
): DedupeScoreBreakdown {
  const first = buildListingFingerprint(firstProperty);
  const second = buildListingFingerprint(secondProperty);
  const points: Record<string, number> = {};
  const max: Record<string, number> = {};
  const evidence: string[] = [];
  const conflicts: string[] = [];

  const location = locationPoints(first, second);
  if (location.available) {
    points.location = location.points;
    max.location = SIGNAL_MAX.location;
    if (location.evidence) evidence.push(location.evidence);
    if (location.conflict) conflicts.push(location.conflict);
  }

  const areaDiff = relativeDiff(first.area, second.area);
  if (areaDiff !== undefined) {
    max.area = SIGNAL_MAX.area;
    if (areaDiff <= 0.005) {
      points.area = SIGNAL_MAX.area;
      evidence.push('dien tich khop');
    } else if (areaDiff <= 0.02) {
      points.area = 12;
      evidence.push(`dien tich lech ${Math.round(areaDiff * 100)}%`);
    } else if (areaDiff <= 0.05) {
      points.area = 6;
    } else if (areaDiff > 0.2) {
      conflicts.push(`dien tich lech ${Math.round(areaDiff * 100)}%`);
    } else {
      points.area = 0;
    }
  }

  const priceDiff = relativeDiff(first.price, second.price);
  if (priceDiff !== undefined) {
    max.price = SIGNAL_MAX.price;
    if (priceDiff <= 0.005) {
      points.price = SIGNAL_MAX.price;
      evidence.push('gia khop');
    } else if (priceDiff <= 0.02) {
      points.price = 9;
      evidence.push(`gia lech ${Math.round(priceDiff * 100)}%`);
    } else if (priceDiff <= 0.05) {
      points.price = 5;
    } else if (priceDiff > 0.3) {
      conflicts.push(`gia lech ${Math.round(priceDiff * 100)}%`);
    } else {
      points.price = 0;
    }
  }

  if (first.type && second.type) {
    max.type = SIGNAL_MAX.type;
    if (first.type !== second.type) {
      conflicts.push('loai hinh khac');
    } else {
      points.type = first.transaction && second.transaction && first.transaction !== second.transaction
        ? 5
        : SIGNAL_MAX.type;
      if (first.transaction && second.transaction && first.transaction !== second.transaction) {
        conflicts.push('nhu cau mua/thue khac');
      } else if (first.transaction && second.transaction) {
        evidence.push('cung loai hinh/nhu cau');
      }
    }
  }

  if (first.direction && second.direction) {
    max.direction = SIGNAL_MAX.direction;
    if (first.direction === second.direction) points.direction = SIGNAL_MAX.direction;
  }

  if ((first.bedrooms || first.bathrooms) && (second.bedrooms || second.bathrooms)) {
    max.rooms = SIGNAL_MAX.rooms;
    let roomPoints = 0;
    if (first.bedrooms && first.bedrooms === second.bedrooms) roomPoints += 2;
    if (first.bathrooms && first.bathrooms === second.bathrooms) roomPoints += 2;
    points.rooms = roomPoints;
  }

  if (first.phoneHash && second.phoneHash) {
    max.phone = SIGNAL_MAX.phone;
    if (first.phoneHash === second.phoneHash) {
      points.phone = SIGNAL_MAX.phone;
      evidence.push('trung so dien thoai (hash)');
    }
  }

  const titleSimilarity = textSimilarity(
    firstProperty.title || '',
    secondProperty.title || '',
  );
  if (titleSimilarity > 0) {
    max.title = SIGNAL_MAX.title;
    points.title = Math.round(titleSimilarity * SIGNAL_MAX.title);
    if (titleSimilarity >= 0.8) evidence.push(`tieu de giong ${Math.round(titleSimilarity * 100)}%`);
  }

  const descriptionSimilarity = textSimilarity(
    [firstProperty.description, firstProperty.rich_description].filter(Boolean).join(' '),
    [secondProperty.description, secondProperty.rich_description].filter(Boolean).join(' '),
  );
  if (descriptionSimilarity > 0) {
    max.description = SIGNAL_MAX.description;
    points.description = Math.round(descriptionSimilarity * SIGNAL_MAX.description);
    if (descriptionSimilarity >= 0.8) evidence.push(`mo ta giong ${Math.round(descriptionSimilarity * 100)}%`);
  }

  if (first.imageHashes.length && second.imageHashes.length) {
    max.image = SIGNAL_MAX.image;
    let best = 0;
    for (const a of first.imageHashes) {
      for (const b of second.imageHashes) {
        best = Math.max(best, hammingSimilarity(a, b));
      }
    }
    points.image = Math.round(best * SIGNAL_MAX.image);
    if (best >= 0.9) evidence.push('anh trung khop');
  }

  const maxTotal = Object.values(max).reduce((sum, value) => sum + value, 0);
  const rawPoints = Object.values(points).reduce((sum, value) => sum + value, 0);
  let total = maxTotal > 0 ? Math.round((rawPoints / maxTotal) * 100) : 0;

  const hardConflict = first.type && second.type && first.type !== second.type
    || (first.transaction && second.transaction && first.transaction !== second.transaction)
    || conflicts.some(item => item.includes('block/lo'))
    || conflicts.some(item => item.includes('toa do'));
  if (hardConflict) total = Math.min(total, 30);

  const areaConflict = conflicts.some(item => item.includes('dien tich'));
  const priceConflict = conflicts.some(item => item.includes('gia lech'));
  if (areaConflict) total = Math.min(total, 35);
  if (priceConflict) total = Math.min(total, 45);

  // A matching block/lot (or a very tight coordinate/area/price match) is a
  // stronger identity signal than any text difference between two sales.
  const assetMatch = Boolean(first.assetKey && second.assetKey && first.assetKey === second.assetKey);
  const coordsClose = Boolean(
    first.coordinates
    && second.coordinates
    && haversineMeters(first.coordinates, second.coordinates) <= 25,
  );
  const areaExact = areaDiff !== undefined && areaDiff <= 0.005;
  const priceClose = priceDiff !== undefined && priceDiff <= 0.05;
  if (!hardConflict && !areaConflict && !priceConflict) {
    if (assetMatch) total = Math.max(total, 90);
    else if (coordsClose && areaExact && priceClose) total = Math.max(total, 88);
  }

  // Text alone cannot justify a merge: require at least one core identity signal.
  const coreScore = Math.max(
    max.location ? (points.location || 0) / max.location : 0,
    max.area ? (points.area || 0) / max.area : 0,
    max.price ? (points.price || 0) / max.price : 0,
    max.phone ? (points.phone || 0) / max.phone : 0,
    max.image ? (points.image || 0) / max.image : 0,
  );
  if (coreScore < 0.5 && total >= CONFIDENT_DUPLICATE_SCORE) {
    total = CONFIDENT_DUPLICATE_SCORE - 1;
    conflicts.push('chi giong van ban, thieu bang chung dinh danh');
  }

  total = Math.max(0, Math.min(100, total));
  const confidence: DedupeConfidence = total >= CONFIDENT_DUPLICATE_SCORE
    ? 'confident'
    : total >= SUSPECTED_DUPLICATE_SCORE
      ? 'suspected'
      : 'different';

  return { total, confidence, points, max, evidence, conflicts };
}

export interface ListingCompleteness {
  total: number;
  factors: string[];
}

export function listingCompleteness(property: DedupePropertyLike): ListingCompleteness {
  let total = 0;
  const factors: string[] = [];
  const add = (condition: boolean, value: number, label: string) => {
    if (condition) {
      total += value;
      factors.push(label);
    }
  };

  add(String(property.title || '').trim().length >= 10, 5, 'tieu de');
  add(Boolean(property.type), 3, 'loai hinh');
  add(Boolean(property.transaction_type), 2, 'nhu cau');
  add(String(property.location || '').trim().length >= 10, 8, 'vi tri');
  add(Boolean(property.project_name || property.street), 4, 'du an/duong');
  add(Boolean(property.block && property.lot), 4, 'block/lo');
  add(Number(property.area) > 0, 8, 'dien tich');
  add(Number(property.price) > 0, 8, 'gia');
  add(Boolean(String(property.legal_status || '').trim()), 8, 'phap ly');
  add(Boolean(property.direction), 2, 'huong');
  add(Number(property.road_width) > 0, 2, 'duong');
  add(Number(property.bedrooms) > 0 || Number(property.bathrooms) > 0, 4, 'phong');
  add(Number(property.floors) > 0, 2, 'so tang');
  add(String(property.description || '').length >= 100, 6, 'mo ta');
  add(String(property.rich_description || '').length >= 200, 6, 'mo ta chi tiet');
  add(Array.isArray(property.selling_points) && property.selling_points.length >= 2, 4, 'diem noi bat');

  const images = Array.isArray(property.gallery_images)
    ? property.gallery_images.filter(Boolean).length
    : String(property.images || '').trim() ? 1 : 0;
  add(images >= 3, 12, 'anh that >=3');
  add(images > 0 && images < 3, 6, 'co anh');
  add(Boolean(coordinatePair(property)), 4, 'toa do');

  const updated = property.updated_at ? new Date(property.updated_at).getTime() : 0;
  add(updated > 0 && Date.now() - updated <= 30 * 24 * 60 * 60 * 1000, 4, 'cap nhat moi');

  return { total: Math.min(100, total), factors };
}

export function isDedupeCandidate(first: DedupePropertyLike, second: DedupePropertyLike): boolean {
  const a = buildListingFingerprint(first);
  const b = buildListingFingerprint(second);
  if (a.type && b.type && a.type !== b.type) return false;
  if (a.transaction && b.transaction && a.transaction !== b.transaction) return false;
  if (a.assetKey && b.assetKey && a.assetKey !== b.assetKey) return false;
  const areaDiff = relativeDiff(a.area, b.area);
  if (areaDiff !== undefined && areaDiff > 0.35) return false;
  const priceDiff = relativeDiff(a.price, b.price);
  if (priceDiff !== undefined && priceDiff > 0.5) return false;
  if (a.coordinates && b.coordinates && haversineMeters(a.coordinates, b.coordinates) > 2000) return false;
  return true;
}

export interface DedupePairResult {
  firstId: string;
  secondId: string;
  score: number;
  confidence: DedupeConfidence;
}

export interface DedupeCluster {
  id: string;
  propertyIds: string[];
  maxScore: number;
  confidence: DedupeConfidence;
  recommendedCanonicalId: string;
  pairs: DedupePairResult[];
}

/**
 * Group listings into suspected/confident duplicate clusters (union-find).
 * Already-merged records are skipped so only open groups are returned.
 */
export function findDuplicateClusters(
  properties: DedupePropertyLike[],
  options: { minScore?: number } = {},
): DedupeCluster[] {
  const minScore = options.minScore ?? SUSPECTED_DUPLICATE_SCORE;
  const active = properties.filter(property => {
    const status = (property as DedupePropertyLike & { dedupe?: { status?: string; canonical_property_id?: string } }).dedupe;
    return !status || (!status.canonical_property_id && status.status !== 'duplicate');
  });
  if (active.length < 2) return [];

  const parent = new Map<string, string>();
  const find = (id: string): string => {
    const root = parent.get(id) || id;
    if (root === id) return id;
    const resolved = find(root);
    parent.set(id, resolved);
    return resolved;
  };
  const union = (a: string, b: string) => {
    const rootA = find(a);
    const rootB = find(b);
    if (rootA !== rootB) parent.set(rootB, rootA);
  };

  const pairsByRoot = new Map<string, DedupePairResult[]>();
  for (let i = 0; i < active.length; i++) {
    for (let j = i + 1; j < active.length; j++) {
      if (!isDedupeCandidate(active[i], active[j])) continue;
      const score = scoreListingPair(active[i], active[j]);
      if (score.total < minScore) continue;
      union(active[i].id, active[j].id);
      const root = find(active[i].id);
      const list = pairsByRoot.get(root) || [];
      list.push({
        firstId: active[i].id,
        secondId: active[j].id,
        score: score.total,
        confidence: score.confidence,
      });
      pairsByRoot.set(root, list);
    }
  }

  const groups = new Map<string, DedupePropertyLike[]>();
  for (const property of active) {
    const root = find(property.id);
    const list = groups.get(root) || [];
    list.push(property);
    groups.set(root, list);
  }

  const clusters: DedupeCluster[] = [];
  for (const [root, members] of groups) {
    if (members.length < 2) continue;
    const pairs = pairsByRoot.get(root) || [];
    const maxScore = pairs.reduce((max, pair) => Math.max(max, pair.score), 0);
    const ranked = [...members].sort((a, b) => {
      const completeness = listingCompleteness(b).total - listingCompleteness(a).total;
      if (completeness !== 0) return completeness;
      const updated = String(b.updated_at || '').localeCompare(String(a.updated_at || ''));
      if (updated !== 0) return updated;
      return String(a.created_at || '').localeCompare(String(b.created_at || ''));
    });
    const sortedIds = ranked.map(item => item.id).sort();
    clusters.push({
      id: `cluster-${sortedIds.join('-')}`,
      propertyIds: ranked.map(item => item.id),
      maxScore,
      confidence: maxScore >= CONFIDENT_DUPLICATE_SCORE ? 'confident' : 'suspected',
      recommendedCanonicalId: ranked[0].id,
      pairs,
    });
  }

  return clusters.sort((a, b) => b.maxScore - a.maxScore);
}

export interface DuplicateMatch extends DedupePairResult {
  property: DedupePropertyLike;
}

/** Best matches for a new/edited listing, highest score first. */
export function findDuplicateMatches(
  target: DedupePropertyLike,
  pool: DedupePropertyLike[],
  options: { minScore?: number; limit?: number } = {},
): DuplicateMatch[] {
  const minScore = options.minScore ?? SUSPECTED_DUPLICATE_SCORE;
  const limit = options.limit ?? 5;
  const matches: DuplicateMatch[] = [];
  for (const property of pool) {
    if (property.id === target.id) continue;
    if (!isDedupeCandidate(target, property)) continue;
    const score = scoreListingPair(target, property);
    if (score.total < minScore) continue;
    matches.push({
      firstId: target.id,
      secondId: property.id,
      score: score.total,
      confidence: score.confidence,
      property,
    });
  }
  return matches.sort((a, b) => b.score - a.score).slice(0, limit);
}

export function needsDistinctReason(confidence: DedupeConfidence): boolean {
  return confidence === 'confident' || confidence === 'suspected';
}

export function describeDedupeScore(score: DedupeScoreBreakdown): string {
  if (!score.evidence.length) return `Điểm trùng ${score.total}/100`;
  return `Điểm trùng ${score.total}/100 — ${score.evidence.join('; ')}`;
}
