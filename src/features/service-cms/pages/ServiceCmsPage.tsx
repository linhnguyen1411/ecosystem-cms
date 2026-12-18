import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Circle,
  ExternalLink,
  RefreshCw,
  Settings as SettingsIcon,
} from 'lucide-react';
import {
  getServiceDashboard,
  getServiceHealthOne,
  getServiceOverview,
  type CmsHealth,
  type HlcpReconciliation,
  type HlcpSummarySnapshot,
  type ServiceConfig,
  type ServiceDashboard,
  type ServiceHealth,
  type ServiceOverview,
  type ServiceOverviewCard,
} from '../services/serviceCmsApi';
import {
  DataNoteBanner,
  HealthBadge,
  KpiCard,
  SERVICE_ORDER,
  StatusBadge,
  healthMeta,
  serviceLabel,
} from '../components/ui';
import ServiceConfigForm from '../components/ServiceConfigForm';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
  onSelectTab: (tab: string) => void;
  serviceKey?: string;
};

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
    second: '2-digit',
    hour12: false,
  }).format(date);
}

function formatDate(value?: string | null): string {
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

function num(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function adminReason(card: ServiceOverviewCard | ServiceConfig): string {
  const adminUrl = 'admin_ready' in card ? card.admin_url : card.admin_url;
  const enabled = card.admin_enabled;
  if (!adminUrl) return 'Chưa cấu hình URL quản trị riêng';
  if (!enabled) return 'Nút quản trị riêng đang tắt trong cấu hình';
  return '';
}

function AdminNavButton({ service, compact = false }: { service: ServiceOverviewCard | ServiceConfig; compact?: boolean }) {
  const ready = 'admin_ready' in service ? service.admin_ready : Boolean(service.admin_url && service.admin_enabled);
  const reason = ready ? '' : adminReason(service);
  const base =
    'inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition-all';
  if (ready) {
    return (
      <a
        href={service.admin_url}
        target="_blank"
        rel="noopener noreferrer"
        className={`${base} border-rose-500/50 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25`}
      >
        <ExternalLink className="h-3.5 w-3.5" /> Quản trị riêng
      </a>
    );
  }
  return (
    <span className="inline-flex min-w-0 flex-col items-start gap-0.5">
      <button
        type="button"
        disabled
        title={reason}
        className={`${base} cursor-not-allowed border-slate-800 bg-slate-900/60 text-slate-500`}
      >
        <ExternalLink className="h-3.5 w-3.5" /> Quản trị riêng
      </button>
      {!compact && <span className="text-[10px] leading-tight text-slate-500">{reason}</span>}
    </span>
  );
}

function HealthPanel({
  health,
  onCheck,
  checking,
  disabledReason,
}: {
  health: ServiceHealth;
  onCheck: () => void;
  checking: boolean;
  disabledReason?: string | null;
}) {
  const canCheck = health.probe_enabled !== false && !disabledReason;
  const thresholds = health.thresholds;
  return (
    <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-white">Sức khỏe dịch vụ</h3>
        <div className="flex flex-wrap items-center gap-1.5">
          <HealthBadge status={health.status} />
          <button
            type="button"
            disabled={!canCheck || checking}
            title={!canCheck ? health.probe_disabled_reason || disabledReason || 'Chưa thể kiểm tra' : undefined}
            onClick={onCheck}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${checking ? 'animate-spin' : ''}`} />
            {checking ? 'Đang kiểm tra…' : 'Kiểm tra ngay'}
          </button>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-1.5 text-[11px] text-slate-400 sm:grid-cols-2">
        <p className="break-words">
          <span className="text-slate-500">Địa chỉ kiểm tra:</span>{' '}
          <span className="break-all text-slate-300">{health.target || 'Chưa cấu hình'}</span>
        </p>
        <p>
          <span className="text-slate-500">Lần kiểm tra gần nhất:</span>{' '}
          <span className="text-slate-300">{formatTime(health.checked_at)}</span>
        </p>
        <p>
          <span className="text-slate-500">Mã HTTP:</span> {health.status_code ?? '—'} ·{' '}
          <span className="text-slate-500">Thời gian phản hồi:</span>{' '}
          {health.response_ms !== null && health.response_ms !== undefined ? `${health.response_ms} ms` : '—'}
          {health.quality === 'slow' ? ' (chậm)' : ''}
        </p>
        <p>
          <span className="text-slate-500">Ngưỡng cảnh báo:</span>{' '}
          {thresholds
            ? `chậm > ${thresholds.slow_ms} ms · quá giờ > ${thresholds.timeout_ms} ms`
            : '—'}
        </p>
      </div>
      {health.last_error && health.status !== 'not_connected' && health.status !== 'not_checked' && (
        <p className="break-words rounded-lg border border-rose-500/30 bg-rose-500/5 px-2 py-1 text-[11px] text-rose-200">
          Lỗi gần nhất: {health.last_error}
        </p>
      )}
      {!canCheck && (health.probe_disabled_reason || disabledReason) && (
        <p className="break-words rounded-lg border border-slate-800 bg-slate-950/50 px-2 py-1 text-[11px] text-slate-400">
          {health.probe_disabled_reason || disabledReason}
        </p>
      )}
      {health.uptime_note && <p className="text-[11px] text-slate-500">{health.uptime_note}</p>}
      {health.note && <p className="text-[11px] text-slate-500">{health.note}</p>}
    </div>
  );
}

const SUMMARY_METRIC_LABELS: Record<string, string> = {
  visits: 'Phiên truy cập',
  page_views: 'Lượt xem trang',
  signups: 'Đăng ký mới',
  active_users: 'Người dùng hoạt động',
  conversions: 'Chuyển đổi chính',
  affiliate_clicks: 'Click affiliate',
  leads_submitted: 'Lead hợp lệ',
  clubs_created: 'Câu lạc bộ tạo mới',
  matches_recorded: 'Trận ghi nhận',
  tournaments_created: 'Giải đấu tạo mới',
  parent_signups: 'Phụ huynh đăng ký',
  orders_submitted: 'Đơn hàng gửi',
  order_value_vnd: 'Giá trị đơn (VND)',
  games_started: 'Lượt bắt đầu game',
  games_completed: 'Lượt hoàn thành game',
};

function summaryStatusMeta(status?: string | null): { label: string; className: string } {
  if (status === 'ok') return { label: 'Đã cập nhật', className: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' };
  if (status === 'stale') return { label: 'Bản gần nhất (stale)', className: 'border-amber-500/40 bg-amber-500/10 text-amber-300' };
  if (status === 'invalid') return { label: 'Payload không hợp lệ', className: 'border-rose-500/40 bg-rose-500/10 text-rose-300' };
  if (status === 'unreachable') return { label: 'Không gọi được', className: 'border-rose-500/40 bg-rose-500/10 text-rose-300' };
  if (status === 'not_configured') return { label: 'Chưa cấu hình HMAC', className: 'border-slate-700 bg-slate-900/70 text-slate-400' };
  return { label: 'Chưa có URL summary', className: 'border-slate-700 bg-slate-900/70 text-slate-400' };
}

function SatelliteSummaryPanel({
  summary,
  reconciliation,
}: {
  summary?: HlcpSummarySnapshot;
  reconciliation?: HlcpReconciliation;
}) {
  if (!summary) return null;
  const metrics = summary.metrics || {};
  const metricEntries = Object.entries(metrics);
  if (metricEntries.length === 0 && ['not_configured', 'not_connected'].includes(summary.status)) {
    return null;
  }
  const meta = summaryStatusMeta(summary.status);
  const rows = reconciliation?.rows || [];
  return (
    <div className="min-w-0 space-y-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-bold text-white">Summary vệ tinh · nguồn: GET /api/cms/summary</h3>
          <p className="mt-0.5 break-all text-[11px] text-slate-400">
            {summary.endpoint ? summary.endpoint : 'Chưa có endpoint'} · kỳ {summary.period_from || summary.requested_period_from || '—'} →{' '}
            {summary.period_to || summary.requested_period_to || '—'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${meta.className}`}>
            {meta.label}
          </span>
          {summary.data_state && (
            <span className="inline-flex items-center rounded-full border border-slate-700 px-2 py-0.5 text-[11px] font-semibold text-slate-300">
              data_state: {summary.data_state}
            </span>
          )}
        </div>
      </div>
      <p className="break-words text-[11px] text-slate-400">{summary.note}</p>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-500">
        <span>Cập nhật từ vệ tinh: {formatTime(summary.fetched_at || summary.last_good_at)}</span>
        <span>Lần gọi gần nhất: {formatTime(summary.last_attempt_at)}</span>
        {summary.stale && <span className="text-amber-300">Đang giữ bản gần nhất (stale)</span>}
        {summary.cached && <span>Lấy từ cache CMS</span>}
        {summary.error && summary.status !== 'ok' && <span className="text-rose-300">Lỗi: {summary.error}</span>}
      </div>
      {metricEntries.length > 0 && (
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-4">
          {metricEntries.map(([key, value]) => (
            <div key={key} className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/50 px-2.5 py-2">
              <p className="text-[10px] text-slate-500">{SUMMARY_METRIC_LABELS[key] || key}</p>
              <p className="text-sm font-bold text-white">{value === null || value === undefined ? 'Chưa đo' : num(value)}</p>
              <p className="truncate text-[10px] text-slate-600">{key}</p>
            </div>
          ))}
        </div>
      )}
      {rows.length > 0 && (
        <div className="space-y-1">
          <p className="text-[11px] font-semibold text-slate-300">Đối chiếu CMS events ↔ Summary vệ tinh</p>
          {reconciliation?.has_discrepancy && (
            <p className="rounded-lg border border-amber-500/30 bg-amber-500/5 px-2 py-1 text-[11px] text-amber-200">
              Hai nguồn đang lệch nhau; hiển thị cả hai kèm nhãn nguồn, không tự chọn một bên.
            </p>
          )}
          <div className="space-y-1">
            {rows.map(row => (
              <div
                key={row.metric}
                className="grid grid-cols-2 items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/40 px-2 py-1.5 text-[11px] sm:grid-cols-4"
              >
                <span className="font-semibold text-slate-200">{SUMMARY_METRIC_LABELS[row.metric] || row.metric}</span>
                <span className="text-slate-400">
                  CMS events: <span className="text-slate-200">{num(row.cms_events.value)}</span>
                </span>
                <span className="text-slate-400">
                  Summary vệ tinh: <span className="text-slate-200">{num(row.satellite_summary.value)}</span>
                </span>
                <span className={row.match ? 'text-emerald-300' : 'text-amber-300'}>
                  {row.match ? 'Khớp' : `Lệch ${row.delta > 0 ? '+' : ''}${row.delta}`}
                </span>
              </div>
            ))}
          </div>
          {reconciliation?.method_note && <p className="text-[11px] text-slate-500">{reconciliation.method_note}</p>}
        </div>
      )}
    </div>
  );
}

function ChecklistRow({ done, label, detail }: { done: boolean | null; label: string; detail: string }) {
  const Icon = done === true ? CheckCircle2 : Circle;
  return (
    <div className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${done === true ? 'text-emerald-400' : 'text-slate-600'}`} />
      <div className="min-w-0">
        <p className="text-xs font-semibold text-white">{label}</p>
        <p className="break-words text-[11px] text-slate-400">{detail}</p>
      </div>
    </div>
  );
}

export default function ServiceCmsPage({ onNotify, onSelectTab, serviceKey }: Props) {
  const [days, setDays] = useState(30);
  const [overview, setOverview] = useState<ServiceOverview | null>(null);
  const [dashboard, setDashboard] = useState<ServiceDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(false);
  const [editingConfig, setEditingConfig] = useState(false);

  const loadOverview = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getServiceOverview({ days });
        setOverview(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được tổng quan dịch vụ.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [days, onNotify],
  );

  const loadDashboard = useCallback(
    async (silent = false) => {
      if (!serviceKey) return;
      if (!silent) setLoading(true);
      try {
        const data = await getServiceDashboard(serviceKey, { days });
        setDashboard(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được dashboard dịch vụ.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [days, onNotify, serviceKey],
  );

  useEffect(() => {
    setEditingConfig(false);
    setDashboard(null);
    if (serviceKey) {
      void loadDashboard();
    } else {
      void loadOverview();
    }
  }, [serviceKey, loadDashboard, loadOverview]);

  const sortedCards = useMemo(() => {
    if (!overview) return [];
    const order = new Map<string, number>(SERVICE_ORDER.map((key, index) => [key, index]));
    return [...overview.services].sort(
      (a, b) => (order.get(a.key) ?? 99) - (order.get(b.key) ?? 99),
    );
  }, [overview]);

  const refresh = async () => {
    setBusy(true);
    try {
      if (serviceKey) await loadDashboard(true);
      else await loadOverview(true);
    } finally {
      setBusy(false);
    }
  };

  const checkHealth = async (key: string) => {
    setChecking(true);
    try {
      const result = await getServiceHealthOne(key, true);
      if (serviceKey) {
        setDashboard(prev => (prev ? { ...prev, health: result } : prev));
      } else {
        setOverview(prev => {
          if (!prev) return prev;
          return {
            ...prev,
            services: prev.services.map(card =>
              card.key === key ? { ...card, health: result } : card,
            ),
            health: {
              ...prev.health,
              services: prev.health.services.map(item =>
                item.service_key === key ? result : item,
              ),
            },
          };
        });
      }
      onNotify('Đã kiểm tra sức khỏe dịch vụ.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không kiểm tra được sức khỏe dịch vụ.', 'error');
    } finally {
      setChecking(false);
    }
  };

  const handleConfigSaved = (updated: ServiceConfig) => {
    setEditingConfig(false);
    if (dashboard) setDashboard({ ...dashboard, service: updated });
    onNotify(`Đã cập nhật cấu hình ${updated.name}.`, 'success');
    void refresh();
  };

  if (loading && !overview && !dashboard) {
    return <div className="p-4 text-sm text-slate-400">Đang tải dữ liệu dịch vụ…</div>;
  }

  if (!serviceKey) {
    if (!overview) {
      return (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 text-center text-sm text-slate-400">
          Không tải được tổng quan dịch vụ.
        </div>
      );
    }
    const totals = overview.totals;
    return (
      <div className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-base font-bold text-white">
              <BarChart3 className="h-5 w-5 shrink-0 text-rose-400" /> Tổng quan dịch vụ
            </h2>
            <p className="mt-0.5 break-words text-[11px] text-slate-400">
              {formatTime(String(overview.period.from || ''))} → {formatTime(String(overview.period.to || ''))} (giờ Việt Nam) · Cập nhật{' '}
              {formatTime(overview.generated_at)}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <select
              value={days}
              onChange={e => setDays(Number(e.target.value))}
              className="rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-xs text-white"
            >
              <option value={7}>7 ngày</option>
              <option value={14}>14 ngày</option>
              <option value={30}>30 ngày</option>
              <option value={90}>90 ngày</option>
            </select>
            <button
              type="button"
              onClick={() => void refresh()}
              disabled={busy}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} /> Tải lại
            </button>
          </div>
        </div>

        <DataNoteBanner status={overview.data_status} note={overview.data_note} />

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <KpiCard label="Sự kiện thật" value={num(totals.real_events)} accent="text-rose-300" />
          <KpiCard label="Lượt xem thật" value={num(totals.views)} />
          <KpiCard label="Tương tác thật" value={num(totals.actions)} />
          <KpiCard label="Click CTA" value={num(totals.cta_clicks)} />
          <KpiCard label="Dùng tiện ích" value={num(totals.utility_uses)} />
          <KpiCard label="Click affiliate" value={num(totals.affiliate_clicks)} />
        </div>
        <p className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
          Không tính vào KPI: {num(totals.smoke_events)} sự kiện kiểm thử/smoke và {num(totals.sample_events)} sự kiện mẫu.
          Chi tiết theo kênh, nguồn, nội dung nằm ở Báo cáo dịch vụ.
        </p>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {sortedCards.map(card => (
            <div key={card.key} className="flex min-w-0 flex-col gap-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="truncate text-sm font-bold text-white">{serviceLabel(card.key)}</h3>
                  <p className="break-all text-[11px] text-slate-400">
                    {card.domain || 'Chưa cấu hình tên miền'}
                  </p>
                </div>
                <StatusBadge status={card.data_status} />
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                <span className="rounded-md border border-slate-700 px-1.5 py-0.5">
                  {card.status === 'active' ? 'Đang hoạt động' : card.status === 'planned' ? 'Đang lên kế hoạch' : 'Tạm tắt'}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Activity className="h-3 w-3" />
                  <HealthBadge status={card.health?.status} />
                </span>
              </div>
              {card.data_status === 'real' || card.data_status === 'partial' ? (
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2 py-1.5">
                    <p className="text-[10px] text-slate-500">Lượt xem thật</p>
                    <p className="text-sm font-bold text-white">{num(card.totals.views)}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2 py-1.5">
                    <p className="text-[10px] text-slate-500">Tương tác thật</p>
                    <p className="text-sm font-bold text-white">{num(card.totals.actions)}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2 py-1.5">
                    <p className="text-[10px] text-slate-500">Click affiliate</p>
                    <p className="text-sm font-bold text-white">{num(card.totals.affiliate_clicks)}</p>
                  </div>
                </div>
              ) : (
                <p className="rounded-lg border border-slate-800 bg-slate-950/50 px-2 py-1.5 text-[11px] text-slate-400">
                  Chưa nối dữ liệu đo lường cho dịch vụ này.
                </p>
              )}
              <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => onSelectTab(`service-${card.key}`)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
                >
                  {card.data_status === 'real' || card.data_status === 'partial' ? 'Xem dashboard' : 'Chi tiết & kết nối'}
                </button>
                <AdminNavButton service={card} />
              </div>
            </div>
          ))}
        </div>

        {overview.health?.cms && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-white">Sức khỏe hệ thống CMS</h3>
              <HealthBadge status={overview.health.cms.status} />
            </div>
            <div className="mt-1.5 grid grid-cols-1 gap-1.5 text-[11px] text-slate-400 sm:grid-cols-2 lg:grid-cols-5">
              <p>Cơ sở dữ liệu: <span className="text-slate-200">{overview.health.cms.db === 'ok' ? 'Hoạt động' : 'Lỗi'}</span></p>
              <p>Kiểm tra lúc: <span className="text-slate-200">{formatTime(overview.health.cms.timestamp)}</span></p>
              <p>
                Bộ nhớ:{' '}
                <span className="text-slate-200">
                  {overview.health.cms.memory && Number.isFinite(Number(overview.health.cms.memory.used_percent))
                    ? `${Number(overview.health.cms.memory.used_percent)}% (${num(overview.health.cms.memory.used_mb)}/${num(overview.health.cms.memory.total_mb)} MB)`
                    : 'Chưa có số liệu'}
                </span>
              </p>
              <p>
                Ổ đĩa trống:{' '}
                <span className="text-slate-200">
                  {overview.health.cms.disk && Number.isFinite(Number(overview.health.cms.disk.free_percent))
                    ? `${Number(overview.health.cms.disk.free_percent)}% (${num(overview.health.cms.disk.free_gb)}/${num(overview.health.cms.disk.total_gb)} GB)`
                    : 'Chưa có số liệu'}
                </span>
              </p>
              <p>
                Thời gian chạy tiến trình:{' '}
                <span className="text-slate-200">
                  {overview.health.cms.uptime_seconds !== undefined
                    ? `${Math.round(overview.health.cms.uptime_seconds)} giây`
                    : '—'}
                </span>
              </p>
            </div>
            {overview.health.cms.uptime_note && (
              <p className="mt-1 text-[11px] text-slate-500">{overview.health.cms.uptime_note}</p>
            )}
          </div>
        )}
      </div>
    );
  }

  if (!dashboard) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 text-center text-sm text-slate-400">
        Không tải được dữ liệu dịch vụ {serviceLabel(serviceKey)}.
      </div>
    );
  }

  const service = dashboard.service;
  const isConnected = dashboard.data_status === 'real' || dashboard.data_status === 'partial';
  const totals = dashboard.totals;
  const health = dashboard.health;
  const adminReady = Boolean(service.admin_url && service.admin_enabled);

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
        <div className="min-w-0">
          <h2 className="truncate text-base font-bold text-white">Dịch vụ {serviceLabel(service.key)}</h2>
          <p className="mt-0.5 break-all text-[11px] text-slate-400">
            {service.domain || 'Chưa cấu hình tên miền'}
            {service.public_url ? ` · ${service.public_url}` : ''}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <select
            value={days}
            onChange={e => setDays(Number(e.target.value))}
            className="rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-xs text-white"
          >
            <option value={7}>7 ngày</option>
            <option value={14}>14 ngày</option>
            <option value={30}>30 ngày</option>
            <option value={90}>90 ngày</option>
          </select>
          <button
            type="button"
            onClick={() => setEditingConfig(v => !v)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
          >
            <SettingsIcon className="h-3.5 w-3.5" /> Cấu hình
          </button>
          <button
            type="button"
            onClick={() => void refresh()}
            disabled={busy}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} /> Tải lại
          </button>
          <button
            type="button"
            onClick={() => onSelectTab('dashboard')}
            className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
          >
            ← Tổng quan
          </button>
        </div>
      </div>

      {editingConfig && (
        <ServiceConfigForm
          service={service}
          onNotify={onNotify}
          onSaved={handleConfigSaved}
          onClose={() => setEditingConfig(false)}
        />
      )}

      {!isConnected ? (
        <>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <h3 className="text-base font-bold text-white">Chưa nối dữ liệu</h3>
                <p className="mt-0.5 break-words text-xs text-slate-400">{dashboard.data_note}</p>
              </div>
              <StatusBadge status={dashboard.data_status} />
            </div>
            {num(totals.excluded_events) > 0 && (
              <p className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-1.5 text-[11px] text-slate-400">
                Đã tách riêng khỏi KPI: {num(totals.smoke_events)} sự kiện kiểm thử/smoke và{' '}
                {num(totals.sample_events)} sự kiện mẫu.
              </p>
            )}
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              <ChecklistRow
                done={adminReady}
                label="Quản trị riêng"
                detail={
                  adminReady
                    ? `Đã cấu hình: ${service.admin_url}`
                    : service.admin_url
                      ? 'Đã có URL nhưng nút đang tắt trong cấu hình.'
                      : 'Chưa cấu hình URL quản trị riêng của dịch vụ.'
                }
              />
              <ChecklistRow
                done={false}
                label="Đo lường truy cập"
                detail="Chưa có sự kiện thật từ tên miền/kênh thật của dịch vụ trong kỳ."
              />
              <ChecklistRow
                done={null}
                label="Affiliate / kho deal"
                detail={
                  dashboard.affiliate.links.length > 0
                    ? `${dashboard.affiliate.links.length} link trong kho; chưa có click thật được ghi nhận.`
                    : 'Chưa có link affiliate thật gắn vị trí hiển thị.'
                }
              />
              <ChecklistRow
                done={health.status === 'online'}
                label="Sức khỏe dịch vụ"
                detail={
                  health.target
                    ? `${healthMeta(health.status).label} · kiểm tra lần cuối ${formatTime(health.checked_at)}`
                    : health.probe_disabled_reason || 'Chưa cấu hình địa chỉ để kiểm tra.'
                }
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setEditingConfig(true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white hover:bg-rose-600"
              >
                <SettingsIcon className="h-3.5 w-3.5" /> Cấu hình dịch vụ
              </button>
              <button
                type="button"
                onClick={() => onSelectTab('deal-vault')}
                className="rounded-xl border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
              >
                Mở kho deal
              </button>
              <button
                type="button"
                onClick={() => onSelectTab('content-plan')}
                className="rounded-xl border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
              >
                Kế hoạch 14 ngày
              </button>
              <AdminNavButton service={service} />
            </div>
          </div>
          <HealthPanel
            health={health}
            onCheck={() => void checkHealth(service.key)}
            checking={checking}
            disabledReason={!health.target ? health.probe_disabled_reason : undefined}
          />
        </>
      ) : (
        <>
          <DataNoteBanner status={dashboard.data_status} note={dashboard.data_note} />
          <div className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
            Kỳ: {formatTime(String(dashboard.period.from || ''))} → {formatTime(String(dashboard.period.to || ''))} (giờ Việt Nam) · Cập nhật{' '}
            {formatTime(dashboard.generated_at)}
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            <KpiCard label="Sự kiện thật" value={num(totals.real_events)} accent="text-rose-300" />
            <KpiCard label="Lượt xem thật" value={num(totals.views)} />
            <KpiCard label="Tương tác thật" value={num(totals.actions)} />
            <KpiCard label="Click CTA" value={num(totals.cta_clicks)} />
            <KpiCard label="Dùng tiện ích" value={num(totals.utility_uses)} />
            <KpiCard label="Click affiliate" value={num(totals.affiliate_clicks)} />
          </div>
          <p className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
            Không tính vào KPI: {num(totals.smoke_events)} sự kiện kiểm thử/smoke và {num(totals.sample_events)} sự kiện mẫu.
            Chi tiết theo kênh, nguồn, nội dung, link affiliate xem tại Báo cáo dịch vụ.
          </p>
          <p className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
            Các KPI phía trên lấy từ CMS events (nguồn chuẩn cho lượt xem/click/CTA/affiliate).
            Đăng ký, câu lạc bộ, trận đấu, đơn hàng lấy từ Summary vệ tinh ở khối dưới.
          </p>
          <SatelliteSummaryPanel summary={dashboard.hlcp?.summary} reconciliation={dashboard.reconciliation} />
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => onSelectTab('service-reports')}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
            >
              <BarChart3 className="h-3.5 w-3.5" /> Báo cáo chi tiết
            </button>
            <button
              type="button"
              onClick={() => onSelectTab('deal-vault')}
              className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
            >
              Kho deal & vị trí
            </button>
            <button
              type="button"
              onClick={() => onSelectTab('content-plan')}
              className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
            >
              Kế hoạch 14 ngày
            </button>
            <button
              type="button"
              onClick={() => onSelectTab('satellite-articles')}
              className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white"
            >
              Bài vệ tinh
            </button>
            <AdminNavButton service={service} />
          </div>
          <HealthPanel
            health={health}
            onCheck={() => void checkHealth(service.key)}
            checking={checking}
            disabledReason={!health.target ? health.probe_disabled_reason : undefined}
          />
          <p className="text-[11px] text-slate-500">
            Kỳ báo cáo hiển thị theo giờ Việt Nam (Asia/Saigon). Ngày kiểm tra gần nhất:{' '}
            {formatDate(health.checked_at)}.
          </p>
        </>
      )}
    </div>
  );
}
