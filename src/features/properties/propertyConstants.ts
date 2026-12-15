export const PROPERTY_TYPE_OPTIONS = ['Đất nền', 'Nhà Phố', 'Căn Hộ', 'Shophouse', 'Kho xưởng', 'Nhà hàng', 'Khách sạn', 'Biệt thự', 'Villa', 'Khác'];

/** Case/diacritic-insensitive key so "Đất nền", "dat-nen" and NFD text compare equal. */
export function normalizeOptionKey(value: string | null | undefined) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/đ/g, 'd')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Map any stored variant back to the canonical dropdown option when possible. */
export function canonicalOptionValue(
  value: string | null | undefined,
  options: readonly string[],
): string {
  const raw = String(value || '').trim();
  if (!raw) return '';
  const key = normalizeOptionKey(raw);
  return options.find(option => normalizeOptionKey(option) === key) || raw;
}

/** Keep current value selectable even when it is not in the canonical list. */
export function withSelectedOption(options: readonly string[], value: string): string[] {
  return value && !options.includes(value) ? [value, ...options] : [...options];
}
export const TRANSACTION_TYPE_OPTIONS = ['Bán', 'Cho thuê'];
export const DIRECTION_OPTIONS = ['Đông', 'Tây', 'Nam', 'Bắc', 'Đông Nam', 'Đông Bắc', 'Tây Nam', 'Tây Bắc'];
export const LEGAL_STATUS_OPTIONS = ['Sổ đỏ', 'Sổ hồng', 'Sổ hồng riêng', 'Sổ hồng hoàn công', 'Sở hữu lâu dài', 'Sở hữu 50 năm', 'Hợp đồng mua bán', 'Đang chờ sổ'];
export const PROPERTY_STATUS_OPTIONS = [
  { value: 'available', label: 'Đang bán/cho thuê' },
  { value: 'sold', label: 'Đã bán/đã thuê' },
  { value: 'hidden', label: 'Đã ẩn' }
];

export const createEmptyPropertyForm = () => ({
  title: '', transaction_type: 'Bán', type: 'Đất nền', location: '', area: '', floor_area: '', price: '',
  legal_status: 'Sổ đỏ', direction: 'Đông', road_width: '',
  floors: '', bedrooms: '', bathrooms: '', garage: false, pool: false,
  description: '', rich_description: '', internal_notes: '', images: '', gallery_images: [] as string[],
  sale_status: 'available', is_featured: false, selling_points: '',
  project_name: '', market_zone: '', listing_source: 'broker' as '' | 'broker' | 'owner',
});

