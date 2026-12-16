import { buildTitle } from './utils/buildTitle';
import { normalizeCanonical } from './utils/normalizeCanonical';

function resolveSiteUrl(): string {
  const configured = String(import.meta.env.VITE_SITE_URL || '').trim().replace(/\/+$/, '');
  if (configured) return configured;
  if (typeof window !== 'undefined' && window.location?.origin) {
    return window.location.origin.replace(/\/+$/, '');
  }
  return 'http://localhost:5173';
}

function resolveSiteDomain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '').toLowerCase();
  } catch {
    return '';
  }
}

const SITE_URL = resolveSiteUrl();
const SITE_DOMAIN = resolveSiteDomain(SITE_URL);
const BRAND_NAME = String(import.meta.env.VITE_BRAND_NAME || '').trim() || 'House & Life';
const HOTLINE_DISPLAY = String(import.meta.env.VITE_HOTLINE || import.meta.env.VITE_HOTLINE_DISPLAY || '').trim() || '0947 92 43 43';
const HOTLINE_DIGITS = HOTLINE_DISPLAY.replace(/\D/g, '');
const HOTLINE_TEL = HOTLINE_DIGITS.startsWith('0')
  ? `+84${HOTLINE_DIGITS.slice(1)}`
  : `+${HOTLINE_DIGITS}`;
const ZALO_URL = String(import.meta.env.VITE_ZALO_URL || '').trim() || (HOTLINE_DIGITS ? `https://zalo.me/${HOTLINE_DIGITS}` : '');
const FACEBOOK_URL = String(import.meta.env.VITE_FACEBOOK_URL || '').trim() || 'https://www.facebook.com/estoria.dn';
const MESSENGER_URL = String(import.meta.env.VITE_MESSENGER_URL || '').trim() || 'https://m.me/estoria.dn';
const CONTACT_EMAIL = String(import.meta.env.VITE_CONTACT_EMAIL || '').trim() || 'linhnguyendn2305@gmail.com';

/** Central SEO & business config — single source of truth for public site */
export const SITE = {
  name: BRAND_NAME,
  brand: SITE_DOMAIN,
  domain: SITE_DOMAIN,
  url: SITE_URL,
  locale: 'vi_VN',
  language: 'vi',
  defaultTitle: `${BRAND_NAME} | BĐS Đà Nẵng - Nhà Phố, Đất Nền Nam Hòa Xuân, Căn Hộ & Cho Thuê`,
  /** Brand motto — Slogan mới */
  tagline: 'Vững tâm an cư - kiến tạo tương lai',
  taglineVi: 'Vững tâm an cư - kiến tạo tương lai',
  defaultDescription:
    `${BRAND_NAME} — Vững tâm an cư, kiến tạo tương lai. Chuyên mua bán nhà phố, đất nền Nam Hòa Xuân, bán và cho thuê căn hộ tại Đà Nẵng. Thông tin minh bạch, pháp lý chuẩn và giỏ hàng cập nhật liên tục.`,
  /** Schema.org RealEstateAgent display name */
  schemaName: `${BRAND_NAME} — Bất Động Sản Đà Nẵng`,
  priceRange: '$$$',
  defaultKeywords: [
    'nhà phố đà nẵng',
    'đất nền nam hòa xuân',
    'bán nhà phố đà nẵng',
    'bán đất nam hòa xuân',
    'bán căn hộ đà nẵng',
    'cho thuê căn hộ đà nẵng',
    'căn hộ dịch vụ đà nẵng',
    'bđs đà nẵng uy tín',
    'bđs sun group đà nẵng',
  ],
  logo: '/logo_hl.png',
  ogImage: '/logo_hl.png',
  foundingDate: '2020',
  areaServed: ['Đà Nẵng', 'Ngũ Hành Sơn', 'Cẩm Lệ', 'Hải Châu', 'Sơn Trà', 'Hòa Vang'],
} as const;

/** Phân khúc & định vị inventory — Tái định vị theo mục tiêu mới */
export const BRAND_FOCUS = {
  nhaPhoDatNen: {
    title: 'Nhà phố & Đất nền Nam Hòa Xuân',
    summary:
      'Trọng tâm cốt lõi: chuyên sâu mua bán nhà phố trung tâm, đất nền Nam Hòa Xuân, đất nền Nam Đà Nẵng — pháp lý an toàn, sổ đỏ sẵn sàng, vị trí đắc địa.',
    productTypes: ['Nhà phố trung tâm', 'Đất nền Nam Hòa Xuân', 'Đất nền Nam Đà Nẵng', 'Shophouse'],
  },
  canHoChoThue: {
    title: 'Bán & Cho thuê Căn hộ',
    summary:
      'Chuyên phân phối căn hộ ở thực, căn hộ cao cấp và căn hộ dịch vụ cho thuê tại Đà Nẵng — tối ưu dòng tiền cho thuê và an cư lâu dài.',
    productTypes: ['Bán căn hộ', 'Cho thuê căn hộ', 'Căn hộ dòng tiền', 'Căn hộ cao cấp'],
  },
  gioHangTiemNang: {
    title: 'Giỏ hàng tiềm năng (Sun Group & BĐS Chọn lọc)',
    summary:
      'Giỏ hàng bất động sản tiềm năng chọn lọc gồm hệ sinh thái Sun Group (Symphony, Cosmo, Ponte) và các tài sản thanh khoản cao tại Đà Nẵng.',
    productTypes: ['Dự án Sun Group', 'BĐS Ven sông & Biển', 'Tài sản đặc biệt'],
  },
  fptCityNote:
    'FPT City và các khu vực lân cận nằm trong giỏ hàng mở rộng Nam Đà Nẵng theo nhu cầu khách hàng.',
  expansion: 'Mở rộng đồng bộ thị trường nhà phố, đất nền và căn hộ cho thuê toàn khu vực Đà Nẵng - Quảng Nam.',
  inventorySummary:
    'Nhà phố · Đất nền Nam Hòa Xuân · Bán & Cho thuê Căn hộ · Giỏ hàng tiềm năng Sun Group.',
} as const;

export const CONTACT = {
  companyName: BRAND_NAME,
  representative: 'Linh Nguyễn',
  title: 'Tư vấn BĐS Đà Nẵng',
  phone: HOTLINE_DIGITS,
  phoneDisplay: HOTLINE_DISPLAY,
  phoneSecondary: HOTLINE_DIGITS,
  phoneSecondaryDisplay: HOTLINE_DISPLAY,
  phoneTel: HOTLINE_TEL,
  phoneSecondaryTel: HOTLINE_TEL,
  /** Hotline thống nhất toàn hệ thống, cấu hình qua VITE_HOTLINE. */
  hotlines: [
    {
      display: HOTLINE_DISPLAY,
      tel: HOTLINE_TEL,
      label: 'Hotline tư vấn BĐS Đà Nẵng',
    },
  ] as const,
  email: CONTACT_EMAIL,
  website: SITE_URL,
  facebook: FACEBOOK_URL,
  messenger: MESSENGER_URL,
  zalo: ZALO_URL,
  address: 'Đà Nẵng, Việt Nam',
  mapEmbed:
    'https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d2318.936374910494!2d108.22900863522636!3d16.08776098646841!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x3142193732fedf65%3A0x9e332e0ce0c2fc5!2zQsSQUyBTdW4gR3JvdXAgxJDDoCBO4bq1bmc!5e1!3m2!1svi!2s!4v1782390629253!5m2!1svi!2s',
  mapLink: 'https://maps.google.com/?q=Da+Nang,+Vietnam',
  workingHours: '8:00 – 21:00 (T2–CN)',
} as const;

/** Thông tin riêng cho trang /lien-he (thương hiệu Hằng Lê BĐS Đà Nẵng). */
export const CONTACT_PAGE = {
  companyName: 'Hằng Lê BĐS Đà Nẵng',
  representative: 'Hằng Lê BĐS Đà Nẵng',
  phoneDisplay: HOTLINE_DISPLAY,
  phoneTel: HOTLINE_TEL,
  phoneSecondaryDisplay: HOTLINE_DISPLAY,
  phoneSecondaryTel: HOTLINE_TEL,
  email: 'hanglethi0211@gmail.com',
  facebook: FACEBOOK_URL,
  facebookDisplay: 'facebook.com/estoria.dn',
  messenger: MESSENGER_URL,
  zalo: ZALO_URL,
  address: 'Cora Tower, Nguyễn Phước Lan, Đà Nẵng',
  mapEmbed:
    'https://www.google.com/maps?q=Cora+Tower,+Nguy%E1%BB%85n+Ph%C6%B0%E1%BB%9Bc+Lan,+%C4%90%C3%A0+N%E1%BA%B5ng&output=embed',
  mapLink: 'https://maps.google.com/?q=Cora+Tower,+Nguyen+Phuoc+Lan,+Da+Nang',
} as const;

export const AUTHOR = {
  slug: 'nguyen-phan-hoang-linh',
  name: 'Linh Nguyễn',
  title: `Tư vấn BĐS Đà Nẵng — ${BRAND_NAME}`,
  expertise: [
    'Nhà phố & Đất nền Nam Hòa Xuân',
    'Bán & Cho thuê Căn hộ Đà Nẵng',
    'Đất nền Nam Đà Nẵng',
    'Giỏ hàng tiềm năng Sun Group',
    'Thẩm định pháp lý & Định giá tài sản',
  ],
  bio:
    `Tư vấn bất động sản ${BRAND_NAME} tại Đà Nẵng: chuyên sâu nhà phố, đất nền Nam Hòa Xuân, căn hộ bán & cho thuê cùng giỏ hàng tiềm năng Sun Group.`,
  url: `${SITE.url}/tac-gia/nguyen-phan-hoang-linh`,
  image: `${SITE.url}/og-author.jpg`,
} as const;

/** Primary conversion CTA — Hanoi investor funnel */
export const PRIMARY_CTA = 'Nhận danh sách cơ hội đầu tư Đà Nẵng';

export const RESERVED_SLUGS = new Set([
  'admin', 'my', 'dashboard', 'api', 'listings', 'bds-da-nang',
  'login', 'register', 'dang-nhap', 'dang-ky',
  'bat-dong-san', 'can-ho', 'dat-nen', 'nha-pho', 'du-an', 'nam-da-nang',
  'can-ho-cao-cap-da-nang', 'dat-nen-nam-hoa-xuan-da-nang',
  'bat-dong-san-nam-da-nang', 'bat-dong-san-dau-tu-da-nang',
  'shophouse', 'shophouse-khoi-de-da-nang', 'bds-dau-tu', 'bds-gia-dau-tu',
  'can-ho-sun-group-da-nang', 'shophouse-sun-group-da-nang',
  'bang-gia-sun-group', 'tin-tuc-dau-tu',
  'kien-thuc-dau-tu', 'tin-thi-truong', 'phan-tich', 'review-khu-vuc',
  'gioi-thieu', 'lien-he', 'chinh-sach-bao-mat', 'dieu-khoan-su-dung',
  'chinh-sach-cookie', 'mien-tru-trach-nhiem', 'chinh-sach-dang-tin', 'dang-tin', 'tac-gia',
  'dau-tu-da-nang', 'dau-tu-nam-da-nang', 'dau-tu-fpt-city',
  'can-ho-da-nang-cho-thue', 'can-ho-dau-tu-da-nang',
  'nha-dau-tu-ha-noi-mua-bat-dong-san-da-nang', 'dat-nen-nam-da-nang',
  'tai-lieu-dau-tu', 'tin-tuc', 'nha-dau-tu', 'moi-gioi',
  'shophouse-sun-da-nang', 'gia-shophouse-sun-da-nang',
  'shophouse-khoi-de-sun-symphony', 'dau-tu-shophouse-sun-da-nang',
  'dong-tien-shophouse-sun', 'cho-thue-shophouse-sun',
  'phap-ly-shophouse-sun', 'chinh-sach-thanh-toan-shophouse-sun',
  'bang-gia-can-ho-sun-da-nang', 'so-sanh-shophouse-va-can-ho-sun',
  'du-an-sun-group-da-nang',
  'nam-hoa-xuan', 'hoa-xuan', 'ngu-hanh-son', 'fpt-city-va-lang-dai-hoc',
  'can-ho-hoa-xuan', 'cho-thue', 'khu-vuc', 'kien-thuc', 'tien-ich', 'duong',
  'property-images', 'sitemap.xml', 'robots.txt',
]);

export function getSiteOrigin(fallback: string = SITE.url): string {
  if (typeof window !== 'undefined' && window.location?.origin) {
    return window.location.origin.replace(/\/+$/, '');
  }
  return fallback.replace(/\/+$/, '');
}

export function absoluteUrl(path: string, origin: string = SITE.url): string {
  if (!path) return origin;
  return normalizeCanonical(path, origin);
}

/** Footer copyright line — includes brand motto */
export function getFooterBrandLine(separator: string = ' — '): string {
  return `${SITE.name}${separator}${SITE.tagline}`;
}

export function formatPageTitle(title: string): string {
  return buildTitle(title, { appendBrand: true, brand: SITE.name });
}
