import type { Property } from '../types';

const CARD_FALLBACK =
  'https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=800&q=75';

function getPropertyFirstImage(property?: Property): string {
  if (!property) return '';
  if (property.gallery_images?.[0] && typeof property.gallery_images[0] === 'string') {
    return property.gallery_images[0];
  }
  if (Array.isArray(property.images) && typeof property.images[0] === 'string') {
    return property.images[0];
  }
  if (typeof property.images === 'string') {
    return property.images;
  }
  return '';
}

function hasEmbeddedImage(property: Property) {
  const first = getPropertyFirstImage(property);
  return first.startsWith('data:image/') || Boolean(property.id);
}

export type PropertyImageVariant = {
  width?: number;
  format?: 'webp' | 'avif' | 'jpeg';
};

const LOCAL_IMAGE_PATH = /^\/property-images\/[^/?]+\/\d+\.jpg$/;

function applyImageVariant(url: string, variant?: PropertyImageVariant): string {
  if (!url || !variant || !LOCAL_IMAGE_PATH.test(url)) return url;
  const params = new URLSearchParams();
  if (variant.width) params.set('w', String(variant.width));
  if (variant.format) params.set('fm', variant.format);
  const query = params.toString();
  return query ? `${url}?${query}` : url;
}

export function getPropertyThumbnailUrl(
  property?: Property,
  index = 0,
  variant?: PropertyImageVariant,
): string {
  if (!property) return CARD_FALLBACK;
  if (property.id && hasEmbeddedImage(property) && getPropertyFirstImage(property)) {
    return applyImageVariant(
      `/property-images/${encodeURIComponent(property.id)}/${index}.jpg`,
      variant,
    );
  }
  const candidate = property.gallery_images?.[index] ||
    (Array.isArray(property.images) ? property.images[index] : property.images) ||
    CARD_FALLBACK;
  return typeof candidate === 'string' ? candidate : CARD_FALLBACK;
}

/** Responsive candidates for server-resizable property images. */
export function getPropertyThumbnailSrcSet(
  property?: Property,
  index = 0,
  widths: number[] = [320, 640, 960],
  format: 'webp' | 'avif' = 'webp',
): string | undefined {
  if (!property?.id) return undefined;
  // Public API maps embedded images to local /property-images URLs; both are resizable.
  const first = getPropertyFirstImage(property);
  const resizable = hasEmbeddedImageData(property) || first.startsWith('/property-images/');
  if (!resizable) return undefined;
  const base = `/property-images/${encodeURIComponent(property.id)}/${index}.jpg`;
  return widths.map(width => `${base}?w=${width}&fm=${format} ${width}w`).join(', ');
}

export function getPropertyGalleryUrls(property: Property): string[] {
  const count = property.gallery_images?.length ||
    (Array.isArray(property.images) ? property.images.length : (property.images ? 1 : 0));
  if (property.id && count > 0 && hasEmbeddedImage(property)) {
    return Array.from({ length: Math.max(count, 1) }, (_, index) =>
      getPropertyThumbnailUrl(property, index),
    );
  }
  if (property.gallery_images?.length) return property.gallery_images;
  if (Array.isArray(property.images) && property.images.length > 0) return property.images;
  if (typeof property.images === 'string' && property.images) return [property.images];
  return [CARD_FALLBACK];
}

function hasEmbeddedImageData(property: Property) {
  const first = getPropertyFirstImage(property);
  return (
    property.gallery_images?.some(image => typeof image === 'string' && image.startsWith('data:image/')) ||
    (Array.isArray(property.images) && property.images.some(img => typeof img === 'string' && img.startsWith('data:image/'))) ||
    first.startsWith('data:image/')
  );
}

export function stripPropertyImagesForApi(property: Property): Property {
  const galleryCount = property.gallery_images?.length || (property.images?.startsWith('data:') ? 1 : 0);
  if (!property.id || !hasEmbeddedImageData(property)) {
    const { internal_notes: _internal, ...rest } = property;
    return rest;
  }

  const urls = Array.from({ length: Math.max(galleryCount, 1) }, (_, index) =>
    `/property-images/${encodeURIComponent(property.id)}/${index}.jpg`,
  );

  const { internal_notes: _internal, ...rest } = property;
  return {
    ...rest,
    images: urls[0],
    gallery_images: urls,
  };
}

/**
 * Danh sách admin: thay ảnh base64 bằng URL tĩnh nhưng giữ đủ nội dung khác
 * (ghi chú nội bộ, mô tả) để không phải tải lại chi tiết cho thao tác phụ.
 */
export function stripEmbeddedImagesForList(property: Property): Property {
  const gallery = Array.isArray(property.gallery_images) ? property.gallery_images : [];
  const images = Array.isArray(property.images) ? property.images : [property.images];
  const hasEmbedded =
    (typeof property.images === 'string' && property.images.startsWith('data:image/')) ||
    gallery.some(image => typeof image === 'string' && image.startsWith('data:image/')) ||
    images.some(image => typeof image === 'string' && image.startsWith('data:image/'));
  if (!property.id || !hasEmbedded) return property;

  const count = Math.max(gallery.length || images.filter(Boolean).length, 1);
  const urls = Array.from(
    { length: count },
    (_, index) => `/property-images/${encodeURIComponent(property.id)}/${index}.jpg`,
  );
  return { ...property, images: urls[0], gallery_images: urls };
}
