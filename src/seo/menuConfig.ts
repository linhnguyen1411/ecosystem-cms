import { TOOL_BASE, TOOL_GROUPS } from '../features/tools/toolCatalog';
import { CONTACT } from './siteConfig';

/**
 * Single source for the public main menu, mobile menu, footer link columns and
 * the inventory gates that hide empty clusters. Icons stay in the components;
 * this file is pure data so the server can reuse the same gates.
 */

export type MenuGate = string;

export interface MenuLink {
  label: string;
  href: string;
  description?: string;
  /** Only render when the linked pillar has at least `MENU_MIN_INVENTORY` live listings. */
  gate?: MenuGate;
  /** Dynamic road cluster lookup key from MENU_ROAD_GROUPS. */
  road?: string;
}

export interface MenuColumn {
  title: string;
  links: MenuLink[];
}

export interface MenuItem {
  id: string;
  label: string;
  href: string;
  gate?: MenuGate;
  columns?: MenuColumn[];
  /** Extra paths that should mark this item active (budget pages, aliases). */
  activePaths?: string[];
  /** Dropdown alignment; right for the last items so panels stay in viewport. */
  align?: 'left' | 'right';
  /** Highlighted action button instead of a normal menu item. */
  cta?: boolean;
}

/** A cluster page needs this many live listings before the menu links to it. */
export const MENU_MIN_INVENTORY = 3;

export const MENU_ROAD_GROUPS = [
  { key: 'kieu-phung', label: 'Kiều Phụng', match: 'kieu-phung' },
  { key: 'co-man', label: 'Cổ Mân', match: 'co-man' },
  { key: 'nhan-hoa', label: 'Nhân Hoà', match: 'nhan-hoa' },
  { key: 'ba-tung', label: 'Bá Tùng gần FPT', match: 'ba-tung' },
] as const;

export type MenuRoadGroupKey = (typeof MENU_ROAD_GROUPS)[number]['key'];

/** Quick-post entry. Posting itself resolves the login return path at click time. */
const CONTACT_POST_HREF = '/dang-tin';

const toolColumn = (groupId: (typeof TOOL_GROUPS)[number]['id']): MenuColumn | undefined => {
  const group = TOOL_GROUPS.find(item => item.id === groupId);
  if (!group) return undefined;
  return {
    title: group.title,
    links: group.tools.map(tool => ({
      label: tool.title.length > 34 ? `${tool.title.slice(0, 32)}…` : tool.title,
      href: `${TOOL_BASE}/${tool.slug}`,
      description: tool.primaryKeyword,
    })),
  };
};

const toolColumns = TOOL_GROUPS.map(group => toolColumn(group.id)).filter(
  (column): column is MenuColumn => Boolean(column),
);

export const PRIMARY_MENU: MenuItem[] = [
  {
    id: 'nha-dat-le',
    label: 'Nhà đất lẻ',
    href: '/bat-dong-san',
    activePaths: ['/nha-dat-duoi-4-ty', '/nha-o-ngay-duoi-6-ty'],
    columns: [
      {
        title: 'Theo loại hình',
        links: [
          { label: 'Nhà phố', href: '/nam-hoa-xuan/nha-pho', description: 'Nhà phố đang bán' },
          { label: 'Đất nền', href: '/nam-hoa-xuan/dat-nen', description: 'Đất nền Nam Hòa Xuân' },
          { label: 'Căn hộ', href: '/can-ho-hoa-xuan', description: 'Căn hộ Đà Nẵng' },
          { label: 'Cho thuê', href: '/cho-thue', description: 'Căn hộ, nhà nguyên căn cho thuê' },
        ],
      },
      {
        title: 'Theo ngân sách',
        links: [
          { label: 'Nhà đất dưới 4 tỷ', href: '/nha-dat-duoi-4-ty', gate: '/nha-dat-duoi-4-ty' },
          { label: 'Nhà ở ngay dưới 6 tỷ', href: '/nha-o-ngay-duoi-6-ty', gate: '/nha-o-ngay-duoi-6-ty' },
          { label: 'Tin mới cập nhật', href: '/bat-dong-san' },
        ],
      },
    ],
  },
  {
    id: 'nam-hoa-xuan',
    label: 'Nam Hòa Xuân',
    href: '/nam-hoa-xuan',
    columns: [
      {
        title: 'Loại hình',
        links: [
          { label: 'Đất Nam Hòa Xuân', href: '/nam-hoa-xuan/dat-nen', gate: '/nam-hoa-xuan/dat-nen' },
          { label: 'Nhà Nam Hòa Xuân', href: '/nam-hoa-xuan/nha-pho', gate: '/nam-hoa-xuan/nha-pho' },
          { label: 'Giá đất theo tuyến', href: '/nam-hoa-xuan/gia-dat' },
        ],
      },
      {
        title: 'Theo tuyến đường',
        links: MENU_ROAD_GROUPS.map(group => ({
          label: group.label,
          href: `/nam-hoa-xuan/duong/${group.match}`,
          road: group.key,
        })),
      },
    ],
  },
  {
    id: 'cho-thue',
    label: 'Cho thuê',
    href: '/cho-thue',
    gate: '/cho-thue',
    columns: [
      {
        title: 'Loại hình',
        links: [
          { label: 'Căn hộ cho thuê', href: '/cho-thue/can-ho', gate: '/cho-thue/can-ho' },
          { label: 'Nhà nguyên căn', href: '/cho-thue/nha-nguyen-can', gate: '/cho-thue/nha-nguyen-can' },
          { label: 'Gần FPT/làng đại học', href: '/cho-thue/gan-fpt', gate: '/cho-thue/gan-fpt' },
        ],
      },
    ],
  },
  {
    id: 'du-lieu-gia',
    label: 'Dữ liệu giá',
    href: '/nam-hoa-xuan/gia-dat',
    activePaths: ['/nam-hoa-xuan/gia-dat', '/hoa-xuan', '/can-ho-hoa-xuan/so-sanh'],
    columns: [
      {
        title: 'Bảng giá & so sánh',
        links: [
          { label: 'Giá đất Nam Hòa Xuân', href: '/nam-hoa-xuan/gia-dat' },
          { label: 'Giá nhà Hòa Xuân', href: '/hoa-xuan' },
          { label: 'Giá căn hộ Spana/S-Light', href: '/can-ho-hoa-xuan/so-sanh' },
          { label: 'Bảng giá theo tuyến đường', href: '/nam-hoa-xuan/gia-dat' },
        ],
      },
      {
        title: 'Báo cáo',
        links: [
          { label: 'Báo cáo thị trường', href: '/tin-tuc/chuyen-muc/tin-thi-truong' },
          { label: 'Kiến thức giá thị trường', href: '/kien-thuc/gia-thi-truong' },
        ],
      },
    ],
  },
  {
    id: 'kien-thuc',
    label: 'Kiến thức',
    href: '/kien-thuc',
    columns: [
      {
        title: 'Pháp lý & thị trường',
        links: [
          { label: 'Pháp lý & sổ', href: '/kien-thuc/phap-ly' },
          { label: 'Giá thị trường', href: '/kien-thuc/gia-thi-truong' },
          { label: 'Hạ tầng Nam Đà Nẵng', href: '/kien-thuc/ha-tang' },
        ],
      },
      {
        title: 'Chọn nhà & đầu tư',
        links: [
          { label: 'Phong thủy chọn nhà/hướng', href: '/kien-thuc/phong-thuy' },
          { label: 'Kinh nghiệm mua bán', href: '/kien-thuc/kinh-nghiem-mua-ban' },
          { label: 'Đầu tư cho thuê', href: '/kien-thuc/dau-tu-cho-thue' },
          { label: 'Tin tức', href: '/tin-tuc' },
        ],
      },
    ],
  },
  {
    id: 'tien-ich',
    label: 'Tiện ích',
    href: TOOL_BASE,
    align: 'right',
    columns: toolColumns,
  },
  {
    id: 'lien-he',
    label: 'Liên hệ',
    href: '/lien-he',
    align: 'right',
    columns: [
      {
        title: 'Liên hệ & đăng tin',
        links: [
          { label: 'Thông tin liên hệ', href: '/lien-he' },
          { label: 'Đăng tin', href: CONTACT_POST_HREF },
          { label: 'Dành cho sale', href: '/moi-gioi' },
          { label: 'Chính sách đăng tin', href: '/chinh-sach-dang-tin' },
        ],
      },
    ],
  },
];

/** Kept separate so client code can import the same quick-post target. */
const MENU_CTA_HREF = CONTACT_POST_HREF;

export const MENU_CTA = {
  label: 'Đăng tin',
  href: MENU_CTA_HREF,
} as const;

export const MENU_HOTLINE = {
  label: CONTACT.phoneDisplay,
  tel: CONTACT.phoneTel,
} as const;

export const FOOTER_COLUMNS: MenuColumn[] = [
  {
    title: 'Nhà đất',
    links: [
      { label: 'Nhà đất lẻ', href: '/bat-dong-san' },
      { label: 'Nam Hòa Xuân', href: '/nam-hoa-xuan' },
      { label: 'Đất nền', href: '/nam-hoa-xuan/dat-nen' },
      { label: 'Nhà phố', href: '/nam-hoa-xuan/nha-pho' },
      { label: 'Căn hộ', href: '/can-ho-hoa-xuan' },
      { label: 'Cho thuê', href: '/cho-thue' },
    ],
  },
  {
    title: 'Dữ liệu & kiến thức',
    links: [
      { label: 'Dữ liệu giá', href: '/nam-hoa-xuan/gia-dat' },
      { label: 'Kiến thức', href: '/kien-thuc' },
      { label: 'Phong thủy', href: '/kien-thuc/phong-thuy' },
      { label: 'Tin tức', href: '/tin-tuc' },
      { label: 'Dự án', href: '/du-an' },
      { label: 'Tài liệu đầu tư', href: '/tai-lieu-dau-tu' },
    ],
  },
  {
    title: 'Tiện ích',
    links: [
      { label: 'Tất cả công cụ', href: TOOL_BASE },
      { label: 'Tính lãi vay', href: `${TOOL_BASE}/tinh-lai-vay` },
      { label: 'Thuế phí sang tên', href: `${TOOL_BASE}/thue-phi-sang-ten` },
      { label: 'Hướng nhà theo tuổi', href: `${TOOL_BASE}/huong-nha-theo-tuoi` },
      { label: 'Ngày tốt', href: `${TOOL_BASE}/ngay-tot` },
      { label: 'Công cụ sale', href: `${TOOL_BASE}/tao-tieu-de-tin` },
    ],
  },
  {
    title: 'Về chúng tôi',
    links: [
      { label: 'Liên hệ', href: '/lien-he' },
      { label: 'Đăng tin', href: '/dang-tin' },
      { label: 'Dành cho sale', href: '/moi-gioi' },
      { label: 'Chính sách đăng tin', href: '/chinh-sach-dang-tin' },
      { label: 'Giới thiệu', href: '/gioi-thieu' },
      { label: 'Tác giả', href: '/tac-gia/nguyen-phan-hoang-linh' },
    ],
  },
];

export function isMenuLinkActive(pathname: string, item: Pick<MenuItem, 'href' | 'activePaths'>): boolean {
  const path = pathname.replace(/\/+$/, '') || '/';
  const href = item.href.replace(/\/+$/, '') || '/';
  if (path === href) return true;
  if (href !== '/' && path.startsWith(`${href}/`)) return true;
  return Boolean(item.activePaths?.some(extra => path === extra || path.startsWith(`${extra}/`)));
}

export interface MenuCountsPayload {
  counts: Record<string, number>;
  roads: Record<string, { path: string; street: string; count: number }>;
}

export type MenuCounts = MenuCountsPayload;

/** Apply live inventory gates; links without a gate always render. */
export function resolveMenu(
  menu: MenuItem[],
  counts: MenuCounts | undefined,
): MenuItem[] {
  const countFor = (gate?: string) => (gate ? counts?.counts[gate] ?? 0 : Number.POSITIVE_INFINITY);
  const visible = (link: MenuLink): boolean => {
    if (link.road) return Boolean(counts?.roads[link.road]);
    if (link.gate) return countFor(link.gate) >= MENU_MIN_INVENTORY;
    return true;
  };
  const resolveHref = (link: MenuLink): string =>
    link.road ? counts?.roads[link.road]?.path || link.href : link.href;

  return menu
    .filter(item => (item.gate ? countFor(item.gate) >= MENU_MIN_INVENTORY : true))
    .map(item => {
      if (!item.columns) return item;
      const columns = item.columns
        .map(column => ({
          ...column,
          links: column.links.filter(visible).map(link => ({ ...link, href: resolveHref(link) })),
        }))
        .filter(column => column.links.length > 0);
      return { ...item, columns };
    });
}
