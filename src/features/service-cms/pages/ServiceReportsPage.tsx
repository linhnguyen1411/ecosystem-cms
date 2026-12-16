import { useCallback, useEffect, useMemo, useState } from 'react';
import { RefreshCw, TrendingUp } from 'lucide-react';
import {
  getHouseAndLifeSummary,
  getServiceReports,
  type HouseAndLifeSummary,
  type ServiceReports,
} from '../services/serviceCmsApi';
import { DataNoteBanner, KpiCard, SERVICE_ORDER, StatusBadge, inputClass, serviceLabel } from '../components/ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

const SERVICES = [
  { value: 'all', label: 'Tất cả dịch vụ' },
  ...SERVICE_ORDER.map(key => ({ value: key, label: serviceLabel(key) })),
];

const GROUPS = [
  { value: 'service', label: 'Theo dịch vụ' },
  { value: 'day', label: 'Theo ngày' },
  { value: 'week', label: 'Theo tuần' },
  { value: 'channel', label: 'Theo kênh' },
  { value: 'source', label: 'Theo nguồn' },
  { value: 'device', label: 'Theo thiết bị' },
  { value: 'content', label: 'Theo nội dung' },
  { value: 'utility', label: 'Theo tiện ích' },
  { value: 'page', label: 'Theo trang đích' },
  { value: 'affiliate_link', label: 'Theo link affiliate' },
];

const CHANNEL_LABELS: Record<string, string> = {
  google: 'Google',
  facebook: 'Facebook',
  zalo: 'Zalo',
  tiktok: 'TikTok',
  youtube: 'YouTube',
  direct: 'Truy cập trực tiếp',
  referral: 'Trang giới thiệu',
  email: 'Email',
  other: 'Khác',
};

function channelLabel(value: string): string {
  return CHANNEL_LABELS[value] || value;
}

function num(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function text(value: unknown): string {
  if (value === null || value === undefined) return '';
  return String(value);
}

function formatTime(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('vi-VN', {
    timeZone: 'Asia/Saigon',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

export default function ServiceReportsPage({ onNotify }: { onNotify: Notify }) {
  const [days, setDays] = useState(14);
  const [serviceKey, setServiceKey] = useState('all');
  const [groupBy, setGroupBy] = useState('service');
  const [channel, setChannel] = useState('');
  const [loading, setLoading] = useState(true);
  const [report, setReport] = useState<ServiceReports | null>(null);
  const [hol, setHol] = useState<HouseAndLifeSummary | null>(null);

  const loadHol = useCallback(async () => {
    try {
      const data = await getHouseAndLifeSummary();
      setHol(data);
    } catch {
      setHol(null);
    }
  }, []);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getServiceReports({
          days,
          service_key: serviceKey,
          group_by: groupBy,
          channel: channel || undefined,
        });
        setReport(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được báo cáo dịch vụ.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [channel, days, groupBy, onNotify, serviceKey],
  );

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    void loadHol();
  }, [loadHol]);

  useEffect(() => {
    if (!report) return;
    if (channel && !report.available_channels.includes(channel)) {
      setChannel('');
    }
  }, [report, channel]);

  const rowKey = report?.group_by === 'affiliate_link' ? 'affiliate_link' : report?.group_by || 'service';
  const rows = report?.rows || [];
  const availableChannels = report?.available_channels || [];
  const activeDefinition = useMemo(() => {
    if (!report) return '';
    return report.definitions?.[groupBy] || '';
  }, [report, groupBy]);

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <TrendingUp className="h-5 w-5 shrink-0 text-rose-400" /> Báo cáo dịch vụ
          </h2>
          <p className="text-xs text-slate-400">
            Chỉ tính sự kiện thật; sự kiện kiểm thử/smoke và mẫu được tách riêng. Kênh là nhóm truy cập đã chuẩn hóa,
            nguồn là chi tiết hơn (utm_source hoặc tên miền giới thiệu).
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            void load(true);
            void loadHol();
          }}
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Tải lại
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <select value={days} onChange={e => setDays(Number(e.target.value))} className={inputClass}>
          <option value={7}>7 ngày</option>
          <option value={14}>14 ngày</option>
          <option value={30}>30 ngày</option>
          <option value={90}>90 ngày</option>
        </select>
        <select value={serviceKey} onChange={e => setServiceKey(e.target.value)} className={inputClass}>
          {SERVICES.map(item => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select value={groupBy} onChange={e => setGroupBy(e.target.value)} className={inputClass}>
          {GROUPS.map(item => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select
          value={channel}
          onChange={e => setChannel(e.target.value)}
          className={inputClass}
          disabled={availableChannels.length === 0 && !channel}
          title={availableChannels.length === 0 ? 'Chưa có kênh thật trong kỳ' : undefined}
        >
          <option value="">{availableChannels.length === 0 ? 'Chưa có kênh thật' : 'Mọi kênh'}</option>
          {availableChannels.map(value => (
            <option key={value} value={value}>
              {channelLabel(value)}
            </option>
          ))}
        </select>
      </div>

      {hol && (
        <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-white">Landing House &amp; Life — chỉ số thật</h3>
            <span className="text-[11px] text-slate-500">Cập nhật: {formatTime(hol.generated_at)}</span>
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
            <KpiCard label="Lượt xem trang" value={num(hol.kpis_real.page_views)} accent="text-rose-300" />
            <KpiCard label="Khách quay lại" value={num(hol.kpis_real.returning_page_views)} />
            <KpiCard label="Tỷ lệ quay lại" value={`${num(hol.kpis_real.return_rate_percent)}%`} />
            <KpiCard label="Click sang House" value={num(hol.kpis_real.house_clicks)} />
            <KpiCard label="Dùng tiện ích" value={num(hol.kpis_real.utility_uses)} />
            <KpiCard label="Lượt chơi game" value={num(hol.kpis_real.game_plays)} />
            <KpiCard label="Click affiliate" value={num(hol.kpis_real.affiliate_clicks)} />
            <KpiCard
              label="Đăng ký Life / nhu cầu House"
              value={`${num(hol.kpis_real.life_registrations)} / ${num(hol.kpis_real.house_lead_submits)}`}
            />
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
            Thật {num(hol.provenance.real)} · kiểm thử/smoke bị loại {num(hol.provenance.smoke)} · mẫu bị loại{' '}
            {num(hol.provenance.sample)} · khách thật {num(hol.real_visitors)} · đăng ký Life lưu thật{' '}
            {num(hol.registrations.real)} (test {num(hol.registrations.test)}) · vị trí deal {hol.deal_placement} · danh
            mục game: {hol.games_status === 'pending_prompt_file' ? 'chờ file prompt sàn game' : hol.games_status}.{' '}
            {hol.note}
          </p>
        </div>
      )}

      {loading && !report ? (
        <p className="py-12 text-center text-sm text-slate-400">Đang tải báo cáo dịch vụ…</p>
      ) : report ? (
        <>
          <DataNoteBanner status={report.data_status} note={report.data_note} />
          <div className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
            Kỳ: {formatTime(String(report.period.from || ''))} → {formatTime(String(report.period.to || ''))} (giờ Việt
            Nam) · Dịch vụ: {report.service_key === 'all' ? 'Tất cả' : serviceLabel(report.service_key)} · Nhóm:{' '}
            {GROUPS.find(item => item.value === report.group_by)?.label || report.group_by}
            {report.channel ? ` · Kênh: ${channelLabel(report.channel)}` : ''}
          </div>
          {activeDefinition && (
            <p className="rounded-xl border border-slate-800 bg-slate-900/20 px-3 py-2 text-[11px] text-slate-500">
              Định nghĩa nhóm đang xem: {activeDefinition}
            </p>
          )}

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
            <KpiCard label="Lượt xem" value={num(report.totals.views)} accent="text-rose-300" />
            <KpiCard label="Tương tác" value={num(report.totals.actions)} />
            <KpiCard label="Click CTA" value={num(report.totals.cta_clicks)} />
            <KpiCard label="Dùng tiện ích" value={num(report.totals.utility_uses)} />
            <KpiCard label="Click affiliate" value={num(report.totals.affiliate_clicks)} />
            <KpiCard label="Sự kiện thật" value={num(report.totals.real_events)} />
            <KpiCard label="Kiểm thử/smoke (loại)" value={num(report.totals.smoke_events)} accent="text-amber-300" />
            <KpiCard label="Mẫu (loại)" value={num(report.totals.sample_events)} accent="text-amber-300" />
          </div>

          <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
            <h3 className="mb-2 text-sm font-bold text-white">Chi tiết theo {rowKey}</h3>
            {rows.length === 0 ? (
              <p className="text-xs text-slate-500">
                Chưa có sự kiện thật trong kỳ / bộ lọc này. Không hiển thị số 0 như dữ liệu đã đo.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-left text-xs">
                  <thead className="text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="whitespace-nowrap px-2 py-1.5">{rowKey}</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Lượt xem</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Tương tác</th>
                      <th className="whitespace-nowrap px-2 py-1.5">CTA</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Tiện ích</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Affiliate</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Sự kiện thật</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Kiểm thử</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Mẫu</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Loại dữ liệu</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 text-slate-300">
                    {rows.map((row, index) => (
                      <tr key={`${text(row[rowKey])}-${index}`}>
                        <td className="max-w-[280px] truncate px-2 py-1.5 font-medium text-white">
                          {rowKey === 'service'
                            ? serviceLabel(text(row[rowKey]))
                            : rowKey === 'channel'
                              ? channelLabel(text(row[rowKey]))
                              : text(row[rowKey]) || '—'}
                        </td>
                        <td className="px-2 py-1.5">{num(row.views)}</td>
                        <td className="px-2 py-1.5">{num(row.actions)}</td>
                        <td className="px-2 py-1.5">{num(row.cta_clicks)}</td>
                        <td className="px-2 py-1.5">{num(row.utility_uses)}</td>
                        <td className="px-2 py-1.5">{num(row.affiliate_clicks)}</td>
                        <td className="px-2 py-1.5">{num(row.real_events)}</td>
                        <td className="px-2 py-1.5">{num(row.smoke_events)}</td>
                        <td className="px-2 py-1.5">{num(row.sample_events)}</td>
                        <td className="px-2 py-1.5">
                          <StatusBadge status={text(row.data_status)} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
          Không tải được báo cáo dịch vụ.
        </div>
      )}
    </div>
  );
}
