/**
 * Pure client-side formulas for the /tien-ich tools.
 * No network, no persistence. Every number is an estimate with an explicit
 * formula so the UI can show how it was derived.
 */

export type Gender = 'male' | 'female';

export function parseNumber(value: string): number {
  const normalized = String(value ?? '').replace(/\./g, '').replace(',', '.').trim();
  const parsed = Number(normalized);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function formatVnd(value: number): string {
  if (!Number.isFinite(value)) return '0 đ';
  return `${Math.round(value).toLocaleString('vi-VN')} đ`;
}

export function formatTy(value: number): string {
  if (!Number.isFinite(value)) return '0 tỷ';
  return `${value.toFixed(2).replace('.', ',')} tỷ`;
}

export function formatPercent(value: number, digits = 2): string {
  if (!Number.isFinite(value)) return '0%';
  return `${value.toFixed(digits).replace('.', ',')}%`;
}

export function formatMillion(value: number): string {
  return `${Math.round(value).toLocaleString('vi-VN')} triệu`;
}

/* ------------------------------- Loans ---------------------------------- */

export type LoanMethod = 'diminishing' | 'annuity';

export interface LoanRow {
  month: number;
  opening: number;
  principal: number;
  interest: number;
  payment: number;
  closing: number;
}

export interface LoanResult {
  rows: LoanRow[];
  totalInterest: number;
  totalPayment: number;
  firstPayment: number;
  monthlyPayment: number;
  method: LoanMethod;
}

export function buildLoanSchedule(
  principal: number,
  annualRatePct: number,
  months: number,
  method: LoanMethod = 'diminishing',
): LoanResult {
  const safeMonths = Math.max(1, Math.round(months));
  const monthlyRate = Math.max(0, annualRatePct) / 100 / 12;
  const safePrincipal = Math.max(0, principal);
  const rows: LoanRow[] = [];
  let opening = safePrincipal;
  let totalInterest = 0;

  if (method === 'annuity') {
    const payment = monthlyRate > 0
      ? opening * monthlyRate / (1 - Math.pow(1 + monthlyRate, -safeMonths))
      : opening / safeMonths;
    for (let month = 1; month <= safeMonths; month += 1) {
      const interest = opening * monthlyRate;
      const principalPart = Math.min(opening, payment - interest);
      const closing = Math.max(0, opening - principalPart);
      rows.push({ month, opening, principal: principalPart, interest, payment: principalPart + interest, closing });
      totalInterest += interest;
      opening = closing;
    }
    return {
      rows,
      totalInterest,
      totalPayment: safePrincipal + totalInterest,
      firstPayment: rows[0]?.payment ?? 0,
      monthlyPayment: payment,
      method,
    };
  }

  const monthlyPrincipal = opening / safeMonths;
  for (let month = 1; month <= safeMonths; month += 1) {
    const interest = opening * monthlyRate;
    const principalPart = Math.min(opening, monthlyPrincipal);
    const closing = Math.max(0, opening - principalPart);
    rows.push({ month, opening, principal: principalPart, interest, payment: principalPart + interest, closing });
    totalInterest += interest;
    opening = closing;
  }
  return {
    rows,
    totalInterest,
    totalPayment: safePrincipal + totalInterest,
    firstPayment: rows[0]?.payment ?? 0,
    monthlyPayment: rows[0]?.payment ?? 0,
    method,
  };
}

/* ---------------------------- Transfer costs ----------------------------- */

export const TRANSFER_LAW_SOURCE =
  'Tham chiếu Luật Thuế TNCN, Nghị định về lệ phí trước bạ và biểu phí công chứng đang áp dụng tại Đà Nẵng';
export const TRANSFER_LAW_AS_OF = '2026-12-01';

export interface TransferBreakdown {
  registrationFee: number;
  notaryFee: number;
  sellerIncomeTax: number;
  buyerTotal: number;
  sellerTotal: number;
  transactionTotal: number;
}

/** Buyer pays 0.5% registration + notary; seller pays 2% PIT (common practice). */
export function transferBreakdown(value: number, notaryRatePct = 0.1): TransferBreakdown {
  const registrationFee = value * 0.005;
  const notaryFee = Math.max(100_000, value * (notaryRatePct / 100));
  const sellerIncomeTax = value * 0.02;
  return {
    registrationFee,
    notaryFee,
    sellerIncomeTax,
    buyerTotal: registrationFee + notaryFee,
    sellerTotal: sellerIncomeTax,
    transactionTotal: registrationFee + notaryFee + sellerIncomeTax,
  };
}

/* ----------------------------- Rental yield ------------------------------ */

export interface RentalYieldResult {
  grossYieldPct: number;
  netYieldPct: number;
  annualGross: number;
  annualNet: number;
}

export function rentalYieldBreakdown(
  purchasePrice: number,
  monthlyRent: number,
  monthlyCosts = 0,
  vacancyPct = 0,
): RentalYieldResult {
  const annualGross = monthlyRent * 12;
  const annualNet = (monthlyRent - monthlyCosts) * 12 * (1 - vacancyPct / 100);
  return {
    annualGross,
    annualNet,
    grossYieldPct: purchasePrice > 0 ? (annualGross / purchasePrice) * 100 : 0,
    netYieldPct: purchasePrice > 0 ? (annualNet / purchasePrice) * 100 : 0,
  };
}

/* --------------------------- Construction cost --------------------------- */

export interface ConstructionResult {
  floorArea: number;
  foundationArea: number;
  roofArea: number;
  totalArea: number;
  totalCost: number;
}

export function constructionBreakdown(
  landArea: number,
  floors: number,
  unitCostPerM2: number,
  foundationPct = 30,
  roofPct = 50,
): ConstructionResult {
  const floorArea = landArea * Math.max(1, floors);
  const foundationArea = landArea * (foundationPct / 100);
  const roofArea = landArea * (roofPct / 100);
  const totalArea = floorArea + foundationArea + roofArea;
  return {
    floorArea,
    foundationArea,
    roofArea,
    totalArea,
    totalCost: totalArea * unitCostPerM2,
  };
}

/* ---------------------------- Affordability ------------------------------ */

export interface AffordabilityResult {
  monthlyBudget: number;
  maxLoan: number;
  maxHomeValue: number;
}

export function affordabilityBreakdown(
  incomeMillion: number,
  debtMillion: number,
  downPayment: number,
  annualRatePct: number,
  years: number,
  dtiPct = 50,
): AffordabilityResult {
  const monthlyBudget = Math.max(0, incomeMillion - debtMillion) * (dtiPct / 100) * 1_000_000;
  const months = Math.max(1, Math.round(years * 12));
  const monthlyRate = Math.max(0, annualRatePct) / 100 / 12;
  const maxLoan = monthlyRate > 0
    ? monthlyBudget * (1 - Math.pow(1 + monthlyRate, -months)) / monthlyRate
    : monthlyBudget * months;
  return { monthlyBudget, maxLoan, maxHomeValue: maxLoan + downPayment };
}

/* ------------------------------ Price / m² ------------------------------- */

export interface PricePerM2Result {
  pricePerM2: number;
  totalPrice: number;
}

export function pricePerM2Breakdown(priceTy: number, areaM2: number): PricePerM2Result {
  const totalPrice = priceTy * 1_000_000_000;
  return {
    totalPrice,
    pricePerM2: areaM2 > 0 ? totalPrice / areaM2 : 0,
  };
}

/* ------------------------------- Commission ------------------------------ */

export interface CommissionResult {
  commission: number;
  netIncome: number;
  totalCost: number;
}

export function commissionBreakdown(
  priceTy: number,
  ratePct: number,
  bonusMillion = 0,
  adCostMillion = 0,
  otherCostMillion = 0,
): CommissionResult {
  const commission = priceTy * 1_000_000_000 * (ratePct / 100) + bonusMillion * 1_000_000;
  const totalCost = (adCostMillion + otherCostMillion) * 1_000_000;
  return { commission, netIncome: commission - totalCost, totalCost };
}

/* ------------------------------- Can Chi -------------------------------- */

export const CAN = ['Giáp', 'Ất', 'Bính', 'Đinh', 'Mậu', 'Kỷ', 'Canh', 'Tân', 'Nhâm', 'Quý'] as const;
export const CHI = ['Tý', 'Sửu', 'Dần', 'Mão', 'Thìn', 'Tỵ', 'Ngọ', 'Mùi', 'Thân', 'Dậu', 'Tuất', 'Hợi'] as const;

export const CAN_ELEMENT = ['Mộc', 'Mộc', 'Hỏa', 'Hỏa', 'Thổ', 'Thổ', 'Kim', 'Kim', 'Thủy', 'Thủy'] as const;
export const CHI_ELEMENT = ['Thủy', 'Thổ', 'Mộc', 'Mộc', 'Thổ', 'Hỏa', 'Hỏa', 'Thổ', 'Kim', 'Kim', 'Thổ', 'Thủy'] as const;

const NAP_AM_PAIRS: Array<{ name: string; element: string }> = [
  { name: 'Hải Trung Kim', element: 'Kim' },
  { name: 'Lô Trung Hỏa', element: 'Hỏa' },
  { name: 'Đại Lâm Mộc', element: 'Mộc' },
  { name: 'Lộ Bàng Thổ', element: 'Thổ' },
  { name: 'Kiếm Phong Kim', element: 'Kim' },
  { name: 'Sơn Đầu Hỏa', element: 'Hỏa' },
  { name: 'Giản Hạ Thủy', element: 'Thủy' },
  { name: 'Thành Đầu Thổ', element: 'Thổ' },
  { name: 'Bạch Lạp Kim', element: 'Kim' },
  { name: 'Dương Liễu Mộc', element: 'Mộc' },
  { name: 'Tuyền Trung Thủy', element: 'Thủy' },
  { name: 'Ốc Thượng Thổ', element: 'Thổ' },
  { name: 'Tích Lịch Hỏa', element: 'Hỏa' },
  { name: 'Tùng Bách Mộc', element: 'Mộc' },
  { name: 'Trường Lưu Thủy', element: 'Thủy' },
  { name: 'Sa Trung Kim', element: 'Kim' },
  { name: 'Sơn Hạ Hỏa', element: 'Hỏa' },
  { name: 'Bình Địa Mộc', element: 'Mộc' },
  { name: 'Bích Thượng Thổ', element: 'Thổ' },
  { name: 'Kim Bạch Kim', element: 'Kim' },
  { name: 'Phúc Đăng Hỏa', element: 'Hỏa' },
  { name: 'Thiên Hà Thủy', element: 'Thủy' },
  { name: 'Đại Trạch Thổ', element: 'Thổ' },
  { name: 'Thoa Xuyến Kim', element: 'Kim' },
  { name: 'Tang Đố Mộc', element: 'Mộc' },
  { name: 'Đại Khê Thủy', element: 'Thủy' },
  { name: 'Sa Trung Thổ', element: 'Thổ' },
  { name: 'Thiên Thượng Hỏa', element: 'Hỏa' },
  { name: 'Thạch Lựu Mộc', element: 'Mộc' },
  { name: 'Đại Hải Thủy', element: 'Thủy' },
];

export interface CanChi {
  year: number;
  canIndex: number;
  chiIndex: number;
  can: string;
  chi: string;
  label: string;
}

export function canChiYear(year: number): CanChi {
  const canIndex = ((year - 4) % 10 + 10) % 10;
  const chiIndex = ((year - 4) % 12 + 12) % 12;
  return {
    year,
    canIndex,
    chiIndex,
    can: CAN[canIndex],
    chi: CHI[chiIndex],
    label: `${CAN[canIndex]} ${CHI[chiIndex]}`,
  };
}

export function napAm(year: number) {
  const cycleIndex = ((year - 4) % 60 + 60) % 60;
  return NAP_AM_PAIRS[Math.floor(cycleIndex / 2)];
}

/* ------------------------------ Bát Trạch ------------------------------- */

export interface KuaInfo {
  kua: number;
  label: string;
  group: 'Đông tứ mệnh' | 'Tây tứ mệnh';
}

const KUA_LABELS: Record<number, string> = {
  1: 'Khảm', 2: 'Khôn', 3: 'Chấn', 4: 'Tốn', 6: 'Càn', 7: 'Đoài', 8: 'Cấn', 9: 'Ly',
};

export function reduceDigits(value: number): number {
  let n = Math.abs(Math.trunc(value));
  while (n >= 10) {
    n = String(n).split('').reduce((sum, digit) => sum + Number(digit), 0);
  }
  return n;
}

export function cungPhi(year: number, gender: Gender): KuaInfo {
  const sum = reduceDigits(year);
  let kua = gender === 'male' ? 11 - sum : 4 + sum;
  kua = reduceDigits(kua);
  if (kua === 5) kua = gender === 'male' ? 2 : 8;
  return {
    kua,
    label: KUA_LABELS[kua] || '',
    group: [1, 3, 4, 9].includes(kua) ? 'Đông tứ mệnh' : 'Tây tứ mệnh',
  };
}

export interface DirectionStar {
  direction: string;
  star: string;
  quality: 'good' | 'bad';
}

const BAT_TRACH_TABLE: Record<number, Array<[string, string]>> = {
  1: [['Đông Nam', 'Sinh Khí'], ['Đông', 'Thiên Y'], ['Nam', 'Diên Niên'], ['Bắc', 'Phục Vị'], ['Tây Nam', 'Tuyệt Mệnh'], ['Đông Bắc', 'Ngũ Quỷ'], ['Tây Bắc', 'Lục Sát'], ['Tây', 'Họa Hại']],
  2: [['Đông Bắc', 'Sinh Khí'], ['Tây', 'Thiên Y'], ['Tây Bắc', 'Diên Niên'], ['Tây Nam', 'Phục Vị'], ['Bắc', 'Tuyệt Mệnh'], ['Đông', 'Ngũ Quỷ'], ['Nam', 'Lục Sát'], ['Đông Nam', 'Họa Hại']],
  3: [['Nam', 'Sinh Khí'], ['Bắc', 'Thiên Y'], ['Đông Nam', 'Diên Niên'], ['Đông', 'Phục Vị'], ['Tây', 'Tuyệt Mệnh'], ['Tây Bắc', 'Ngũ Quỷ'], ['Đông Bắc', 'Lục Sát'], ['Tây Nam', 'Họa Hại']],
  4: [['Bắc', 'Sinh Khí'], ['Nam', 'Thiên Y'], ['Đông', 'Diên Niên'], ['Đông Nam', 'Phục Vị'], ['Đông Bắc', 'Tuyệt Mệnh'], ['Tây Nam', 'Ngũ Quỷ'], ['Tây', 'Lục Sát'], ['Tây Bắc', 'Họa Hại']],
  6: [['Tây', 'Sinh Khí'], ['Đông Bắc', 'Thiên Y'], ['Tây Nam', 'Diên Niên'], ['Tây Bắc', 'Phục Vị'], ['Nam', 'Tuyệt Mệnh'], ['Đông', 'Ngũ Quỷ'], ['Bắc', 'Lục Sát'], ['Đông Nam', 'Họa Hại']],
  7: [['Tây Bắc', 'Sinh Khí'], ['Tây Nam', 'Thiên Y'], ['Đông Bắc', 'Diên Niên'], ['Tây', 'Phục Vị'], ['Đông', 'Tuyệt Mệnh'], ['Nam', 'Ngũ Quỷ'], ['Đông Nam', 'Lục Sát'], ['Bắc', 'Họa Hại']],
  8: [['Tây Nam', 'Sinh Khí'], ['Tây Bắc', 'Thiên Y'], ['Tây', 'Diên Niên'], ['Đông Bắc', 'Phục Vị'], ['Đông Nam', 'Tuyệt Mệnh'], ['Bắc', 'Ngũ Quỷ'], ['Đông', 'Lục Sát'], ['Nam', 'Họa Hại']],
  9: [['Đông', 'Sinh Khí'], ['Đông Nam', 'Thiên Y'], ['Bắc', 'Diên Niên'], ['Nam', 'Phục Vị'], ['Tây Bắc', 'Tuyệt Mệnh'], ['Tây', 'Ngũ Quỷ'], ['Tây Nam', 'Lục Sát'], ['Đông Bắc', 'Họa Hại']],
};

export function batTrachDirections(kua: number): DirectionStar[] {
  const table = BAT_TRACH_TABLE[kua] || BAT_TRACH_TABLE[1];
  return table.map(([direction, star], index) => ({
    direction,
    star,
    quality: index < 4 ? 'good' : 'bad',
  }));
}

const DIRECTIONS = ['Bắc', 'Đông Bắc', 'Đông', 'Đông Nam', 'Nam', 'Tây Nam', 'Tây', 'Tây Bắc'];

export function directionFromDegrees(degrees: number): string {
  const normalized = ((degrees % 360) + 360) % 360;
  return DIRECTIONS[Math.round(normalized / 45) % 8];
}

/* ------------------------------ Lỗ Ban ---------------------------------- */

export const LO_BAN_RULERS = [
  { value: 42.9, label: '42,9 cm — Thông thủy' },
  { value: 38.8, label: '38,8 cm — Âm phần' },
  { value: 52.2, label: '52,2 cm — Dương trạch' },
] as const;

const LO_BAN_CUNG = ['Tài', 'Bệnh', 'Ly', 'Nghĩa', 'Quan', 'Kiếp', 'Hại', 'Bản'];
const LO_BAN_GOOD = [0, 3, 4, 7];

export interface LoBanResult {
  ruler: number;
  cung: string;
  good: boolean;
  cungIndex: number;
  positionInCung: number;
}

export function loBanMeasurement(cm: number, ruler = 42.9): LoBanResult {
  const safeRuler = ruler > 0 ? ruler : 42.9;
  const remainder = ((cm % safeRuler) + safeRuler) % safeRuler;
  const cungSize = safeRuler / 8;
  const cungIndex = Math.floor(remainder / cungSize) % 8;
  return {
    ruler: safeRuler,
    cung: LO_BAN_CUNG[cungIndex],
    good: LO_BAN_GOOD.includes(cungIndex),
    cungIndex,
    positionInCung: remainder - cungIndex * cungSize,
  };
}

/* ------------------------------ Lunar date ------------------------------ */

export interface LunarDate {
  year: number;
  month: number;
  day: number;
  leap: boolean;
}

const LUNAR_FORMAT = new Intl.DateTimeFormat('en-u-ca-chinese', {
  year: 'numeric',
  month: 'numeric',
  day: 'numeric',
  timeZone: 'Asia/Ho_Chi_Minh',
});

/** Solar date → Vietnamese lunar date (Intl Chinese calendar, Asia/Ho_Chi_Minh). */
export function lunarFromSolar(year: number, month: number, day: number): LunarDate {
  const date = new Date(Date.UTC(year, month - 1, day, 5)); // ~12:00 Asia/Ho_Chi_Minh
  const parts = LUNAR_FORMAT.formatToParts(date);
  const monthRaw = parts.find(part => part.type === 'month')?.value || '1';
  const dayRaw = parts.find(part => part.type === 'day')?.value || '1';
  const yearRaw =
    parts.find(part => (part.type as string) === 'relatedYear' || part.type === 'year')?.value || '';
  return {
    year: Number(yearRaw) || year,
    month: Number(monthRaw.replace(/\D/g, '')) || 1,
    day: Number(dayRaw.replace(/\D/g, '')) || 1,
    leap: /bis/i.test(monthRaw),
  };
}

/** Lunar date → solar date. Leap months are ignored (returns the regular month). */
export function lunarToSolar(lunarYear: number, month: number, day: number): { year: number; month: number; day: number } | null {
  const start = Date.UTC(lunarYear, 0, 1);
  for (let offset = 0; offset < 430; offset += 1) {
    const current = new Date(start + offset * 86_400_000);
    const y = current.getUTCFullYear();
    const m = current.getUTCMonth() + 1;
    const d = current.getUTCDate();
    const lunar = lunarFromSolar(y, m, d);
    if (lunar.year === lunarYear && lunar.month === month && lunar.day === day) {
      return { year: y, month: m, day: d };
    }
  }
  return null;
}

/* ----------------------------- Good days -------------------------------- */

export const DAY_OFFICERS = ['Kiến', 'Trừ', 'Mãn', 'Bình', 'Định', 'Chấp', 'Phá', 'Nguy', 'Thành', 'Thâu', 'Khai', 'Bế'] as const;
const GOOD_OFFICERS = new Set([1, 4, 5, 8, 10]);

export function dayCanChi(year: number, month: number, day: number): { can: string; chi: string; chiIndex: number; label: string } {
  const jdn = Math.floor(Date.UTC(year, month - 1, day) / 86_400_000 + 2_440_587.5);
  const canIndex = ((jdn + 10) % 10 + 10) % 10;
  const chiIndex = ((jdn + 2) % 12 + 12) % 12;
  return { can: CAN[canIndex], chi: CHI[chiIndex], chiIndex, label: `${CAN[canIndex]} ${CHI[chiIndex]}` };
}

export function dayOfficer(dayChiIndex: number, lunarMonth: number): { officer: string; index: number; good: boolean } {
  const monthBranch = (lunarMonth + 1) % 12;
  const index = ((dayChiIndex - monthBranch) % 12 + 12) % 12;
  return { officer: DAY_OFFICERS[index], index, good: GOOD_OFFICERS.has(index) };
}

/* --------------------------- Hoàng đạo hours ----------------------------- */

export const HOUR_RANGES = [
  '23:00–00:59', '01:00–02:59', '03:00–04:59', '05:00–06:59', '07:00–08:59', '09:00–10:59',
  '11:00–12:59', '13:00–14:59', '15:00–16:59', '17:00–18:59', '19:00–20:59', '21:00–22:59',
];

/** Thanh Long starts at the second branch below; good gods offset 0,1,4,5,7,10. */
export function auspiciousHours(dayChiIndex: number): Array<{ branch: string; range: string; star: string }> {
  const start = (8 + 2 * Math.floor(dayChiIndex / 2)) % 12;
  const stars = ['Thanh Long', 'Minh Đường', 'Kim Quỹ', 'Thiên Đức', 'Ngọc Đường', 'Tư Mệnh'];
  return [0, 1, 4, 5, 7, 10].map((offset, index) => {
    const branchIndex = (start + offset) % 12;
    return { branch: CHI[branchIndex], range: HOUR_RANGES[branchIndex], star: stars[index] };
  });
}

/* ----------------------------- Age checks ------------------------------- */

export function kimLau(age: number): boolean {
  return [1, 3, 6, 8].includes(age % 9);
}

export function hoangOc(age: number): { good: boolean; label: string } {
  const remainder = age % 6;
  const labels = ['Lục Hoang Ốc', 'Nhất Cát', 'Nhì Nghi', 'Tam Địa Sát', 'Tứ Tấn Tài', 'Ngũ Thọ Tử'];
  return { good: [1, 2, 4].includes(remainder), label: labels[remainder] };
}

const TAM_TAI_GROUPS: number[][] = [
  [2, 3, 4], // năm hạn Dần, Mão, Thìn của nhóm Thân–Tý–Thìn
  [11, 0, 1], // năm hạn Hợi, Tý, Sửu của nhóm Tỵ–Dậu–Sửu
  [8, 9, 10], // năm hạn Thân, Dậu, Tuất của nhóm Dần–Ngọ–Tuất
  [5, 6, 7], // năm hạn Tỵ, Ngọ, Mùi của nhóm Hợi–Mão–Mùi
];

export function tamTai(birthChiIndex: number, targetYear: number): boolean {
  const groupIndex = birthChiIndex % 4;
  const targetChi = canChiYear(targetYear).chiIndex;
  return TAM_TAI_GROUPS[groupIndex].includes(targetChi);
}

/* ------------------------------- Sao hạn -------------------------------- */

const SAO_NAM = ['La Hầu', 'Thổ Tú', 'Thủy Diệu', 'Thái Bạch', 'Thái Dương', 'Vân Hớn', 'Kế Đô', 'Thái Âm', 'Mộc Đức'];
const SAO_NU = ['Kế Đô', 'Vân Hớn', 'Mộc Đức', 'Thái Âm', 'Thổ Tú', 'La Hầu', 'Thái Dương', 'Thái Bạch', 'Thủy Diệu'];

export function saoHan(birthYear: number, targetYear: number, gender: Gender) {
  const age = targetYear - birthYear + 1;
  const index = ((age - 1) % 9 + 9) % 9;
  const list = gender === 'male' ? SAO_NAM : SAO_NU;
  const good = ['Thái Dương', 'Thái Âm', 'Mộc Đức', 'Thủy Diệu'].includes(list[index]);
  return { age, star: list[index], good };
}
