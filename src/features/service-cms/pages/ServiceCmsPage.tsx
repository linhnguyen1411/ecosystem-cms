import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  Activity,
  BarChart3,
  CalendarCheck,
  ExternalLink,
  Globe,
  RefreshCw,
  Settings as SettingsIcon,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import {
  getServiceDashboard,
  getServiceHealthOne,
  getServiceOverview,
  type ServiceConfig,
  type ServiceDashboard,
  type ServiceOverview,
} from '../services/serviceCmsApi';
import ServiceConfigForm from '../components/ServiceConfigForm';
import {
  DataNoteBanner,
  HealthBadge,
  KpiCard,
  StatusBadge,
  dataStatusMeta,
  serviceLabel,
} from '../components/ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  serviceKey?: string;
  onNotify: Notify;
  onSelectTab?: (tab: string) => void;
};

const SERVICE_KEYS = ['bds', 'varena', 'iqkids', 'farm'];
const PERIOD_OPTIONS = [7, 14, 30, 90];

function num(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function text(value: unknown): string {
  if (value === null || value === undefined) return '';
  return String(value);
}

function AdminNavButton({
  service,
  size = 'sm',
}: {
  service: Pick<ServiceConfig, 'admin_url' | 'admin_enabled' | 'name'>;
  size?: 'sm' | 'xs';
}) {
  const enabled = Boolean(service.admin_enabled && service.admin_url);
  const cls =
    size === 'xs'
      ? 'inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold'
      : 'inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-bold';
  if (enabled) {
    return (
      <a
        href={service.admin_url}
        target="_blank"
        rel="noopener noreferrer"
        className={`${cls} bg-rose-500 text-white hover:bg-rose-600`}
      >
        Quản trị riêng <ExternalLink className="h-3.5 w-3.5" />
      </a>
    );
  }
  return (
    <span
      title={
        !service.admin_url
          ? 'Chưa cấu hình URL quản trị riêng'
          : 'Nút điều hướng quản trị riêng đang tắt'
      }
      className={`${cls} cursor-not-allowed border border-slate-800 bg-slate-900/60 text-slate-500`}
    >
      Quản trị riêng <ExternalLink className="h-3.5 w-3.5" />
    </span>
  );
}

function BarList({
  title,
  rows,
  labelKey,
  items,
}: {
  title: string;
  rows: Array<Record<string, unknown>>;
  labelKey: string;
  items: Array<{ key: string; label: string; color?: string }>;
}) {
  const max = Math.max(1, ...rows.map(row => Math.max(...items.map(item => num(row[item.key])))));
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
      <h3 className="mb-2 text-sm font-bold text-white">{title}</h3>
      {rows.length === 0 ? (
        <p className="text-xs text-slate-500">Chưa có sự kiện trong kỳ.</p>
      ) : (
        <div className="space-y-2">
          {rows.map((row, index) => (
            <div key={index} className="space-y-1">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="truncate text-slate-300">{text(row[labelKey]) || '(không rõ)'}</span>
                <span className="shrink-0 text-slate-500">
                  {items.map(item => `${item.label} ${num(row[item.key])}`).join(' · ')}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-rose-500"
                  style={{ width: `${Math.min(100, (Math.max(...items.map(item => num(row[item.key]))) / max) * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function SimpleTable({
  title,
  rows,
  columns,
}: {
  title: string;
  rows: Array<Record<string, unknown>>;
  columns: Array<{ key: string; label: string; render?: (row: Record<string, unknown>) => ReactNode }>;
}) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
      <h3 className="mb-2 text-sm font-bold text-white">{title}</h3>
      {rows.length === 0 ? (
        <p className="text-xs text-slate-500">Chưa có dữ liệu.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-xs">
            <thead className="text-[11px] uppercase text-slate-500">
              <tr>
                {columns.map(col => (
                  <th key={col.key} className="whitespace-nowrap px-2 py-1.5 font-semibold">
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-slate-300">
              {rows.map((row, index) => (
                <tr key={index}>
                  {columns.map(col => (
                    <td key={col.key} className="whitespace-nowrap px-2 py-1.5">
                      {col.render ? col.render(row) : text(row[col.key]) || '—'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function HealthPanel({
  serviceKey,
  health,
  onProbe,
  probing,
}: {
  serviceKey: string;
  health: ServiceDashboard['health'];
  onProbe?: () => void;
  probing?: boolean;
}) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-1.5 text-sm font-bold text-white">
          <ShieldCheck className="h-4 w-4 text-emerald-400" /> Sức khỏe dịch vụ
        </h3>
        {onProbe && (
          <button
            type="button"
            onClick={onProbe}
            disabled={probing}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2 py-1 text-[11px] font-semibold text-slate-300 hover:text-white disabled:opacity-60"
          >
            <RefreshCw className={`h-3 w-3 ${probing ? 'animate-spin' : ''}`} /> Kiểm tra lại
          </button>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
        <HealthBadge status={health?.status} />
        <span className="font-mono text-[11px] text-slate-500">{serviceKey}</span>
        {health?.response_ms !== null && health?.response_ms !== undefined && (
          <span>{health.response_ms} ms</span>
        )}
        {health?.status_code !== null && health?.status_code !== undefined && (
          <span>HTTP {health.status_code}</span>
        )}
        {health?.checked_at && <span>Lúc {text(health.checked_at)}</span>}
      </div>
      {health?.target && <p className="mt-1 break-all text-[11px] text-slate-500">Đích: {health.target}</p>}
      {(health?.last_error || health?.note) && (
        <p className="mt-1 break-words text-[11px] text-amber-300/90">{health.last_error || health.note}</p>
      )}
      <p className="mt-1 text-[11px] text-slate-500">
        Chỉ kiểm tra khi bấm “Kiểm tra lại”; không tự gọi dịch vụ ngoài.
      </p>
    </div>
  );
}

function ServiceCard({
  card,
  onOpenDashboard,
  onEditConfig,
  onProbe,
}: {
  card: ServiceOverview['services'][number];
  onOpenDashboard: () => void;
  onEditConfig: () => void;
  onProbe: () => void;
}) {
  const channels = card.by_channel.slice(0, 5);
  const plan = card.content_plan_summary || {};
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <h3 className="text-base font-bold text-white">{card.name}</h3>
            <span className="rounded-full border border-slate-700 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-400">
              {card.kind === 'flagship' ? 'Mũi nhọn' : 'Vệ tinh'}
            </span>
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                card.status === 'active'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                  : 'border-slate-700 bg-slate-900/70 text-slate-400'
              }`}
            >
              {card.status === 'active' ? 'Đang chạy' : card.status === 'planned' ? 'Kế hoạch' : 'Tạm tắt'}
            </span>
          </div>
          <p className="mt-0.5 break-all text-[11px] text-slate-500">
            {card.domain || 'Chưa cấu hình tên miền'} · {card.key}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => onEditConfig()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-300 hover:text-white"
          >
            <SettingsIcon className="h-3 w-3" /> Cấu hình
          </button>
          <AdminNavButton service={{ ...card.service, admin_url: card.admin_url, admin_enabled: card.admin_enabled }} size="xs" />
        </div>
      </div>

      <DataNoteBanner status={card.data_status} note={card.data_note} />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <KpiCard label="Lượt xem" value={num(card.totals.views)} hint={`${num(card.totals.real_events)} sự kiện thật`} />
        <KpiCard label="Click CTA" value={num(card.totals.cta_clicks)} />
        <KpiCard label="Dùng tiện ích" value={num(card.totals.utility_uses)} />
        <KpiCard label="Affiliate click" value={num(card.totals.affiliate_clicks)} hint={`${card.affiliate.links} link`} />
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Kênh traffic</p>
          {channels.length === 0 ? (
            <p className="text-xs text-slate-500">Chưa có dữ liệu kênh.</p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {channels.map((row, index) => (
                <span key={index} className="rounded-lg border border-slate-800 px-2 py-1 text-[11px] text-slate-300">
                  <b className="text-white">{text(row.channel)}</b> · {num(row.views)} xem · {num(row.actions)} tương tác
                </span>
              ))}
            </div>
          )}
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Affiliate & kế hoạch
          </p>
          <p className="text-xs text-slate-300">
            {card.affiliate.products} sản phẩm · {card.affiliate.links} link ·{' '}
            {num(card.affiliate.total_clicks)} lượt bấm
          </p>
          <p className="mt-0.5 text-[11px] text-slate-400">
            Doanh thu có bằng chứng:{' '}
            {card.affiliate.recorded_revenue_total !== null && card.affiliate.recorded_revenue_total !== undefined
              ? `${num(card.affiliate.recorded_revenue_total).toLocaleString('vi-VN')} ₫`
              : 'chưa ghi nhận'}
          </p>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Kế hoạch 14 ngày: {num(plan.published)}/{num(plan.total)} đã đăng · {num(plan.with_decision)} quyết định
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => onOpenDashboard()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-700"
        >
          <BarChart3 className="h-3.5 w-3.5" /> Mở dashboard {serviceLabel(card.key)}
        </button>
        <div className="flex items-center gap-2 text-[11px] text-slate-400">
          <HealthBadge status={card.health?.status} />
          <button type="button" onClick={() => onProbe()} className="underline hover:text-white">
            Kiểm tra sức khỏe
          </button>
        </div>
      </div>
    </div>
  );
}

export default function ServiceCmsPage({ serviceKey, onNotify, onSelectTab }: Props) {
  const [days, setDays] = useState(14);
  const [loading, setLoading] = useState(true);
  const [probing, setProbing] = useState(false);
  const [overview, setOverview] = useState<ServiceOverview | null>(null);
  const [dashboard, setDashboard] = useState<ServiceDashboard | null>(null);
  const [configKey, setConfigKey] = useState<string | null>(null);

  const load = useCallback(
    async (probe = false, silent = false) => {
      if (!silent) setLoading(true);
      try {
        if (serviceKey) {
          const data = await getServiceDashboard(serviceKey, { days, probe });
          setDashboard(data);
        } else {
          const data = await getServiceOverview({ days, probe });
          setOverview(data);
        }
      } catch (error: any) {
        onNotify(error.message || 'Không tải được dashboard dịch vụ.', 'error');
      } finally {
        setLoading(false);
        setProbing(false);
      }
    },
    [days, onNotify, serviceKey],
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const services: ServiceConfig[] = useMemo(() => {
    if (overview) {
      return overview.services.map(card => ({
        ...card.service,
        admin_url: card.admin_url,
        admin_enabled: card.admin_enabled,
      }));
    }
    return dashboard ? [dashboard.service] : [];
  }, [dashboard, overview]);

  const handleProbeService = async (key: string) => {
    setProbing(true);
    try {
      if (serviceKey) {
        const health = await getServiceHealthOne(key, true);
        setDashboard(prev => (prev ? { ...prev, health } : prev));
      } else {
        await load(true, true);
      }
    } catch (error: any) {
      onNotify(error.message || 'Không kiểm tra được sức khỏe dịch vụ.', 'error');
      setProbing(false);
    }
  };

  const handleSavedConfig = (updated: ServiceConfig) => {
    setConfigKey(null);
    setOverview(prev =>
      prev
        ? {
            ...prev,
            services: prev.services.map(card =>
              card.key === updated.key
                ? {
                    ...card,
                    name: updated.name,
                    domain: updated.domain,
                    status: updated.status,
                    kind: updated.kind,
                    admin_url: updated.admin_url,
                    admin_enabled: updated.admin_enabled,
                    service: { ...card.service, ...updated },
                  }
                : card,
            ),
          }
        : prev,
    );
    setDashboard(prev =>
      prev && prev.service.key === updated.key ? { ...prev, service: { ...prev.service, ...updated } } : prev,
    );
    void load(false, true);
  };

  const periodControl = (
    <div className="flex flex-wrap items-center gap-1.5">
      {PERIOD_OPTIONS.map(option => (
        <button
          key={option}
          type="button"
          onClick={() => setDays(option)}
          className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold ${
            days === option
              ? 'border-rose-500/50 bg-rose-500/10 text-rose-300'
              : 'border-slate-800 text-slate-400 hover:text-white'
          }`}
        >
          {option} ngày
        </button>
      ))}
      <button
        type="button"
        onClick={() => void load(false, true)}
        className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1.5 text-[11px] font-semibold text-slate-300 hover:text-white"
      >
        <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} /> Tải lại
      </button>
    </div>
  );

  if (serviceKey) {
    const activeConfig = services.find(item => item.key === dashboard?.service.key);
    return (
      <div className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <button
              type="button"
              onClick={() => onSelectTab?.('dashboard')}
              className="text-[11px] font-semibold text-slate-400 hover:text-white"
            >
              ← Tổng quan dịch vụ
            </button>
            <h2 className="flex flex-wrap items-center gap-2 text-lg font-bold text-white">
              {dashboard?.service.name || serviceLabel(serviceKey)}
              {dashboard && <StatusBadge status={dashboard.data_status} />}
              {dashboard?.service.domain ? (
                <span className="inline-flex items-center gap-1 text-xs font-normal text-slate-500">
                  <Globe className="h-3 w-3" /> {dashboard.service.domain}
                </span>
              ) : null}
            </h2>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {periodControl}
            {dashboard && (
              <>
                <button
                  type="button"
                  onClick={() => setConfigKey(configKey === dashboard.service.key ? null : dashboard.service.key)}
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
                >
                  <SettingsIcon className="h-3.5 w-3.5" /> Cấu hình
                </button>
                <AdminNavButton service={dashboard.service} />
              </>
            )}
          </div>
        </div>

        {configKey && activeConfig && (
          <ServiceConfigForm
            service={activeConfig}
            onNotify={onNotify}
            onSaved={handleSavedConfig}
            onClose={() => setConfigKey(null)}
          />
        )}

        {loading && !dashboard ? (
          <p className="py-12 text-center text-sm text-slate-400">Đang tải dashboard dịch vụ…</p>
        ) : dashboard ? (
          <>
            <DataNoteBanner status={dashboard.data_status} note={dashboard.data_note} />
            <div className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
              Kỳ báo cáo: {text(dashboard.period.from)} → {text(dashboard.period.to)} · Dữ liệu mẫu tách riêng:{' '}
              <b className="text-slate-300">{num(dashboard.totals.sample_events)} sự kiện mẫu</b> · Không thu thập
              thông tin cá nhân vượt mức.
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
              <KpiCard label="Lượt xem" value={num(dashboard.totals.views)} accent="text-rose-300" />
              <KpiCard label="Tương tác" value={num(dashboard.totals.actions)} />
              <KpiCard label="Click CTA" value={num(dashboard.totals.cta_clicks)} />
              <KpiCard label="Dùng tiện ích" value={num(dashboard.totals.utility_uses)} />
              <KpiCard label="Affiliate click" value={num(dashboard.totals.affiliate_clicks)} />
              <KpiCard label="Lead" value={num(dashboard.totals.leads)} />
              <KpiCard label="Liên hệ" value={num(dashboard.totals.contacts)} />
              <KpiCard
                label="Sự kiện thật"
                value={num(dashboard.totals.real_events)}
                hint={`${num(dashboard.totals.sample_events)} mẫu`}
              />
            </div>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <BarList
                title="Traffic theo kênh"
                rows={dashboard.by_channel}
                labelKey="channel"
                items={[
                  { key: 'views', label: 'xem' },
                  { key: 'actions', label: 'tương tác' },
                ]}
              />
              <BarList
                title="Nội dung hiệu quả (theo content)"
                rows={dashboard.top_content.slice(0, 8)}
                labelKey="content_id"
                items={[
                  { key: 'views', label: 'xem' },
                  { key: 'cta_clicks', label: 'CTA' },
                ]}
              />
              <BarList
                title="Tiện ích được dùng"
                rows={dashboard.top_utilities.slice(0, 8)}
                labelKey="tool_key"
                items={[
                  { key: 'utility_uses', label: 'dùng' },
                  { key: 'views', label: 'xem' },
                ]}
              />
              <BarList
                title="CTA được bấm"
                rows={dashboard.top_cta.slice(0, 8)}
                labelKey="cta"
                items={[{ key: 'cta_clicks', label: 'bấm' }]}
              />
            </div>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <SimpleTable
                title="Trang đích / trang xem nhiều"
                rows={dashboard.top_pages.slice(0, 10)}
                columns={[
                  { key: 'page_path', label: 'Trang' },
                  { key: 'views', label: 'Lượt xem' },
                  { key: 'actions', label: 'Tương tác' },
                ]}
              />
              <SimpleTable
                title="Thiết bị"
                rows={dashboard.by_device}
                columns={[
                  { key: 'device', label: 'Thiết bị' },
                  { key: 'views', label: 'Lượt xem' },
                  { key: 'actions', label: 'Tương tác' },
                  {
                    key: 'data_status',
                    label: 'Loại dữ liệu',
                    render: row => <StatusBadge status={text(row.data_status)} />,
                  },
                ]}
              />
            </div>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-white">Affiliate của dịch vụ</h3>
                  <span className="text-[11px] text-slate-400">
                    {dashboard.affiliate.links.length} link · {num(dashboard.affiliate.total_clicks)} lượt bấm ·
                    doanh thu có bằng chứng:{' '}
                    {dashboard.affiliate.recorded_revenue_total !== null &&
                    dashboard.affiliate.recorded_revenue_total !== undefined
                      ? `${num(dashboard.affiliate.recorded_revenue_total).toLocaleString('vi-VN')} ₫`
                      : 'chưa ghi nhận'}
                  </span>
                </div>
                {dashboard.affiliate.links.length === 0 ? (
                  <p className="text-xs text-slate-500">Chưa có link affiliate cho dịch vụ này.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="min-w-full text-left text-xs">
                      <thead className="text-[11px] uppercase text-slate-500">
                        <tr>
                          <th className="px-2 py-1.5">Link / vị trí</th>
                          <th className="px-2 py-1.5">Sản phẩm</th>
                          <th className="px-2 py-1.5">Lượt bấm</th>
                          <th className="px-2 py-1.5">Doanh thu</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70 text-slate-300">
                        {dashboard.affiliate.links.map(link => (
                          <tr key={link.link_id}>
                            <td className="px-2 py-1.5">
                              <div className="font-semibold text-white">{link.slug}</div>
                              <div className="text-[11px] text-slate-500">
                                {link.position || 'chưa đặt vị trí'}
                                {link.commission_note ? ` · ${link.commission_note}` : ''}
                              </div>
                            </td>
                            <td className="px-2 py-1.5">
                              {link.product_name || '—'}
                              {link.provider ? ` · ${link.provider}` : ''}
                            </td>
                            <td className="px-2 py-1.5">
                              {num(link.clicks)} <span className="text-slate-500">({num(link.real_clicks)} thật)</span>
                            </td>
                            <td className="px-2 py-1.5">
                              {link.revenue_recorded !== null && link.revenue_recorded !== undefined ? (
                                <span className="text-emerald-300">
                                  {num(link.revenue_recorded).toLocaleString('vi-VN')} ₫ (có bằng chứng)
                                </span>
                              ) : (
                                <span className="text-slate-500">chưa ghi nhận</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <p className="mt-2 text-[11px] text-slate-500">
                  {dashboard.affiliate.revenue_note || 'Chỉ hiển thị doanh thu khi có bằng chứng thực tế.'}
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => onSelectTab?.('affiliate')}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-300 hover:text-white"
                  >
                    Quản lý affiliate
                  </button>
                  <button
                    type="button"
                    onClick={() => onSelectTab?.('service-reports')}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-300 hover:text-white"
                  >
                    Báo cáo theo chiều sâu
                  </button>
                  <button
                    type="button"
                    onClick={() => onSelectTab?.('content-plan')}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-300 hover:text-white"
                  >
                    Kế hoạch 14 ngày
                  </button>
                </div>
              </div>

              <div className="space-y-3">
                <HealthPanel
                  serviceKey={dashboard.service.key}
                  health={dashboard.health}
                  onProbe={() => void handleProbeService(dashboard.service.key)}
                  probing={probing}
                />
                <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
                  <h3 className="mb-1.5 flex items-center gap-1.5 text-sm font-bold text-white">
                    <CalendarCheck className="h-4 w-4 text-rose-400" /> Kế hoạch nội dung 14 ngày
                  </h3>
                  {(() => {
                    const plan = dashboard.content_plan_summary || {};
                    return (
                      <div className="space-y-1 text-xs text-slate-300">
                        <p>
                          Bắt đầu {text(plan.start_date) || '—'} · Đánh giá {text(plan.review_date) || '—'}
                        </p>
                        <p>
                          Tổng {num(plan.total)} mục · Đã đăng {num(plan.published)} · Đã có quyết định{' '}
                          {num(plan.with_decision)}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          Quyết định giữ/sửa/dừng dựa trên traffic, click, affiliate, lead/đơn thật sau 14 ngày.
                        </p>
                      </div>
                    );
                  })()}
                </div>
              </div>
            </div>
          </>
        ) : (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
            Không tải được dashboard dịch vụ {serviceLabel(serviceKey)}.
          </div>
        )}
      </div>
    );
  }

  const cmsHealth = overview?.health?.cms || {};
  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Activity className="h-5 w-5 text-rose-400" /> Tổng quan CMS dịch vụ
          </h2>
          <p className="text-xs text-slate-400">
            BĐS là mũi nhọn; V-Arena, Nông Sản Xanh, IQ Kids là dịch vụ vệ tinh. CMS chung không chứa mục lead/tin đăng.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {periodControl}
          <button
            type="button"
            onClick={() => void load(true, true)}
            disabled={probing}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white disabled:opacity-60"
          >
            <ShieldCheck className="h-3.5 w-3.5" /> Kiểm tra sức khỏe tất cả
          </button>
        </div>
      </div>

      {loading && !overview ? (
        <p className="py-12 text-center text-sm text-slate-400">Đang tải tổng quan dịch vụ…</p>
      ) : overview ? (
        <>
          <DataNoteBanner status={overview.data_status} note={overview.data_note} />
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
            <KpiCard label="Tổng lượt xem" value={num(overview.totals.views)} accent="text-rose-300" />
            <KpiCard label="Tương tác" value={num(overview.totals.actions)} />
            <KpiCard label="Click CTA" value={num(overview.totals.cta_clicks)} />
            <KpiCard label="Dùng tiện ích" value={num(overview.totals.utility_uses)} />
            <KpiCard label="Affiliate click" value={num(overview.totals.affiliate_clicks)} />
            <KpiCard label="Lead" value={num(overview.totals.leads)} />
            <KpiCard
              label="Sự kiện thật"
              value={num(overview.totals.real_events)}
              hint={`${num(overview.totals.sample_events)} mẫu`}
            />
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 px-3 py-2">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              <span className="font-semibold text-white">CMS:</span>
              <HealthBadge status={text(cmsHealth.status)} />
              <span>DB: {text(cmsHealth.db) || '—'}</span>
              {cmsHealth.disk && typeof cmsHealth.disk === 'object' && (
                <span>
                  Ổ đĩa trống {num((cmsHealth.disk as Record<string, unknown>).free_gb)} GB (
                  {num((cmsHealth.disk as Record<string, unknown>).free_percent)}%)
                </span>
              )}
              {cmsHealth.cpu_count !== undefined && <span>CPU {num(cmsHealth.cpu_count)} nhân</span>}
              {Array.isArray(cmsHealth.load_avg) && cmsHealth.load_avg.length > 0 && (
                <span>Load {cmsHealth.load_avg.map(v => num(v)).join(' / ')}</span>
              )}
              {cmsHealth.memory && typeof cmsHealth.memory === 'object' && (
                <span>
                  RAM dùng{' '}
                  {num((cmsHealth.memory as Record<string, unknown>).rss_mb ?? (cmsHealth.memory as Record<string, unknown>).used_mb)}{' '}
                  MB
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {overview.services.map(card => (
              <div key={card.key} className="space-y-2">
                <ServiceCard
                  card={card}
                  onOpenDashboard={() => onSelectTab?.(`service-${card.key}`)}
                  onEditConfig={() => setConfigKey(configKey === card.key ? null : card.key)}
                  onProbe={() => void handleProbeService(card.key)}
                />
                {configKey === card.key && (() => {
                  const service = services.find(item => item.key === card.key);
                  return service ? (
                    <ServiceConfigForm
                      service={service}
                      onNotify={onNotify}
                      onSaved={handleSavedConfig}
                      onClose={() => setConfigKey(null)}
                    />
                  ) : null;
                })()}
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <BarList
              title="Traffic theo kênh (tất cả dịch vụ)"
              rows={overview.by_channel.slice(0, 8)}
              labelKey="channel"
              items={[
                { key: 'views', label: 'xem' },
                { key: 'actions', label: 'tương tác' },
              ]}
            />
            <SimpleTable
              title="Theo dịch vụ"
              rows={overview.by_service}
              columns={[
                { key: 'service_key', label: 'Dịch vụ', render: row => serviceLabel(text(row.service_key)) },
                { key: 'views', label: 'Lượt xem' },
                { key: 'actions', label: 'Tương tác' },
                { key: 'cta_clicks', label: 'CTA' },
                {
                  key: 'data_status',
                  label: 'Loại dữ liệu',
                  render: row => <StatusBadge status={text(row.data_status)} />,
                },
              ]}
            />
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onSelectTab?.('service-reports')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
            >
              <TrendingUp className="h-3.5 w-3.5" /> Báo cáo dịch vụ
            </button>
            <button
              type="button"
              onClick={() => onSelectTab?.('content-plan')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
            >
              <CalendarCheck className="h-3.5 w-3.5" /> Kế hoạch 14 ngày
            </button>
            <button
              type="button"
              onClick={() => onSelectTab?.('satellite-articles')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
            >
              <Globe className="h-3.5 w-3.5" /> Bài vệ tinh
            </button>
            <button
              type="button"
              onClick={() => onSelectTab?.('affiliate')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
            >
              <ExternalLink className="h-3.5 w-3.5" /> Affiliate
            </button>
          </div>
        </>
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
          Không tải được tổng quan dịch vụ.
        </div>
      )}
    </div>
  );
}

export { SERVICE_KEYS };
