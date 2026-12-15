import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { trackToolUse } from '../../leadGen/analytics';
import {
  CAN_ELEMENT,
  CHI_ELEMENT,
  LO_BAN_RULERS,
  TRANSFER_LAW_AS_OF,
  TRANSFER_LAW_SOURCE,
  affordabilityBreakdown,
  auspiciousHours,
  batTrachDirections,
  buildLoanSchedule,
  canChiYear,
  commissionBreakdown,
  constructionBreakdown,
  cungPhi,
  dayCanChi,
  dayOfficer,
  directionFromDegrees,
  formatPercent,
  formatTy,
  formatVnd,
  hoangOc,
  kimLau,
  loBanMeasurement,
  lunarFromSolar,
  lunarToSolar,
  napAm,
  pricePerM2Breakdown,
  rentalYieldBreakdown,
  saoHan,
  tamTai,
  transferBreakdown,
  type Gender,
  type LoanMethod,
} from '../../features/tools/formulas';

/**
 * Client-side renderers for every tool in /tien-ich. All math comes from
 * features/tools/formulas.ts; nothing is sent to the server and no personal
 * data is persisted.
 */

const DISCLAIMER =
  'Kết quả chỉ mang tính tham khảo, không thay thế báo giá chính thức từ ngân hàng, cơ quan thuế hoặc đơn vị tư vấn.';

const OCCULT_NOTE =
  'Nội dung phong thủy và tử vi mang tính tham khảo, giải trí. Không cam kết tài lộc, sức khỏe hay kết quả giao dịch. Dữ liệu ngày sinh chỉ xử lý trên trình duyệt, không lưu lại.';

type Tone = 'neutral' | 'good' | 'bad' | 'accent';

const GENDER_OPTIONS = [
  { value: 'male', label: 'Nam' },
  { value: 'female', label: 'Nữ' },
];

const LOAN_METHOD_OPTIONS = [
  { value: 'diminishing', label: 'Dư nợ giảm dần' },
  { value: 'annuity', label: 'Niên kim (trả đều)' },
];

function num(value: string): number {
  const parsed = Number(String(value).replace(',', '.'));
  return Number.isFinite(parsed) ? parsed : 0;
}

function perM2Label(value: number): string {
  if (!value) return '—';
  return `${(value / 1_000_000).toFixed(1).replace('.', ',')} triệu/m²`;
}

function todayInput(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}

function parseDateInput(value: string): { year: number; month: number; day: number } | null {
  const [year, month, day] = value.split('-').map(Number);
  if (!year || !month || !day) return null;
  return { year, month, day };
}

function formatDateVN(year: number, month: number, day: number): string {
  return `${String(day).padStart(2, '0')}/${String(month).padStart(2, '0')}/${year}`;
}

function formatIsoDate(iso: string): string {
  const [year, month, day] = iso.split('-');
  return `${day}/${month}/${year}`;
}

/* ------------------------------- Shared UI ------------------------------- */

function Field(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  suffix?: string;
  type?: string;
  min?: number;
  max?: number;
  step?: string | number;
  placeholder?: string;
}) {
  const type = props.type || 'number';
  const numeric = type === 'number';
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-semibold text-slate-700">{props.label}</span>
      <span className="flex items-center gap-2">
        <input
          type={type}
          inputMode={numeric ? 'decimal' : undefined}
          min={numeric ? props.min : undefined}
          max={numeric ? props.max : undefined}
          step={numeric ? (props.step ?? 'any') : undefined}
          value={props.value}
          placeholder={props.placeholder}
          onChange={event => props.onChange(event.target.value)}
          className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-invest-blue focus:outline-none focus:ring-2 focus:ring-invest-blue/20"
        />
        {props.suffix ? <span className="shrink-0 text-xs text-slate-500">{props.suffix}</span> : null}
      </span>
    </label>
  );
}

function SelectField(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-semibold text-slate-700">{props.label}</span>
      <select
        value={props.value}
        onChange={event => props.onChange(event.target.value)}
        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-invest-blue focus:outline-none focus:ring-2 focus:ring-invest-blue/20"
      >
        {props.options.map(option => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function Result(props: { label: string; value: string; strong?: boolean; tone?: Tone; hint?: string }) {
  const tone = props.tone || 'neutral';
  const box =
    tone === 'good'
      ? 'border-emerald-200 bg-emerald-50'
      : tone === 'bad'
        ? 'border-rose-200 bg-rose-50'
        : props.strong
          ? 'border-invest-blue/30 bg-invest-blue/5'
          : 'border-slate-200 bg-slate-50';
  const text =
    tone === 'good'
      ? 'text-emerald-700'
      : tone === 'bad'
        ? 'text-rose-700'
        : props.strong
          ? 'text-invest-blue'
          : 'text-slate-900';
  return (
    <div className={`rounded-lg border p-3 ${box}`}>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{props.label}</p>
      <p className={`mt-1 ${props.strong || tone !== 'neutral' ? 'text-xl font-extrabold' : 'text-lg font-bold'} ${text}`}>
        {props.value}
      </p>
      {props.hint ? <p className="mt-1 text-xs text-slate-500">{props.hint}</p> : null}
    </div>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="text-xs leading-relaxed text-slate-500">{children}</p>;
}

function StatusBadge({
  good,
  goodLabel = 'Tốt',
  badLabel = 'Cần thận trọng',
}: {
  good: boolean;
  goodLabel?: string;
  badLabel?: string;
}) {
  return (
    <span
      className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${
        good ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
      }`}
    >
      {good ? goodLabel : badLabel}
    </span>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
          <tr>
            {head.map((cell, index) => (
              <th key={index} className="whitespace-nowrap px-3 py-2 font-semibold">
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => (
                <td key={cellIndex} className="whitespace-nowrap px-3 py-2 text-slate-700">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ActionButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-lg bg-invest-blue px-3 py-2 text-xs font-semibold text-white transition hover:bg-invest-blue/90 focus:outline-none focus-visible:ring-2 focus-visible:ring-invest-blue/40"
    >
      {children}
    </button>
  );
}

/* ---------------------------- Financial tools ---------------------------- */

function LoanCalculator() {
  const [loan, setLoan] = useState('3');
  const [rate, setRate] = useState('9');
  const [years, setYears] = useState('20');
  const [method, setMethod] = useState<LoanMethod>('diminishing');

  const monthly = Math.round(num(years) * 12);
  const principal = num(loan) * 1_000_000_000;
  const inputError =
    principal <= 0
      ? 'Khoản vay phải là số dương.'
      : num(rate) < 0
        ? 'Lãi suất không được âm.'
        : monthly <= 0
          ? 'Thời hạn phải lớn hơn 0 năm.'
          : '';

  const result = useMemo(() => {
    if (!principal || principal < 0 || num(rate) < 0 || monthly <= 0) return null;
    return buildLoanSchedule(principal, num(rate), monthly, method);
  }, [principal, rate, monthly, method]);

  const monthlyPrincipal = result
    ? method === 'annuity'
      ? result.monthlyPayment
      : result.rows[0]?.principal || 0
    : 0;

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Khoản vay" value={loan} onChange={setLoan} suffix="tỷ" />
        <Field label="Lãi suất năm" value={rate} onChange={setRate} suffix="%/năm" />
        <Field label="Thời hạn" value={years} onChange={setYears} suffix="năm" />
        <SelectField label="Cách trả" value={method} onChange={value => setMethod(value as LoanMethod)} options={LOAN_METHOD_OPTIONS} />
      </div>
      {inputError ? (
        <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700">{inputError}</p>
      ) : null}
      {result ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Result label="Trả tháng đầu" value={formatVnd(result.firstPayment)} strong />
          <Result label={method === 'annuity' ? 'Trả đều mỗi tháng' : 'Gốc mỗi tháng'} value={formatVnd(monthlyPrincipal)} />
          <Result label="Tổng lãi ước tính" value={formatVnd(result.totalInterest)} />
          <Result label="Tổng thanh toán" value={formatVnd(result.totalPayment)} />
        </div>
      ) : null}
      <Note>
        {method === 'diminishing'
          ? 'Dư nợ giảm dần: gốc chia đều, lãi tính trên dư nợ còn lại nên trả tháng đầu cao hơn nhưng tổng lãi thấp hơn.'
          : 'Niên kim: khoản trả cố định hàng tháng, dễ cân đối dòng tiền nhưng tổng lãi cao hơn nếu giữ đủ thời hạn.'}{' '}
        {DISCLAIMER}
      </Note>
    </div>
  );
}

function LoanScheduleCalculator() {
  const [loan, setLoan] = useState('3');
  const [rate, setRate] = useState('9');
  const [years, setYears] = useState('20');

  const monthly = Math.round(num(years) * 12);
  const principal = num(loan) * 1_000_000_000;
  const inputError =
    principal <= 0
      ? 'Khoản vay phải là số dương.'
      : num(rate) < 0
        ? 'Lãi suất không được âm.'
        : monthly <= 0
          ? 'Thời hạn phải lớn hơn 0 năm.'
          : '';

  const result = useMemo(() => {
    if (principal <= 0 || num(rate) < 0 || monthly <= 0) return null;
    return buildLoanSchedule(principal, num(rate), monthly, 'diminishing');
  }, [principal, rate, monthly]);

  const downloadCsv = () => {
    if (!result) return;
    const header = 'Tháng,Dư nợ đầu kỳ,Gốc,Lãi,Trả hàng tháng,Dư nợ cuối kỳ';
    const lines = result.rows.map(row =>
      [row.month, Math.round(row.opening), Math.round(row.principal), Math.round(row.interest), Math.round(row.payment), Math.round(row.closing)].join(','),
    );
    const blob = new Blob([`\uFEFF${[header, ...lines].join('\n')}`], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'lich-tra-no.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  const preview = result ? result.rows.slice(0, 24) : [];

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Khoản vay" value={loan} onChange={setLoan} suffix="tỷ" />
        <Field label="Lãi suất năm" value={rate} onChange={setRate} suffix="%/năm" />
        <Field label="Thời hạn" value={years} onChange={setYears} suffix="năm" />
        <div className="flex items-end">
          <ActionButton onClick={downloadCsv}>Tải CSV đầy đủ</ActionButton>
        </div>
      </div>
      {inputError ? (
        <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700">{inputError}</p>
      ) : null}
      {result ? (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Result label="Trả tháng đầu" value={formatVnd(result.firstPayment)} strong />
            <Result label="Tổng lãi" value={formatVnd(result.totalInterest)} />
            <Result label="Tổng thanh toán" value={formatVnd(result.totalPayment)} />
          </div>
          <Table
            head={['Tháng', 'Dư nợ đầu kỳ', 'Gốc', 'Lãi', 'Trả/tháng', 'Dư nợ cuối kỳ']}
            rows={preview.map(row => [
              row.month,
              formatVnd(row.opening),
              formatVnd(row.principal),
              formatVnd(row.interest),
              formatVnd(row.payment),
              formatVnd(row.closing),
            ])}
          />
          <Note>
            Hiển thị 24 tháng đầu trong tổng {result.rows.length} tháng. Tải CSV để xem toàn bộ lịch trả nợ. {DISCLAIMER}
          </Note>
        </>
      ) : null}
    </div>
  );
}

function TransferTaxCalculator() {
  const [price, setPrice] = useState('5');
  const [notary, setNotary] = useState('0.1');

  const result = useMemo(() => {
    const value = num(price) * 1_000_000_000;
    if (!value) return null;
    return transferBreakdown(value, num(notary));
  }, [price, notary]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Giá chuyển nhượng" value={price} onChange={setPrice} suffix="tỷ" />
        <Field label="Phí công chứng" value={notary} onChange={setNotary} suffix="% giá trị" />
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Result label="Lệ phí trước bạ bên mua (0,5%)" value={formatVnd(result.registrationFee)} />
          <Result label="Phí công chứng" value={formatVnd(result.notaryFee)} />
          <Result label="Bên mua chịu" value={formatVnd(result.buyerTotal)} strong />
          <Result label="Thuế TNCN bên bán (2%)" value={formatVnd(result.sellerIncomeTax)} />
          <Result label="Tổng chi phí giao dịch" value={formatVnd(result.transactionTotal)} />
          <Result label="Ngày cập nhật biểu phí" value={formatIsoDate(TRANSFER_LAW_AS_OF)} />
        </div>
      ) : null}
      <Note>
        Nguồn tham chiếu: {TRANSFER_LAW_SOURCE}. Giá tính thuế có thể theo giá hợp đồng hoặc bảng giá đất của địa phương,
        tùy mức cao hơn. Một số trường hợp được miễn TNCN. {DISCLAIMER}
      </Note>
    </div>
  );
}

function PricePerM2Calculator() {
  const [priceA, setPriceA] = useState('5');
  const [areaA, setAreaA] = useState('100');
  const [priceB, setPriceB] = useState('4');
  const [areaB, setAreaB] = useState('80');

  const result = useMemo(() => {
    const a = pricePerM2Breakdown(num(priceA), num(areaA));
    const b = pricePerM2Breakdown(num(priceB), num(areaB));
    const diffPct = a.pricePerM2 && b.pricePerM2 ? ((a.pricePerM2 - b.pricePerM2) / b.pricePerM2) * 100 : 0;
    return { a, b, diffPct };
  }, [priceA, areaA, priceB, areaB]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Giá tài sản A" value={priceA} onChange={setPriceA} suffix="tỷ" />
        <Field label="Diện tích A" value={areaA} onChange={setAreaA} suffix="m²" />
        <Field label="Giá tài sản B" value={priceB} onChange={setPriceB} suffix="tỷ" />
        <Field label="Diện tích B" value={areaB} onChange={setAreaB} suffix="m²" />
      </div>
      <Table
        head={['Tài sản', 'Giá', 'Diện tích', 'Giá/m²']}
        rows={[
          ['A', formatTy(num(priceA)), `${num(areaA)} m²`, perM2Label(result.a.pricePerM2)],
          ['B', formatTy(num(priceB)), `${num(areaB)} m²`, perM2Label(result.b.pricePerM2)],
        ]}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <Result label="Giá/m² tài sản A" value={perM2Label(result.a.pricePerM2)} strong />
        <Result
          label="A so với B"
          value={result.diffPct ? `${result.diffPct > 0 ? '+' : ''}${formatPercent(result.diffPct, 1)}` : '—'}
          tone={result.diffPct > 0 ? 'bad' : result.diffPct < 0 ? 'good' : 'neutral'}
          hint={result.diffPct > 0 ? 'A đắt hơn B trên mỗi m²' : result.diffPct < 0 ? 'A rẻ hơn B trên mỗi m²' : undefined}
        />
      </div>
      <Note>
        Chỉ so sánh khi cùng loại hình, cùng khu vực và cùng cách tính diện tích. Cần điều chỉnh thêm theo hướng, pháp lý
        và hiện trạng. {DISCLAIMER}
      </Note>
    </div>
  );
}

function RentalYieldCalculator() {
  const [price, setPrice] = useState('4');
  const [rent, setRent] = useState('12');
  const [costs, setCosts] = useState('1');
  const [vacancy, setVacancy] = useState('10');

  const result = useMemo(() => {
    const purchase = num(price) * 1_000_000_000;
    if (!purchase) return null;
    return rentalYieldBreakdown(purchase, num(rent) * 1_000_000, num(costs) * 1_000_000, num(vacancy));
  }, [price, rent, costs, vacancy]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Giá mua" value={price} onChange={setPrice} suffix="tỷ" />
        <Field label="Giá thuê" value={rent} onChange={setRent} suffix="triệu/tháng" />
        <Field label="Chi phí vận hành" value={costs} onChange={setCosts} suffix="triệu/tháng" />
        <Field label="Tỷ lệ trống" value={vacancy} onChange={setVacancy} suffix="%" />
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Result label="Lợi suất gộp" value={formatPercent(result.grossYieldPct, 1)} />
          <Result label="Lợi suất ròng" value={formatPercent(result.netYieldPct, 1)} strong />
          <Result label="Thu nhập gộp/năm" value={formatVnd(result.annualGross)} />
          <Result label="Dòng tiền ròng/năm" value={formatVnd(result.annualNet)} />
        </div>
      ) : null}
      <Note>
        Yield gộp = tiền thuê 12 tháng / giá mua. Yield ròng trừ chi phí vận hành và tỷ lệ trống. Chưa tính tăng giá tài
        sản và thuế thu nhập. {DISCLAIMER}
      </Note>
    </div>
  );
}

function ConstructionCostCalculator() {
  const [land, setLand] = useState('100');
  const [floors, setFloors] = useState('3');
  const [unit, setUnit] = useState('6');
  const [foundation, setFoundation] = useState('30');
  const [roof, setRoof] = useState('50');

  const result = useMemo(() => {
    if (!num(land)) return null;
    return constructionBreakdown(num(land), num(floors), num(unit) * 1_000_000, num(foundation), num(roof));
  }, [land, floors, unit, foundation, roof]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Field label="Diện tích đất" value={land} onChange={setLand} suffix="m²" />
        <Field label="Số tầng" value={floors} onChange={setFloors} suffix="tầng" />
        <Field label="Đơn giá xây dựng" value={unit} onChange={setUnit} suffix="triệu/m²" />
        <Field label="Hệ số móng" value={foundation} onChange={setFoundation} suffix="%" />
        <Field label="Hệ số mái" value={roof} onChange={setRoof} suffix="%" />
      </div>
      {result ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Result label="Diện tích sàn" value={`${Math.round(result.floorArea)} m²`} />
            <Result label="Diện tích móng + mái" value={`${Math.round(result.foundationArea + result.roofArea)} m²`} />
            <Result label="Tổng diện tích tính phí" value={`${Math.round(result.totalArea)} m²`} strong />
            <Result label="Chi phí ước tính" value={formatVnd(result.totalCost)} strong />
          </div>
          <Note>
            Chưa gồm nội thất, ép cọc, giấy phép và phát sinh. Hệ số móng/mái thay đổi theo thiết kế; luôn lấy báo giá chi
            tiết từ nhà thầu. {DISCLAIMER}
          </Note>
        </>
      ) : null}
    </div>
  );
}

function AffordabilityCalculator() {
  const [income, setIncome] = useState('30');
  const [debt, setDebt] = useState('5');
  const [down, setDown] = useState('1');
  const [rate, setRate] = useState('9');
  const [years, setYears] = useState('20');
  const [dti, setDti] = useState('50');

  const result = useMemo(
    () => affordabilityBreakdown(num(income), num(debt), num(down) * 1_000_000_000, num(rate), num(years), num(dti)),
    [income, debt, down, rate, years, dti],
  );

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
        <Field label="Thu nhập/tháng" value={income} onChange={setIncome} suffix="triệu" />
        <Field label="Trả nợ hiện tại" value={debt} onChange={setDebt} suffix="triệu" />
        <Field label="Vốn tự có" value={down} onChange={setDown} suffix="tỷ" />
        <Field label="Lãi suất năm" value={rate} onChange={setRate} suffix="%/năm" />
        <Field label="Thời hạn vay" value={years} onChange={setYears} suffix="năm" />
        <Field label="Tỷ lệ DTI" value={dti} onChange={setDti} suffix="%" />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Result label="Ngân sách trả nợ/tháng" value={formatVnd(result.monthlyBudget)} />
        <Result label="Khoản vay tối đa" value={formatTy(result.maxLoan / 1_000_000_000)} strong />
        <Result label="Giá nhà tối đa" value={formatTy(result.maxHomeValue / 1_000_000_000)} strong />
      </div>
      <Note>
        Ngân sách trả nợ = (thu nhập − nợ hiện có) × DTI. Khoản vay tối đa tính theo niên kim. Ngân hàng thường chỉ duyệt
        khoản trả dưới 40–50% thu nhập; nên dự phòng 6–12 tháng chi phí sinh hoạt. {DISCLAIMER}
      </Note>
    </div>
  );
}

function CommissionCalculator() {
  const [price, setPrice] = useState('5');
  const [rate, setRate] = useState('1.5');
  const [bonus, setBonus] = useState('0');
  const [adCost, setAdCost] = useState('1');
  const [otherCost, setOtherCost] = useState('0');

  const result = useMemo(
    () => commissionBreakdown(num(price), num(rate), num(bonus), num(adCost), num(otherCost)),
    [price, rate, bonus, adCost, otherCost],
  );

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Field label="Giá bán" value={price} onChange={setPrice} suffix="tỷ" />
        <Field label="Tỷ lệ hoa hồng" value={rate} onChange={setRate} suffix="%" />
        <Field label="Thưởng nóng" value={bonus} onChange={setBonus} suffix="triệu" />
        <Field label="Chi phí đăng tin, quảng cáo" value={adCost} onChange={setAdCost} suffix="triệu" />
        <Field label="Chi phí khác" value={otherCost} onChange={setOtherCost} suffix="triệu" />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Result label="Hoa hồng + thưởng" value={formatVnd(result.commission)} />
        <Result label="Tổng chi phí" value={formatVnd(result.totalCost)} />
        <Result
          label="Thu nhập ròng"
          value={formatVnd(result.netIncome)}
          strong
          tone={result.netIncome < 0 ? 'bad' : 'neutral'}
        />
      </div>
      <Note>
        Thu nhập ròng = hoa hồng + thưởng nóng − chi phí đăng tin − chi phí khác. Tỷ lệ hoa hồng phụ thuộc hợp đồng cộng
        tác với từng sàn hoặc chủ đầu tư. {DISCLAIMER}
      </Note>
    </div>
  );
}

/* ----------------------------- Feng shui tools --------------------------- */

function HouseDirectionCalculator() {
  const [year, setYear] = useState('1990');
  const [gender, setGender] = useState<Gender>('male');

  const result = useMemo(() => {
    const birthYear = Math.round(num(year));
    if (birthYear < 1900 || birthYear > 2100) return null;
    const info = cungPhi(birthYear, gender);
    return { info, directions: batTrachDirections(info.kua) };
  }, [year, gender]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Năm sinh (âm lịch gần đúng)" value={year} onChange={setYear} />
        <SelectField label="Giới tính" value={gender} onChange={value => setGender(value as Gender)} options={GENDER_OPTIONS} />
      </div>
      {result ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <Result label="Cung mệnh" value={`${result.info.label} (số ${result.info.kua})`} strong />
            <Result label="Nhóm mệnh trạch" value={result.info.group} />
          </div>
          <Table
            head={['Hướng', 'Sao Bát trạch', 'Đánh giá']}
            rows={result.directions.map(item => [
              item.direction,
              item.star,
              <StatusBadge key={item.direction} good={item.quality === 'good'} goodLabel="Tốt" badLabel="Hạn chế" />,
            ])}
          />
          <Note>
            Bốn hướng đầu là nhóm tốt (Sinh Khí, Thiên Y, Diên Niên, Phục Vị). Chọn hướng chỉ nên tham khảo cùng ánh sáng,
            thông gió, pháp lý và công năng. {OCCULT_NOTE}
          </Note>
        </>
      ) : (
        <Note>Nhập năm sinh trong khoảng 1900–2100 để tính cung mệnh.</Note>
      )}
    </div>
  );
}

function MenhNguHanhCalculator() {
  const [year, setYear] = useState('1990');

  const result = useMemo(() => {
    const birthYear = Math.round(num(year));
    if (birthYear < 1900 || birthYear > 2100) return null;
    const info = canChiYear(birthYear);
    const nap = napAm(birthYear);
    return {
      info,
      nap,
      canElement: CAN_ELEMENT[info.canIndex],
      chiElement: CHI_ELEMENT[info.chiIndex],
    };
  }, [year]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Năm sinh (âm lịch)" value={year} onChange={setYear} />
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Result label="Can chi" value={result.info.label} strong />
          <Result label="Nạp âm" value={result.nap.name} />
          <Result label="Hành bản mệnh (nạp âm)" value={result.nap.element} strong />
          <Result label="Hành can / hành chi" value={`${result.canElement} / ${result.chiElement}`} />
        </div>
      ) : (
        <Note>Nhập năm sinh trong khoảng 1900–2100 để tra cứu.</Note>
      )}
      <Note>
        Sinh trước Tết âm lịch nên dùng năm âm lịch trước. Nạp âm là hệ tham khảo văn hóa, không phải chỉ số khoa học.
        {' '}{OCCULT_NOTE}
      </Note>
    </div>
  );
}

const OFFICER_TASKS: Record<string, string> = {
  'Kiến': 'Khởi công, động thổ',
  'Trừ': 'Dọn dẹp, chữa bệnh',
  'Mãn': 'Cúng lễ, nhập trạch',
  'Bình': 'Ký hợp đồng, giao dịch',
  'Định': 'Nhập trạch, ký kết',
  'Chấp': 'Động thổ, xây dựng',
  'Phá': 'Hạn chế việc lớn',
  'Nguy': 'Tránh khởi công',
  'Thành': 'Nhập trạch, khai trương',
  'Thâu': 'Thu tiền, mua bán',
  'Khai': 'Ký hợp đồng, xuất hành',
  'Bế': 'Tránh việc lớn',
};

function TuoiMuaNhaCalculator() {
  const [birthYear, setBirthYear] = useState('1990');
  const [targetYear, setTargetYear] = useState(() => String(new Date().getFullYear()));

  const result = useMemo(() => {
    const birth = Math.round(num(birthYear));
    const target = Math.round(num(targetYear));
    if (birth < 1900 || birth > 2100 || !target) return null;
    const age = target - birth + 1;
    if (age < 1) return null;
    const info = canChiYear(birth);
    return {
      age,
      kimLau: kimLau(age),
      hoangOc: hoangOc(age),
      tamTai: tamTai(info.chiIndex, target),
    };
  }, [birthYear, targetYear]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Năm sinh (âm lịch)" value={birthYear} onChange={setBirthYear} />
        <Field label="Năm dự định mua/xây" value={targetYear} onChange={setTargetYear} />
        {result ? <Result label="Tuổi mụ" value={`${result.age} tuổi`} /> : null}
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-3">
          <Result
            label="Kim Lâu"
            value={result.kimLau ? 'Phạm' : 'Không phạm'}
            tone={result.kimLau ? 'bad' : 'good'}
            hint={result.kimLau ? 'Theo quan niệm dân gian, cân nhắc khi xây nhà' : 'Không phạm Kim Lâu'}
          />
          <Result
            label="Hoang Ốc"
            value={result.hoangOc.label}
            tone={result.hoangOc.good ? 'good' : 'bad'}
            hint={result.hoangOc.good ? 'Cung tốt khi làm nhà' : 'Cung cần thận trọng'}
          />
          <Result
            label="Tam Tai"
            value={result.tamTai ? 'Phạm' : 'Không phạm'}
            tone={result.tamTai ? 'bad' : 'good'}
            hint={result.tamTai ? 'Năm hạn theo nhóm tuổi' : 'Không gặp hạn Tam Tai'}
          />
        </div>
      ) : (
        <Note>Nhập năm sinh và năm dự định để kiểm tra tuổi.</Note>
      )}
      <Note>
        Đây là quan niệm dân gian tham khảo. Quyết định nên dựa trên pháp lý, tài chính, thiết kế và nhu cầu thực tế,
        không nên trì hoãn cơ hội tốt chỉ vì một hệ kiểm tra. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

const COMPASS_SECTORS = [
  { name: 'Bắc', range: '337,5° – 22,5°' },
  { name: 'Đông Bắc', range: '22,5° – 67,5°' },
  { name: 'Đông', range: '67,5° – 112,5°' },
  { name: 'Đông Nam', range: '112,5° – 157,5°' },
  { name: 'Nam', range: '157,5° – 202,5°' },
  { name: 'Tây Nam', range: '202,5° – 247,5°' },
  { name: 'Tây', range: '247,5° – 292,5°' },
  { name: 'Tây Bắc', range: '292,5° – 337,5°' },
];

function CompassCalculator() {
  const [degrees, setDegrees] = useState('180');
  const normalized = ((num(degrees) % 360) + 360) % 360;
  const direction = directionFromDegrees(normalized);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Góc la bàn" value={degrees} onChange={setDegrees} suffix="độ" min={0} max={360} />
        <Result label="Hướng tương ứng" value={direction} strong />
      </div>
      <Table
        head={['Hướng', 'Khoảng độ']}
        rows={COMPASS_SECTORS.map(sector => [
          <span key={sector.name} className={sector.name === direction ? 'font-bold text-invest-blue' : ''}>
            {sector.name}
          </span>,
          sector.range,
        ])}
      />
      <Note>
        Đứng ở giữa cửa chính hướng ra ngoài, tránh xa kim loại và nam châm khi đo. La bàn điện thoại có sai số 5–10° là
        bình thường; với giao dịch quan trọng nên dùng la bàn cầm tay đã hiệu chuẩn. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function LoBanCalculator() {
  const [cm, setCm] = useState('82');
  const [ruler, setRuler] = useState(String(LO_BAN_RULERS[0].value));

  const result = useMemo(() => loBanMeasurement(num(cm), num(ruler)), [cm, ruler]);
  const rulerOptions = LO_BAN_RULERS.map(item => ({ value: String(item.value), label: item.label }));

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Kích thước đo được" value={cm} onChange={setCm} suffix="cm" />
        <SelectField label="Hệ thước Lỗ Ban" value={ruler} onChange={setRuler} options={rulerOptions} />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Result label="Cung" value={result.cung} strong tone={result.good ? 'good' : 'bad'} />
        <Result label="Đánh giá" value={result.good ? 'Cung tốt' : 'Cung cần thận trọng'} tone={result.good ? 'good' : 'bad'} />
        <Result label="Vị trí trong cung" value={`${result.positionInCung.toFixed(1).replace('.', ',')} cm`} />
      </div>
      <Note>
        Đo thông thủy là đo khoảng lọt lòng, không tính khuôn. Kích thước Lỗ Ban không bắt buộc; ưu tiên an toàn, ánh
        sáng, thông gió và công năng sử dụng. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function InteriorLayoutCalculator() {
  const [year, setYear] = useState('1990');
  const [gender, setGender] = useState<Gender>('male');

  const result = useMemo(() => {
    const birthYear = Math.round(num(year));
    if (birthYear < 1900 || birthYear > 2100) return null;
    const info = cungPhi(birthYear, gender);
    const directions = batTrachDirections(info.kua);
    const pick = (star: string) => directions.find(item => item.star === star)?.direction || '—';
    return {
      info,
      rows: [
        { label: 'Cửa chính', direction: pick('Sinh Khí'), star: 'Sinh Khí' },
        { label: 'Bếp', direction: pick('Thiên Y'), star: 'Thiên Y' },
        { label: 'Phòng ngủ', direction: pick('Diên Niên'), star: 'Diên Niên' },
        { label: 'Bàn làm việc', direction: pick('Phục Vị'), star: 'Phục Vị' },
      ],
    };
  }, [year, gender]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Năm sinh (âm lịch)" value={year} onChange={setYear} />
        <SelectField label="Giới tính" value={gender} onChange={value => setGender(value as Gender)} options={GENDER_OPTIONS} />
      </div>
      {result ? (
        <>
          <Result label="Cung mệnh" value={`${result.info.label} — ${result.info.group}`} strong />
          <Table
            head={['Hạng mục', 'Hướng gợi ý', 'Sao Bát trạch']}
            rows={result.rows.map(row => [row.label, row.direction, row.star])}
          />
        </>
      ) : (
        <Note>Nhập năm sinh trong khoảng 1900–2100 để xem gợi ý.</Note>
      )}
      <Note>
        Cửa chính nên đón hướng tốt và ánh sáng; bếp đặt nơi kín, thoáng, tránh đối diện trực tiếp cửa chính; phòng ngủ
        ưu tiên yên tĩnh, thoáng khí. Không hy sinh phòng cháy, thoát nước hay công năng để chạy theo hướng. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

/* -------------------------- Calendar & fortune --------------------------- */

function LunarDateCalculator() {
  const [mode, setMode] = useState('solar');
  const [solar, setSolar] = useState(todayInput());
  const [lunarYear, setLunarYear] = useState(() => String(new Date().getFullYear()));
  const [lunarMonth, setLunarMonth] = useState('1');
  const [lunarDay, setLunarDay] = useState('1');

  const parsedSolar = parseDateInput(solar);
  const solarToLunar = useMemo(() => {
    if (!parsedSolar) return null;
    return {
      lunar: lunarFromSolar(parsedSolar.year, parsedSolar.month, parsedSolar.day),
      canChi: dayCanChi(parsedSolar.year, parsedSolar.month, parsedSolar.day),
    };
  }, [solar]);

  const lunarToSolarResult = useMemo(() => {
    if (mode !== 'lunar') return null;
    const source = lunarToSolar(Math.round(num(lunarYear)), Math.round(num(lunarMonth)), Math.round(num(lunarDay)));
    if (!source) return null;
    return {
      solar: source,
      canChi: dayCanChi(source.year, source.month, source.day),
    };
  }, [mode, lunarYear, lunarMonth, lunarDay]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <SelectField
          label="Chế độ đổi"
          value={mode}
          onChange={setMode}
          options={[
            { value: 'solar', label: 'Dương lịch → Âm lịch' },
            { value: 'lunar', label: 'Âm lịch → Dương lịch' },
          ]}
        />
        {mode === 'solar' ? (
          <Field label="Ngày dương lịch" value={solar} onChange={setSolar} type="date" />
        ) : (
          <>
            <Field label="Năm âm lịch" value={lunarYear} onChange={setLunarYear} />
            <div className="grid grid-cols-2 gap-3">
              <Field label="Tháng" value={lunarMonth} onChange={setLunarMonth} min={1} max={12} />
              <Field label="Ngày" value={lunarDay} onChange={setLunarDay} min={1} max={30} />
            </div>
          </>
        )}
      </div>

      {mode === 'solar' && solarToLunar && parsedSolar ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Result label="Dương lịch" value={formatDateVN(parsedSolar.year, parsedSolar.month, parsedSolar.day)} />
          <Result
            label="Âm lịch"
            value={`${solarToLunar.lunar.day}/${solarToLunar.lunar.month}${solarToLunar.lunar.leap ? ' nhuận' : ''}`}
            strong
          />
          <Result label="Năm âm lịch" value={String(solarToLunar.lunar.year)} />
          <Result label="Can chi ngày" value={solarToLunar.canChi.label} />
        </div>
      ) : null}

      {mode === 'lunar' && lunarToSolarResult ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Result label="Âm lịch nhập" value={`${num(lunarDay)}/${num(lunarMonth)}/${num(lunarYear)}`} />
          <Result
            label="Dương lịch"
            value={formatDateVN(lunarToSolarResult.solar.year, lunarToSolarResult.solar.month, lunarToSolarResult.solar.day)}
            strong
          />
          <Result label="Can chi ngày" value={lunarToSolarResult.canChi.label} />
          <Result label="Lưu ý tháng nhuận" value="Dùng tháng thường" />
        </div>
      ) : null}

      {mode === 'lunar' && !lunarToSolarResult ? (
        <Note>Không tìm thấy ngày âm tương ứng. Kiểm tra lại ngày/tháng hoặc dùng chế độ Dương lịch → Âm lịch.</Note>
      ) : null}

      <Note>
        Công cụ dùng lịch âm theo múi giờ Việt Nam (UTC+7). Khi đổi từ âm sang dương, tháng nhuận được bỏ qua và trả về
        tháng thường; nên đối chiếu lịch chính thức cho ngày lễ, Tết. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function GoodDaysCalculator() {
  const [solar, setSolar] = useState(todayInput());
  const parsed = parseDateInput(solar);

  const days = useMemo(() => {
    if (!parsed) return [];
    const base = Date.UTC(parsed.year, parsed.month - 1, parsed.day);
    return Array.from({ length: 7 }, (_, index) => {
      const current = new Date(base + index * 86_400_000);
      const year = current.getUTCFullYear();
      const month = current.getUTCMonth() + 1;
      const day = current.getUTCDate();
      const lunar = lunarFromSolar(year, month, day);
      const canChi = dayCanChi(year, month, day);
      return {
        year,
        month,
        day,
        lunar,
        canChi,
        officer: dayOfficer(canChi.chiIndex, lunar.month),
      };
    });
  }, [solar]);

  const selected = days[0];

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Chọn ngày dương lịch" value={solar} onChange={setSolar} type="date" />
        {selected ? <Result label="Can chi ngày" value={selected.canChi.label} /> : null}
        {selected ? (
          <Result
            label="Trực ngày"
            value={selected.officer.officer}
            tone={selected.officer.good ? 'good' : 'bad'}
            hint={OFFICER_TASKS[selected.officer.officer]}
          />
        ) : null}
      </div>

      {days.length ? (
        <Table
          head={['Dương lịch', 'Âm lịch', 'Can chi', 'Trực', 'Gợi ý']}
          rows={days.map(item => [
            formatDateVN(item.year, item.month, item.day),
            `${item.lunar.day}/${item.lunar.month}${item.lunar.leap ? ' nhuận' : ''}`,
            item.canChi.label,
            <span
              key={`officer-${item.year}-${item.month}-${item.day}`}
              className={item.officer.good ? 'font-semibold text-emerald-700' : 'text-rose-700'}
            >
              {item.officer.officer}
            </span>,
            OFFICER_TASKS[item.officer.officer] || 'Tham khảo',
          ])}
        />
      ) : null}

      <Note>
        Trực ngày tính từ chi ngày và tháng âm lịch. Các trực Trừ, Bình, Định, Thành, Khai thường được chọn cho việc lớn;
        Phá, Nguy, Bế cần thận trọng. Ngày tốt không thay thế điều kiện pháp lý và sự chuẩn bị hồ sơ. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function AuspiciousHoursCalculator() {
  const [solar, setSolar] = useState(todayInput());
  const parsed = parseDateInput(solar);

  const result = useMemo(() => {
    if (!parsed) return null;
    const canChi = dayCanChi(parsed.year, parsed.month, parsed.day);
    return { canChi, hours: auspiciousHours(canChi.chiIndex) };
  }, [solar]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Chọn ngày" value={solar} onChange={setSolar} type="date" />
        {result ? <Result label="Can chi ngày" value={result.canChi.label} strong /> : null}
        {result ? <Result label="Số giờ hoàng đạo" value={`${result.hours.length} khung giờ`} /> : null}
      </div>
      {result ? (
        <Table
          head={['Chi giờ', 'Khung giờ', 'Sao hoàng đạo']}
          rows={result.hours.map(item => [item.branch, item.range, item.star])}
        />
      ) : null}
      <Note>
        Mỗi ngày có 6 giờ hoàng đạo xen kẽ 6 giờ hắc đạo, thay đổi theo chi ngày. Chỉ nên tham khảo; ưu tiên sự thuận
        tiện của các bên và điều kiện thực tế. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

const GENERATES: Record<string, string> = {
  'Mộc': 'Hỏa',
  'Hỏa': 'Thổ',
  'Thổ': 'Kim',
  'Kim': 'Thủy',
  'Thủy': 'Mộc',
};

const CONTROLS: Record<string, string> = {
  'Mộc': 'Thổ',
  'Thổ': 'Thủy',
  'Thủy': 'Hỏa',
  'Hỏa': 'Kim',
  'Kim': 'Mộc',
};

function elementRelation(a: string, b: string): { label: string; tone: Tone } {
  if (a === b) return { label: `Cùng hành ${a}`, tone: 'neutral' };
  if (GENERATES[a] === b) return { label: `${a} sinh ${b}`, tone: 'good' };
  if (GENERATES[b] === a) return { label: `${b} sinh ${a}`, tone: 'good' };
  if (CONTROLS[a] === b) return { label: `${a} khắc ${b}`, tone: 'bad' };
  if (CONTROLS[b] === a) return { label: `${b} khắc ${a}`, tone: 'bad' };
  return { label: 'Trung tính', tone: 'neutral' };
}

function CoupleAgeCalculator() {
  const [yearA, setYearA] = useState('1990');
  const [genderA, setGenderA] = useState<Gender>('male');
  const [yearB, setYearB] = useState('1992');
  const [genderB, setGenderB] = useState<Gender>('female');

  const result = useMemo(() => {
    const a = Math.round(num(yearA));
    const b = Math.round(num(yearB));
    if (a < 1900 || a > 2100 || b < 1900 || b > 2100) return null;
    const napA = napAm(a);
    const napB = napAm(b);
    return {
      a: { info: canChiYear(a), nap: napA, kua: cungPhi(a, genderA) },
      b: { info: canChiYear(b), nap: napB, kua: cungPhi(b, genderB) },
      relation: elementRelation(napA.element, napB.element),
    };
  }, [yearA, genderA, yearB, genderB]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Năm sinh người thứ nhất" value={yearA} onChange={setYearA} />
        <SelectField label="Giới tính" value={genderA} onChange={value => setGenderA(value as Gender)} options={GENDER_OPTIONS} />
        <Field label="Năm sinh người thứ hai" value={yearB} onChange={setYearB} />
        <SelectField label="Giới tính" value={genderB} onChange={value => setGenderB(value as Gender)} options={GENDER_OPTIONS} />
      </div>
      {result ? (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Người thứ nhất</p>
              <p className="mt-1 text-sm text-slate-700">
                {result.a.info.label} · {result.a.nap.name} ({result.a.nap.element}) · Cung {result.a.kua.label}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Người thứ hai</p>
              <p className="mt-1 text-sm text-slate-700">
                {result.b.info.label} · {result.b.nap.name} ({result.b.nap.element}) · Cung {result.b.kua.label}
              </p>
            </div>
          </div>
          <Result label="Quan hệ ngũ hành (nạp âm)" value={result.relation.label} tone={result.relation.tone} />
        </>
      ) : (
        <Note>Nhập năm sinh trong khoảng 1900–2100 cho cả hai người.</Note>
      )}
      <Note>
        Ngũ hành tương sinh được xem là thuận; tương khắc có thể cân bằng bằng bố trí không gian. Đây không phải cơ sở
        khoa học để đánh giá hôn nhân hay gia đình. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function CungMenhCalculator() {
  const [year, setYear] = useState('1990');
  const [gender, setGender] = useState<Gender>('male');

  const result = useMemo(() => {
    const birthYear = Math.round(num(year));
    if (birthYear < 1900 || birthYear > 2100) return null;
    return {
      info: canChiYear(birthYear),
      nap: napAm(birthYear),
      kua: cungPhi(birthYear, gender),
    };
  }, [year, gender]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Năm sinh (âm lịch)" value={year} onChange={setYear} />
        <SelectField label="Giới tính" value={gender} onChange={value => setGender(value as Gender)} options={GENDER_OPTIONS} />
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Result label="Can chi" value={result.info.label} />
          <Result label="Nạp âm" value={result.nap.name} />
          <Result label="Cung mệnh" value={result.kua.label} strong />
          <Result label="Nhóm mệnh trạch" value={result.kua.group} />
        </div>
      ) : (
        <Note>Nhập năm sinh trong khoảng 1900–2100 để tra cứu.</Note>
      )}
      <Note>
        Can chi là tên năm theo chu kỳ 60; nạp âm gắn can chi với một hành; cung mệnh Bát trạch dùng để xem hướng. Ba hệ
        này khác nhau, không nên dùng lẫn để kết luận cứng. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function SaoHanCalculator() {
  const [birthYear, setBirthYear] = useState('1990');
  const [targetYear, setTargetYear] = useState(() => String(new Date().getFullYear()));
  const [gender, setGender] = useState<Gender>('male');

  const result = useMemo(() => {
    const birth = Math.round(num(birthYear));
    const target = Math.round(num(targetYear));
    if (birth < 1900 || birth > 2100 || !target || target < birth) return null;
    return saoHan(birth, target, gender);
  }, [birthYear, targetYear, gender]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Năm sinh (âm lịch)" value={birthYear} onChange={setBirthYear} />
        <Field label="Năm xem" value={targetYear} onChange={setTargetYear} />
        <SelectField label="Giới tính" value={gender} onChange={value => setGender(value as Gender)} options={GENDER_OPTIONS} />
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-3">
          <Result label="Tuổi mụ" value={`${result.age} tuổi`} />
          <Result label="Sao chiếu mệnh" value={result.star} strong />
          <Result label="Phân loại" value={result.good ? 'Sao tốt' : 'Sao cần lưu ý'} tone={result.good ? 'good' : 'bad'} />
        </div>
      ) : (
        <Note>Nhập năm sinh và năm xem hợp lệ để tra sao hạn.</Note>
      )}
      <Note>
        Sao hạn là quan niệm dân gian, không phải dự báo khoa học. Sức khỏe phụ thuộc dinh dưỡng, vận động và khám định
        kỳ; không nên lo lắng hoặc thay đổi kế hoạch sống chỉ vì một sao hạn. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

function LaSoCalculator() {
  const [birthYear, setBirthYear] = useState('1990');
  const [targetYear, setTargetYear] = useState(() => String(new Date().getFullYear()));
  const [gender, setGender] = useState<Gender>('male');

  const result = useMemo(() => {
    const birth = Math.round(num(birthYear));
    const target = Math.round(num(targetYear));
    if (birth < 1900 || birth > 2100 || !target || target < birth) return null;
    return {
      info: canChiYear(birth),
      nap: napAm(birth),
      kua: cungPhi(birth, gender),
      sao: saoHan(birth, target, gender),
    };
  }, [birthYear, targetYear, gender]);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Năm sinh (âm lịch)" value={birthYear} onChange={setBirthYear} />
        <Field label="Năm xem" value={targetYear} onChange={setTargetYear} />
        <SelectField label="Giới tính" value={gender} onChange={value => setGender(value as Gender)} options={GENDER_OPTIONS} />
      </div>
      {result ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Result label="Can chi" value={result.info.label} />
          <Result label="Nạp âm" value={result.nap.name} />
          <Result label="Cung mệnh" value={result.kua.label} />
          <Result label="Nhóm mệnh trạch" value={result.kua.group} />
          <Result label={`Sao hạn ${num(targetYear)}`} value={result.sao.star} tone={result.sao.good ? 'good' : 'bad'} />
        </div>
      ) : (
        <Note>Nhập năm sinh và năm xem hợp lệ để tổng hợp lá số cơ bản.</Note>
      )}
      <Note>
        Đây là bản tổng hợp thông tin năm sinh, không phải lá số 12 cung đầy đủ và không dự báo tương lai. Lá số chuyên
        sâu cần ngày giờ sinh chính xác và luận giải của chuyên gia. {OCCULT_NOTE}
      </Note>
    </div>
  );
}

/* ------------------------------ Sale tools ------------------------------- */

const PROPERTY_TYPE_OPTIONS = [
  { value: 'Đất nền', label: 'Đất nền' },
  { value: 'Nhà phố', label: 'Nhà phố' },
  { value: 'Căn hộ', label: 'Căn hộ' },
  { value: 'Nhà nguyên căn', label: 'Nhà nguyên căn' },
];

function AdCopyCalculator() {
  const [propertyType, setPropertyType] = useState('Đất nền');
  const [area, setArea] = useState('Nam Hòa Xuân');
  const [detail, setDetail] = useState('Kiều Phụng');
  const [size, setSize] = useState('100');
  const [price, setPrice] = useState('4.2');
  const [legal, setLegal] = useState('Sổ hồng riêng');
  const [highlight, setHighlight] = useState('Sát FPT, đường thông, dân cư ở thực');
  const [copied, setCopied] = useState('');

  const { title, caption } = useMemo(() => {
    const sizeValue = num(size);
    const priceValue = num(price);
    const perM2 = sizeValue > 0 ? (priceValue * 1_000) / sizeValue : 0;
    const location = [area, detail].filter(Boolean).join(' – ');
    const titleText = `${propertyType} ${location} ${sizeValue ? `${sizeValue}m²` : ''}${priceValue ? `, ${priceValue} tỷ` : ''}`
      .replace(/\s+/g, ' ')
      .trim();
    const captionText = [
      `Khu vực: ${location || 'Đang cập nhật'}`,
      `Loại hình: ${propertyType}`,
      sizeValue ? `Diện tích: ${sizeValue} m²` : null,
      priceValue ? `Giá: ${priceValue} tỷ${perM2 ? ` (~${perM2.toFixed(1).replace('.', ',')} triệu/m²)` : ''}` : null,
      legal ? `Pháp lý: ${legal}` : null,
      highlight ? `Điểm nổi bật: ${highlight}` : null,
      'Liên hệ để xem thực tế và thương lượng.',
    ]
      .filter(Boolean)
      .join('\n');
    return { title: titleText, caption: captionText };
  }, [propertyType, area, detail, size, price, legal, highlight]);

  const copy = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      window.setTimeout(() => setCopied(''), 2000);
    } catch {
      setCopied('');
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <SelectField label="Loại hình" value={propertyType} onChange={setPropertyType} options={PROPERTY_TYPE_OPTIONS} />
        <Field label="Khu vực" value={area} onChange={setArea} type="text" placeholder="Nam Hòa Xuân" />
        <Field label="Tuyến / cụm" value={detail} onChange={setDetail} type="text" placeholder="Kiều Phụng" />
        <Field label="Diện tích" value={size} onChange={setSize} suffix="m²" />
        <Field label="Giá bán" value={price} onChange={setPrice} suffix="tỷ" />
        <Field label="Pháp lý" value={legal} onChange={setLegal} type="text" placeholder="Sổ hồng riêng" />
      </div>
      <Field label="Điểm nổi bật" value={highlight} onChange={setHighlight} type="text" />

      <div className="space-y-3">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Tiêu đề gợi ý ({title.length} ký tự)</p>
            <ActionButton onClick={() => copy('title', title)}>{copied === 'title' ? 'Đã sao chép' : 'Sao chép'}</ActionButton>
          </div>
          <p className="mt-2 text-base font-bold text-slate-900">{title || '—'}</p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Caption gợi ý ({caption.length} ký tự)</p>
            <ActionButton onClick={() => copy('caption', caption)}>{copied === 'caption' ? 'Đã sao chép' : 'Sao chép'}</ActionButton>
          </div>
          <textarea
            readOnly
            rows={8}
            value={caption}
            className="mt-2 w-full rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-700"
          />
        </div>
      </div>
      <Note>
        Nội dung tạo ngay trên trình duyệt, không gửi dữ liệu lên máy chủ. Chỉnh sửa theo thực tế tài sản và kiểm tra
        pháp lý trước khi đăng; người đăng tin chịu trách nhiệm về nội dung.
      </Note>
    </div>
  );
}

interface AssetRow {
  name: string;
  price: string;
  area: string;
  rent: string;
}

const INITIAL_ASSETS: AssetRow[] = [
  { name: 'Tài sản A', price: '5', area: '100', rent: '15' },
  { name: 'Tài sản B', price: '4.5', area: '90', rent: '12' },
  { name: 'Tài sản C', price: '0', area: '0', rent: '0' },
];

function CompareAssetsCalculator() {
  const [assets, setAssets] = useState<AssetRow[]>(INITIAL_ASSETS);

  const update = (index: number, key: keyof AssetRow, value: string) => {
    setAssets(previous => previous.map((row, rowIndex) => (rowIndex === index ? { ...row, [key]: value } : row)));
  };

  const prepared = useMemo(
    () =>
      assets
        .filter(row => num(row.price) > 0 && num(row.area) > 0)
        .map(row => {
          const perM2 = pricePerM2Breakdown(num(row.price), num(row.area));
          const yieldResult = rentalYieldBreakdown(perM2.totalPrice, num(row.rent) * 1_000_000);
          return { name: row.name || 'Tài sản', price: num(row.price), area: num(row.area), perM2, yieldResult };
        }),
    [assets],
  );

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        {assets.map((row, index) => (
          <div key={index} className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <Field label={`Tên tài sản ${index + 1}`} value={row.name} onChange={value => update(index, 'name', value)} type="text" />
            <Field label="Giá" value={row.price} onChange={value => update(index, 'price', value)} suffix="tỷ" />
            <Field label="Diện tích" value={row.area} onChange={value => update(index, 'area', value)} suffix="m²" />
            <Field label="Tiền thuê dự kiến" value={row.rent} onChange={value => update(index, 'rent', value)} suffix="triệu/tháng" />
          </div>
        ))}
      </div>
      {prepared.length ? (
        <Table
          head={['Tài sản', 'Giá', 'Diện tích', 'Giá/m²', 'Yield gộp', 'Yield ròng']}
          rows={prepared.map(item => [
            item.name,
            formatTy(item.price),
            `${item.area.toLocaleString('vi-VN', { maximumFractionDigits: 2 })} m²`,
            perM2Label(item.perM2.pricePerM2),
            formatPercent(item.yieldResult.grossYieldPct, 1),
            formatPercent(item.yieldResult.netYieldPct, 1),
          ])}
        />
      ) : (
        <Note>Nhập giá và diện tích của ít nhất một tài sản để so sánh.</Note>
      )}
      <Note>
        Chỉ so sánh cùng loại hình và khu vực. Yield trong bảng dùng tiền thuê nhập vào, chưa trừ chi phí vận hành và tỷ
        lệ trống. {DISCLAIMER}
      </Note>
    </div>
  );
}

const LEGAL_ITEMS = [
  'Đã xác minh chủ sở hữu và giấy tờ tùy thân',
  'Sổ hồng/sổ đỏ còn hiệu lực, không có tranh chấp',
  'Kiểm tra quy hoạch, lộ giới và mục đích sử dụng đất',
  'Kiểm tra thế chấp, ngân hàng đang giữ sổ',
  'Đối chiếu hiện trạng thực tế với sổ',
  'Kiểm tra nghĩa vụ thuế, phí còn tồn đọng',
  'Xác nhận diện tích, ranh giới với hàng xóm',
  'Kiểm tra điều kiện tách thửa, hợp thửa nếu có',
  'Chuẩn bị hợp đồng đặt cọc và điều kiện hoàn cọc',
  'Thống nhất ai chịu thuế, phí sang tên',
  'Kiểm tra thời gian và thủ tục công chứng',
  'Lưu ảnh chụp hoặc bản sao hồ sơ trước khi đăng tin',
];

function LegalChecklistCalculator() {
  const [checked, setChecked] = useState<Record<number, boolean>>({});
  const done = Object.values(checked).filter(Boolean).length;
  const total = LEGAL_ITEMS.length;
  const percent = Math.round((done / total) * 100);

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="font-semibold text-slate-700">
            Đã kiểm tra {done}/{total} mục
          </span>
          <span className={`font-semibold ${percent === 100 ? 'text-emerald-700' : 'text-slate-500'}`}>{percent}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
          <div className="h-full rounded-full bg-invest-blue transition-all" style={{ width: `${percent}%` }} />
        </div>
      </div>
      <ul className="space-y-2">
        {LEGAL_ITEMS.map((item, index) => (
          <li key={item}>
            <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 bg-white p-3 text-sm hover:border-slate-300">
              <input
                type="checkbox"
                checked={Boolean(checked[index])}
                onChange={event => setChecked(previous => ({ ...previous, [index]: event.target.checked }))}
                className="mt-0.5 h-4 w-4 shrink-0 rounded border-slate-300 text-invest-blue focus:ring-invest-blue"
              />
              <span className={checked[index] ? 'text-slate-400 line-through' : 'text-slate-700'}>{item}</span>
            </label>
          </li>
        ))}
      </ul>
      <Note>
        Checklist chỉ để rà soát nhanh, không thay thế công chứng viên hoặc luật sư. Không đăng bán hay nhận cọc khi chưa
        xác minh giấy tờ; mọi lựa chọn ở đây không được lưu lại sau khi rời trang.
      </Note>
    </div>
  );
}

/* ------------------------------ Dispatcher ------------------------------- */

function renderCalculator(toolId: string) {
  switch (toolId) {
    case 'loan':
      return <LoanCalculator />;
    case 'loan-schedule':
      return <LoanScheduleCalculator />;
    case 'transfer-tax':
      return <TransferTaxCalculator />;
    case 'price-per-m2':
      return <PricePerM2Calculator />;
    case 'rental-yield':
      return <RentalYieldCalculator />;
    case 'construction-cost':
      return <ConstructionCostCalculator />;
    case 'affordability':
      return <AffordabilityCalculator />;
    case 'commission':
      return <CommissionCalculator />;
    case 'house-direction':
      return <HouseDirectionCalculator />;
    case 'menh-ngu-hanh':
      return <MenhNguHanhCalculator />;
    case 'tuoi-mua-nha':
      return <TuoiMuaNhaCalculator />;
    case 'compass':
      return <CompassCalculator />;
    case 'lo-ban':
      return <LoBanCalculator />;
    case 'bo-tri-nha':
      return <InteriorLayoutCalculator />;
    case 'lunar-date':
      return <LunarDateCalculator />;
    case 'good-days':
      return <GoodDaysCalculator />;
    case 'auspicious-hours':
      return <AuspiciousHoursCalculator />;
    case 'couple-age':
      return <CoupleAgeCalculator />;
    case 'cung-menh':
      return <CungMenhCalculator />;
    case 'sao-han':
      return <SaoHanCalculator />;
    case 'la-so':
      return <LaSoCalculator />;
    case 'ad-copy':
      return <AdCopyCalculator />;
    case 'compare-assets':
      return <CompareAssetsCalculator />;
    case 'legal-checklist':
      return <LegalChecklistCalculator />;
    default:
      return null;
  }
}

export function ToolCalculator({ toolId }: { toolId: string }) {
  const used = useRef(false);

  useEffect(() => {
    used.current = false;
  }, [toolId]);

  const markUsed = () => {
    if (used.current) return;
    used.current = true;
    trackToolUse(toolId, 'calculate');
  };

  return (
    <div onPointerDownCapture={markUsed} onKeyDownCapture={markUsed}>
      {renderCalculator(toolId)}
    </div>
  );
}
