import { RESERVED_SLUGS } from './siteConfig';

export const FOOTER_LEGAL = [
  { label: 'Chính sách bảo mật', href: '/chinh-sach-bao-mat' },
  { label: 'Điều khoản sử dụng', href: '/dieu-khoan-su-dung' },
  { label: 'Chính sách cookie', href: '/chinh-sach-cookie' },
  { label: 'Miễn trừ trách nhiệm', href: '/mien-tru-trach-nhiem' },
  { label: 'Chính sách đăng tin', href: '/chinh-sach-dang-tin' },
];

export const SEO_LANDING_SLUGS = [
  'dau-tu-da-nang',
  'dau-tu-nam-da-nang',
  'dau-tu-fpt-city',
  'can-ho-da-nang-cho-thue',
  'can-ho-dau-tu-da-nang',
  'nha-dau-tu-ha-noi-mua-bat-dong-san-da-nang',
  'dat-nen-nam-da-nang',
] as const;

export { PROJECT_SLUGS } from './portfolioHub';

export function isReservedSlug(slug: string) {
  return RESERVED_SLUGS.has(slug.toLowerCase());
}

export function isPropertySlugCandidate(slug: string) {
  const normalized = decodeURIComponent(slug || '').toLowerCase();
  if (!normalized || isReservedSlug(normalized)) return false;
  return true;
}
