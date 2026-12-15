import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  BarChart3,
  ExternalLink,
  Eye,
  FileBarChart,
  RefreshCw,
  TrendingUp,
  Users,
} from 'lucide-react';
import {
  getAnalyticsAlerts,
  getAnalyticsEffectiveness,
  getAnalyticsOverview,
  type AnalyticsAlerts,
  type AnalyticsEffectiveness,
  type AnalyticsOverview,
  type AnalyticsRow,
} from '../services/reportsApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
};

type TabKey = 'overview' | 'effectiveness' | 'alerts';

const PERIOD_OPTIONS = [
  { value: '7', label: '7 ngày qua' },
  { value: '30', label: '30 ngày qua' },
  { value: '90', label: '90 ngày qua' },
];

const GROUP_OPTIONS = [
  { value: 'property', label: 'Tin đăng' },
  { value: 'sale', label: 'Sale' },
  { value: 'article', label: 'Bài viết' },
  { value: 'utility', label: 'Tiện ích' },
  { value: 'channel', label: 'Kênh' },
  { value: 'source', label: 'Nguồn' },
  { value: 'campaign', label: 'Chiến dịch' },
  { value: 'page', label: 'Trang' },
];

const ALERT_TYPE_LABELS: Record<string, string> = {
  high_views_no_contact: 'Nhiều view nhưng chưa liên hệ',
  expired_with_traffic: 'Hết hạn nhưng còn traffic',
  stale_price: 'Lâu chưa cập nhật / giá cũ',
};

const SEVERITY_STYLES: Record<string, { card: string; badge: string; label: string }> = {
  error: {
    card: 'border-rose-500/30 bg-rose-500/5',
    badge: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
    label: 'Nghiêm trọng',
  },
  warning: {
    card: 'border-amber-500/30 bg-amber-500/5',
    badge: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    label: 'Cảnh báo',
  },
  info: {
    card: 'border-slate-800 bg-slate-950/40',
    badge: 'border-slate-700 bg-slate-900 text-slate-300',
    label: 'Thông tin',
  },
};

function toNumber(value: unknown): number {
  const num = Number(value);
  return Number.isFinite(num) ? num : 0;
}

function formatPct(value: unknown): string {
  return `${(toNumber(value) * 100).toFixed(1)}%`;
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return '--';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('vi-VN', { hour12: false });
}

function StatTile({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
      <p className="text-[10px] uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-lg font-bold text-white">{value}</p>
      {hint && <p className="text-[10px] text-slate-500">{hint}</p>}
    </div>
  );
}

function RateChips({ row }: { row: AnalyticsRow }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
      <span className="rounded-full border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-slate-300">
        {toNumber(row.views)} view
      </span>
      <span className="rounded-full border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-slate-300">
        {toNumber(row.leads)} lead
      </span>
      <span className="rounded-full border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-slate-300">
        {toNumber(row.contacts)} liên hệ
      </span>
      <span className="rounded-full border border-emerald-500/25 bg-emerald-500/10 px-1.5 py-0.5 text-emerald-300">
        {formatPct(row.contact_rate)}
      </span>
    </div>
  );
}

export default function AnalyticsReportsPage({ onNotify }: Props) {
  const [tab, setTab] = useState<TabKey>('overview');
  const [days, setDays] = useState('30');
  const [loading, setLoading] = useState(true);

  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [effectiveness, setEffectiveness] = useState<AnalyticsEffectiveness | null>(null);
  const [groupBy, setGroupBy] = useState('property');
  const [alerts, setAlerts] = useState<AnalyticsAlerts | null>(null);
  const [minViews, setMinViews] = useState('10');
  const [staleDays, setStaleDays] = useState('30');
  const [alertDays, setAlertDays] = useState('30');

  const loadOverview = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getAnalyticsOverview({ days });
        setOverview(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được báo cáo tổng quan.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [days, onNotify],
  );

  const loadEffectiveness = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getAnalyticsEffectiveness({ group_by: groupBy, days });
        setEffectiveness(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được báo cáo hiệu quả.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [groupBy, days, onNotify],
  );

  const loadAlerts = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getAnalyticsAlerts({
          min_views: minViews,
          stale_days: staleDays,
          days: alertDays,
        });
        setAlerts(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được cảnh báo.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [minViews, staleDays, alertDays, onNotify],
  );

  useEffect(() => {
    if (tab === 'overview') void loadOverview(overview !== null);
    else if (tab === 'effectiveness') void loadEffectiveness(effectiveness !== null);
    else void loadAlerts(alerts !== null);
  }, [tab, loadOverview, loadEffectiveness, loadAlerts]);

  const refreshCurrent = () => {
    if (tab === 'overview') void loadOverview();
    else if (tab === 'effectiveness') void loadEffectiveness();
    else void loadAlerts();
  };

  const dayRows = overview?.by_day || [];
  const recentDays = dayRows.slice(-14).reverse();
  const chartDays = [...recentDays].reverse();
  const chartMax = Math.max(
    1,
    ...chartDays.map(row =>
      Math.max(
        toNumber(row.events),
        toNumber(row.views),
        toNumber(row.leads),
        toNumber(row.lead_records),
        toNumber(row.crm_customers),
      ),
    ),
  );
  const chartHasData = chartDays.some(row =>
    ['events', 'views', 'leads', 'lead_records', 'crm_customers'].some(key => toNumber(row[key]) > 0),
  );

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold text-white">
              <BarChart3 className="h-5 w-5 text-rose-400" />
              Báo cáo hiệu quả
            </h2>
            <p className="text-xs text-slate-400">
              Tổng quan traffic, hiệu quả theo từng đối tượng và cảnh báo vận hành tin đăng.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={days}
              onChange={event => setDays(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              {PERIOD_OPTIONS.map(option => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={refreshCurrent}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Tải lại
            </button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {(
            [
              { key: 'overview', label: 'Tổng quan', icon: FileBarChart },
              { key: 'effectiveness', label: 'Hiệu quả theo đối tượng', icon: TrendingUp },
              { key: 'alerts', label: 'Cảnh báo', icon: AlertCircle },
            ] as Array<{ key: TabKey; label: string; icon: React.ComponentType<{ className?: string }> }>
          ).map(item => {
            const Icon = item.icon;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setTab(item.key)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                  tab === item.key
                    ? 'border border-rose-500/30 bg-rose-500/15 text-rose-300'
                    : 'border border-slate-800 text-slate-400 hover:text-white'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      {loading && !overview && !effectiveness && !alerts ? (
        <div className="flex flex-col items-center justify-center py-16 space-y-3">
          <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
          <p className="text-sm text-slate-400">Đang tải báo cáo…</p>
        </div>
      ) : null}

      {tab === 'overview' && overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            <StatTile label="Lượt xem" value={toNumber(overview.totals.views).toLocaleString('vi-VN')} />
            <StatTile label="Liên hệ" value={toNumber(overview.totals.contacts).toLocaleString('vi-VN')} hint={`Tỷ lệ ${formatPct(overview.totals.contact_rate)}`} />
            <StatTile
              label="Leads"
              value={toNumber(overview.totals.leads).toLocaleString('vi-VN')}
              hint={`Tỷ lệ ${formatPct(overview.totals.lead_rate)}`}
            />
            <StatTile label="Lead mới" value={toNumber(overview.totals.lead_records).toLocaleString('vi-VN')} hint="Bản ghi lead trong kỳ" />
            <StatTile label="Khách CRM" value={toNumber(overview.totals.crm_customers).toLocaleString('vi-VN')} hint="Khách tạo mới trong kỳ" />
            <StatTile label="Tiện ích" value={toNumber(overview.totals.utility_uses).toLocaleString('vi-VN')} />
            <StatTile label="Điểm hiệu quả" value={toNumber(overview.totals.score).toLocaleString('vi-VN')} />
            <StatTile label="Tổng sự kiện" value={toNumber(overview.totals.events).toLocaleString('vi-VN')} />
            <StatTile label="Gọi điện" value={toNumber(overview.totals.call_clicks).toLocaleString('vi-VN')} />
            <StatTile label="Zalo" value={toNumber(overview.totals.zalo_clicks).toLocaleString('vi-VN')} />
            <StatTile label="Thao tác khác" value={toNumber(overview.totals.actions).toLocaleString('vi-VN')} />
            <StatTile label="Khách truy cập" value={toNumber(overview.totals.visitors).toLocaleString('vi-VN')} />
          </div>

          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-white">
              <Eye className="h-4 w-4 text-rose-400" />
              Tin đăng nổi bật
            </h3>
            {(overview.top_properties || []).length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có dữ liệu traffic cho tin đăng trong khoảng thời gian này.</p>
            ) : (
              <div className="space-y-1.5">
                {overview.top_properties.map((row, index) => (
                  <div
                    key={row.property_id || index}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-semibold text-slate-200">
                        <span className="mr-1.5 text-slate-500">#{index + 1}</span>
                        {row.title || row.property_id}
                      </p>
                      {row.slug && (
                        <a
                          href={`/${row.slug}`}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-0.5 inline-flex items-center gap-1 text-[10px] text-rose-400 hover:text-rose-300"
                        >
                          /{row.slug}
                          <ExternalLink className="h-2.5 w-2.5" />
                        </a>
                      )}
                    </div>
                    <RateChips row={row} />
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
              <h3 className="mb-2 text-sm font-bold text-white">Tiện ích được dùng nhiều</h3>
              {(overview.top_utilities || []).length === 0 ? (
                <p className="text-xs text-slate-500">Chưa có dữ liệu.</p>
              ) : (
                <div className="space-y-1.5">
                  {overview.top_utilities.slice(0, 8).map((row, index) => (
                    <div key={row.tool_key || index} className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate text-slate-300">{row.name || row.tool_key}</span>
                      <span className="shrink-0 rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-300">
                        {toNumber(row.utility_uses)} lượt
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
              <h3 className="mb-2 text-sm font-bold text-white">Bài viết nổi bật</h3>
              {(overview.top_articles || []).length === 0 ? (
                <p className="text-xs text-slate-500">Chưa có dữ liệu.</p>
              ) : (
                <div className="space-y-1.5">
                  {overview.top_articles.slice(0, 8).map((row, index) => (
                    <div key={row.article_id || index} className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate text-slate-300">{row.title || row.article_id}</span>
                      <span className="shrink-0 text-[10px] text-slate-400">
                        {toNumber(row.views)} view · {toNumber(row.leads)} lead
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
              <h3 className="mb-2 text-sm font-bold text-white">Theo nguồn / kênh</h3>
              <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2 lg:grid-cols-1">
                <div>
                  <p className="mb-1 text-[10px] font-semibold uppercase text-slate-500">Nguồn</p>
                  {(overview.by_source || []).slice(0, 5).map((row, index) => (
                    <div key={row.source || index} className="flex justify-between gap-2 text-slate-300">
                      <span className="truncate">{row.source || '(không rõ)'}</span>
                      <span className="shrink-0 text-slate-500">{toNumber(row.events)}</span>
                    </div>
                  ))}
                  {(overview.by_source || []).length === 0 && <p className="text-slate-500">Chưa có dữ liệu.</p>}
                </div>
                <div>
                  <p className="mb-1 text-[10px] font-semibold uppercase text-slate-500">Kênh</p>
                  {(overview.by_channel || []).slice(0, 5).map((row, index) => (
                    <div key={row.channel || index} className="flex justify-between gap-2 text-slate-300">
                      <span className="truncate">{row.channel || '(không rõ)'}</span>
                      <span className="shrink-0 text-slate-500">{toNumber(row.events)}</span>
                    </div>
                  ))}
                  {(overview.by_channel || []).length === 0 && <p className="text-slate-500">Chưa có dữ liệu.</p>}
                </div>
              </div>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <h3 className="mb-1 flex items-center gap-1.5 text-sm font-bold text-white">
              <TrendingUp className="h-4 w-4 text-rose-400" />
              Biểu đồ 14 ngày gần nhất
            </h3>
            <div className="mb-2 flex flex-wrap items-center gap-3 text-[10px] text-slate-400">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-rose-400" /> Sự kiện
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-sky-400" /> Lượt xem
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-emerald-400" /> Leads
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-sm bg-amber-400" /> Khách CRM
              </span>
            </div>
            {!chartHasData ? (
              <p className="text-xs text-slate-500">Chưa có dữ liệu trong 14 ngày gần nhất.</p>
            ) : (
              <div className="flex h-32 items-end gap-1 overflow-x-auto">
                {chartDays.map(row => {
                  const bars = [
                    { key: 'events', color: 'bg-rose-400', value: toNumber(row.events) },
                    { key: 'views', color: 'bg-sky-400', value: toNumber(row.views) },
                    { key: 'leads', color: 'bg-emerald-400', value: toNumber(row.leads) },
                    { key: 'crm_customers', color: 'bg-amber-400', value: toNumber(row.crm_customers) },
                  ];
                  return (
                    <div key={row.date} className="flex min-w-[20px] flex-1 flex-col items-center gap-1">
                      <div className="flex h-24 w-full items-end justify-center gap-[2px]">
                        {bars.map(bar => (
                          <div
                            key={bar.key}
                            className={`w-1 rounded-t ${bar.color}`}
                            style={{ height: `${Math.max(0, (bar.value / chartMax) * 100)}%` }}
                            title={`${row.date} ${bar.key}: ${bar.value}`}
                          />
                        ))}
                      </div>
                      <span className="text-[9px] text-slate-500">{String(row.date || '').slice(5)}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-white">
              <Users className="h-4 w-4 text-rose-400" />
              Theo ngày (14 ngày gần nhất)
            </h3>
            {recentDays.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có dữ liệu theo ngày.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-500">
                      <th className="py-1.5 pr-3">Ngày</th>
                      <th className="py-1.5 pr-3 text-right">Sự kiện</th>
                      <th className="py-1.5 pr-3 text-right">View</th>
                      <th className="py-1.5 pr-3 text-right">Leads</th>
                      <th className="py-1.5 pr-3 text-right">Lead mới</th>
                      <th className="py-1.5 pr-3 text-right">Khách CRM</th>
                      <th className="py-1.5 text-right">Liên hệ</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentDays.map(row => (
                      <tr key={row.date} className="border-b border-slate-900/70 last:border-0">
                        <td className="py-1.5 pr-3 text-slate-300">{row.date}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{toNumber(row.events)}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{toNumber(row.views)}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{toNumber(row.leads)}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{toNumber(row.lead_records)}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{toNumber(row.crm_customers)}</td>
                        <td className="py-1.5 text-right text-slate-300">{toNumber(row.contacts)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'effectiveness' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-slate-900 bg-slate-900/40 p-3">
            <span className="text-xs font-semibold text-slate-300">Nhóm theo</span>
            <select
              value={groupBy}
              onChange={event => setGroupBy(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              {GROUP_OPTIONS.map(option => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <span className="text-[11px] text-slate-500">
              {effectiveness?.period ? `${formatDateTime(effectiveness.period.from)} → ${formatDateTime(effectiveness.period.to)}` : ''}
            </span>
          </div>

          {!effectiveness ? (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Đang tải…
            </div>
          ) : effectiveness.items.length === 0 ? (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Chưa có dữ liệu hiệu quả cho nhóm này.
            </div>
          ) : (
            <div className="space-y-2">
              {effectiveness.items.map((row, index) => (
                <div
                  key={`${row.key}-${index}`}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-900 bg-slate-900/40 px-4 py-2.5"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-semibold text-slate-200">
                      <span className="mr-1.5 text-slate-500">#{index + 1}</span>
                      {row.title || row.email || row.key}
                    </p>
                    <p className="mt-0.5 text-[10px] text-slate-500">
                      {row.key}
                      {row.status ? ` · ${row.status}` : ''}
                      {row.slug ? ` · /${row.slug}` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <RateChips row={row} />
                    <span className="rounded-full border border-rose-500/25 bg-rose-500/10 px-2 py-0.5 text-[10px] font-semibold text-rose-300">
                      Điểm {toNumber(row.score)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'alerts' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-slate-900 bg-slate-900/40 p-3">
            <span className="text-xs font-semibold text-slate-300">Bộ lọc cảnh báo</span>
            <select
              value={minViews}
              onChange={event => setMinViews(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              <option value="5">Tối thiểu 5 view</option>
              <option value="10">Tối thiểu 10 view</option>
              <option value="20">Tối thiểu 20 view</option>
              <option value="50">Tối thiểu 50 view</option>
            </select>
            <select
              value={staleDays}
              onChange={event => setStaleDays(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              <option value="15">Chưa cập nhật &gt; 15 ngày</option>
              <option value="30">Chưa cập nhật &gt; 30 ngày</option>
              <option value="60">Chưa cập nhật &gt; 60 ngày</option>
            </select>
            <select
              value={alertDays}
              onChange={event => setAlertDays(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              {PERIOD_OPTIONS.map(option => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          {alerts && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <StatTile label="Tổng cảnh báo" value={toNumber(alerts.total)} />
              <StatTile label="Nhiều view chưa liên hệ" value={toNumber(alerts.counts?.high_views_no_contact)} />
              <StatTile label="Hết hạn còn traffic" value={toNumber(alerts.counts?.expired_with_traffic)} />
              <StatTile label="Giá cũ / lâu chưa cập nhật" value={toNumber(alerts.counts?.stale_price)} />
            </div>
          )}

          {!alerts ? (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Đang tải…
            </div>
          ) : alerts.alerts.length === 0 ? (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Không có cảnh báo nào với bộ lọc hiện tại.
            </div>
          ) : (
            <div className="space-y-2">
              {alerts.alerts.map((alert, index) => {
                const style = SEVERITY_STYLES[alert.severity] || SEVERITY_STYLES.info;
                return (
                  <div
                    key={`${alert.type}-${alert.property_id || index}`}
                    className={`rounded-2xl border p-3.5 ${style.card}`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${style.badge}`}>
                            {style.label}
                          </span>
                          <span className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-300">
                            {ALERT_TYPE_LABELS[alert.type] || alert.type}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs font-semibold text-white">
                          {alert.title || alert.property_id}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">{alert.message}</p>
                        {alert.metrics && (
                          <div className="mt-1.5 flex flex-wrap gap-1.5 text-[10px]">
                            {Object.entries(alert.metrics)
                              .filter(([, value]) => value !== null && value !== undefined && value !== '')
                              .map(([key, value]) => (
                                <span
                                  key={key}
                                  className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-slate-300"
                                >
                                  {key}: {typeof value === 'number' ? value.toLocaleString('vi-VN') : String(value)}
                                </span>
                              ))}
                          </div>
                        )}
                      </div>
                      {alert.slug && (
                        <a
                          href={`/${alert.slug}`}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold text-rose-400 hover:text-rose-300"
                        >
                          Xem tin
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
