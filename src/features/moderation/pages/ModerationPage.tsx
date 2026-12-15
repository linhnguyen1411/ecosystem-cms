import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  Home,
  RefreshCw,
  Save,
  Send,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import {
  approveProperty,
  getModerationPolicy,
  getModerationQueue,
  listReports,
  rejectProperty,
  submitPropertyForModeration,
  updateModerationPolicy,
  updateReportStatus,
  type ModerationPolicy,
  type ModerationQueue,
  type ModerationQueueItem,
  type ModerationReason,
  type ModerationReport,
} from '../services/moderationApi';
import { formatArea } from '../../../utils/propertyDisplay';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
  onChanged?: () => void;
  canEditPolicy?: boolean;
};

const POLICY_ROLE_OPTIONS = [
  { key: 'super_admin', label: 'Quản trị hệ thống (Super Admin)' },
  { key: 'team_lead', label: 'Trưởng nhóm (Team Lead)' },
  { key: 'member', label: 'Thành viên (Member)' },
  { key: 'pending_member', label: 'Thành viên chờ duyệt' },
  { key: 'independent', label: 'Tài khoản độc lập' },
];

const POLICY_TIER_OPTIONS = [
  { key: 'legendary', label: 'Administrator (legendary)' },
  { key: 'diamond', label: 'Kim cương (diamond)' },
  { key: 'gold', label: 'Vàng (gold)' },
  { key: 'silver', label: 'Bạc (silver)' },
  { key: 'bronze', label: 'Đồng (bronze)' },
  { key: 'normal', label: 'Thường (normal)' },
];

const REASON_META: Record<ModerationReason, { label: string; className: string }> = {
  pending: { label: 'Chờ duyệt', className: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300' },
  reported: { label: 'Có báo cáo', className: 'border-rose-500/30 bg-rose-500/10 text-rose-300' },
  spam_suspect: { label: 'Nghi spam', className: 'border-rose-500/30 bg-rose-500/10 text-rose-300' },
  expired: { label: 'Hết hạn', className: 'border-amber-500/30 bg-amber-500/10 text-amber-300' },
  stale_price: { label: 'Giá cũ', className: 'border-amber-500/30 bg-amber-500/10 text-amber-300' },
  missing_images: { label: 'Thiếu ảnh', className: 'border-slate-700 bg-slate-900 text-slate-300' },
};

const PROPERTY_STATUS_LABELS: Record<string, string> = {
  draft: 'Nháp',
  pending: 'Chờ duyệt',
  available: 'Đang hiển thị',
  hidden: 'Đang ẩn',
  rejected: 'Bị từ chối',
  sold: 'Đã bán',
  deposited: 'Đã đặt cọc',
  expired: 'Hết hạn',
};

const REPORT_STATUS_LABELS: Record<string, string> = {
  open: 'Mới',
  resolved: 'Đã xử lý',
  dismissed: 'Bỏ qua',
};

const REPORT_STATUS_STYLES: Record<string, string> = {
  open: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  resolved: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  dismissed: 'border-slate-700 bg-slate-900 text-slate-400',
};

function formatDateTime(iso?: string | null): string {
  if (!iso) return '--';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('vi-VN', { hour12: false });
}

function formatPrice(price?: number): string {
  if (price === undefined || price === null) return '--';
  return `${Number(price).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} tỷ`;
}

export default function ModerationPage({ onNotify, onChanged, canEditPolicy = false }: Props) {
  const [tab, setTab] = useState<'queue' | 'reports' | 'policy'>('queue');
  const [queue, setQueue] = useState<ModerationQueue | null>(null);
  const [loadingQueue, setLoadingQueue] = useState(true);
  const [staleDays, setStaleDays] = useState('30');
  const [reasonFilter, setReasonFilter] = useState<'all' | ModerationReason>('all');
  const [expiresInDays, setExpiresInDays] = useState('30');
  const [actionKey, setActionKey] = useState<string | null>(null);
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('');

  const [reports, setReports] = useState<ModerationReport[]>([]);
  const [reportsStatus, setReportsStatus] = useState('all');
  const [loadingReports, setLoadingReports] = useState(false);

  const [policy, setPolicy] = useState<ModerationPolicy | null>(null);
  const [loadingPolicy, setLoadingPolicy] = useState(false);
  const [savingPolicy, setSavingPolicy] = useState(false);

  const loadQueue = useCallback(
    async (silent = false) => {
      if (!silent) setLoadingQueue(true);
      try {
        const data = await getModerationQueue({ stale_days: Number(staleDays) || 30, limit: 200 });
        setQueue(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được hàng đợi kiểm duyệt.', 'error');
      } finally {
        setLoadingQueue(false);
      }
    },
    [staleDays, onNotify],
  );

  const loadReports = useCallback(
    async (silent = false) => {
      if (!silent) setLoadingReports(true);
      try {
        const data = await listReports(reportsStatus);
        setReports(Array.isArray(data) ? data : []);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được danh sách báo cáo.', 'error');
      } finally {
        setLoadingReports(false);
      }
    },
    [reportsStatus, onNotify],
  );

  const loadPolicy = useCallback(
    async (silent = false) => {
      if (!silent) setLoadingPolicy(true);
      try {
        setPolicy(await getModerationPolicy());
      } catch (error: any) {
        onNotify(error.message || 'Không tải được chính sách duyệt.', 'error');
      } finally {
        setLoadingPolicy(false);
      }
    },
    [onNotify],
  );

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    if (tab === 'reports') void loadReports(reports.length > 0);
    if (tab === 'policy') void loadPolicy();
  }, [tab, loadReports, loadPolicy]);

  const togglePolicyValue = (key: 'require_roles' | 'exempt_tiers', value: string) => {
    setPolicy(prev => {
      if (!prev) return prev;
      const current = prev[key] || [];
      return {
        ...prev,
        [key]: current.includes(value)
          ? current.filter(item => item !== value)
          : [...current, value],
      };
    });
  };

  const handleSavePolicy = async () => {
    if (!policy) return;
    setSavingPolicy(true);
    try {
      const updated = await updateModerationPolicy(policy);
      setPolicy(updated);
      onNotify('Đã lưu chính sách duyệt tin.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được chính sách duyệt.', 'error');
    } finally {
      setSavingPolicy(false);
    }
  };

  const items = useMemo(() => {
    const list = queue?.items || [];
    if (reasonFilter === 'all') return list;
    return list.filter(item => item.queue_reasons.includes(reasonFilter));
  }, [queue, reasonFilter]);

  const counts = queue?.counts;

  const handleApprove = async (item: ModerationQueueItem) => {
    setActionKey(`${item.id}:approve`);
    try {
      await approveProperty(item.id, { expires_in_days: Number(expiresInDays) || 30 });
      onNotify(`Đã duyệt tin "${item.title}".`, 'success');
      setRejectingId(null);
      await loadQueue(true);
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không duyệt được tin.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const handleReject = async (item: ModerationQueueItem) => {
    const reason = rejectReason.trim();
    if (!reason) {
      onNotify('Vui lòng nhập lý do từ chối.', 'error');
      return;
    }
    setActionKey(`${item.id}:reject`);
    try {
      await rejectProperty(item.id, reason);
      onNotify(`Đã từ chối tin "${item.title}".`, 'success');
      setRejectingId(null);
      setRejectReason('');
      await loadQueue(true);
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không từ chối được tin.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const handleSubmit = async (item: ModerationQueueItem) => {
    setActionKey(`${item.id}:submit`);
    try {
      await submitPropertyForModeration(item.id);
      onNotify(`Đã gửi duyệt lại tin "${item.title}".`, 'success');
      await loadQueue(true);
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không gửi duyệt được tin.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const handleReportStatus = async (report: ModerationReport, status: 'open' | 'resolved' | 'dismissed') => {
    setActionKey(`${report.id}:${status}`);
    try {
      await updateReportStatus(report.id, status);
      onNotify(`Đã cập nhật báo cáo: ${REPORT_STATUS_LABELS[status]}.`, 'success');
      await loadReports(true);
      await loadQueue(true);
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không cập nhật được báo cáo.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold text-white">
              <ClipboardCheck className="h-5 w-5 text-rose-400" />
              Kiểm duyệt tin đăng
            </h2>
            <p className="text-xs text-slate-400">
              Hàng đợi duyệt tin, tin có báo cáo, tin hết hạn / giá cũ / thiếu ảnh và xử lý báo cáo người dùng.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={staleDays}
              onChange={event => setStaleDays(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
              title="Ngưỡng cảnh báo giá cũ"
            >
              <option value="7">Giá cũ &gt; 7 ngày</option>
              <option value="15">Giá cũ &gt; 15 ngày</option>
              <option value="30">Giá cũ &gt; 30 ngày</option>
              <option value="60">Giá cũ &gt; 60 ngày</option>
            </select>
            <select
              value={expiresInDays}
              onChange={event => setExpiresInDays(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
              title="Hạn hiển thị khi duyệt"
            >
              <option value="15">Duyệt hạn 15 ngày</option>
              <option value="30">Duyệt hạn 30 ngày</option>
              <option value="60">Duyệt hạn 60 ngày</option>
              <option value="90">Duyệt hạn 90 ngày</option>
            </select>
            <button
              type="button"
              onClick={() =>
                tab === 'queue' ? loadQueue() : tab === 'reports' ? loadReports() : loadPolicy()
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingQueue || loadingReports || loadingPolicy ? 'animate-spin' : ''}`} />
              Tải lại
            </button>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setTab('queue')}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'queue'
                ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                : 'border border-slate-800 text-slate-400 hover:text-white'
            }`}
          >
            Hàng đợi kiểm duyệt ({queue?.items?.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setTab('reports')}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'reports'
                ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                : 'border border-slate-800 text-slate-400 hover:text-white'
            }`}
          >
            Báo cáo tin ({counts?.reported ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setTab('policy')}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'policy'
                ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                : 'border border-slate-800 text-slate-400 hover:text-white'
            }`}
          >
            Chính sách duyệt
          </button>
        </div>
      </div>

      {tab === 'queue' && (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            <button
              type="button"
              onClick={() => setReasonFilter('all')}
              className={`rounded-xl border p-3 text-left transition-colors ${
                reasonFilter === 'all'
                  ? 'border-rose-500/50 bg-rose-500/10'
                  : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
              }`}
            >
              <p className="text-[10px] uppercase tracking-wide text-slate-500">Tất cả</p>
              <p className="mt-1 text-lg font-bold text-white">{queue?.items?.length ?? 0}</p>
            </button>
            {(Object.keys(REASON_META) as ModerationReason[]).map(reason => (
              <button
                key={reason}
                type="button"
                onClick={() => setReasonFilter(reason)}
                className={`rounded-xl border p-3 text-left transition-colors ${
                  reasonFilter === reason
                    ? 'border-rose-500/50 bg-rose-500/10'
                    : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <p className="text-[10px] uppercase tracking-wide text-slate-500">{REASON_META[reason].label}</p>
                <p className="mt-1 text-lg font-bold text-white">{counts?.[reason] ?? 0}</p>
              </button>
            ))}
          </div>

          {loadingQueue && !queue ? (
            <div className="flex flex-col items-center justify-center py-16 space-y-3">
              <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
              <p className="text-sm text-slate-400">Đang tải hàng đợi…</p>
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Không có tin nào cần kiểm duyệt.
            </div>
          ) : (
            <div className="space-y-2.5">
              {items.map(item => {
                const statusLabel = PROPERTY_STATUS_LABELS[item.status || ''] || item.status || '--';
                const image = item.cover_image || item.images || item.gallery_images?.[0] || '';
                const busyApprove = actionKey === `${item.id}:approve`;
                const busyReject = actionKey === `${item.id}:reject`;
                const busySubmit = actionKey === `${item.id}:submit`;
                return (
                  <div key={item.id} className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                    <div className="flex flex-wrap items-start gap-3">
                      <div className="h-20 w-28 shrink-0 overflow-hidden rounded-xl border border-slate-800 bg-slate-950">
                        {image ? (
                          <img src={image} alt={item.title} className="h-full w-full object-cover" loading="lazy" />
                        ) : (
                          <div className="flex h-full w-full items-center justify-center text-slate-700">
                            <Home className="h-6 w-6" />
                          </div>
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-bold text-white">{item.title}</h3>
                          <span className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300">
                            {statusLabel}
                          </span>
                          {(item.queue_reasons || []).map(reason => (
                            <span
                              key={reason}
                              className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                                REASON_META[reason]?.className || 'border-slate-700 bg-slate-900 text-slate-300'
                              }`}
                            >
                              {REASON_META[reason]?.label || reason}
                            </span>
                          ))}
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                          {formatPrice(item.price)} · {formatArea(item.area) || '--'} · {item.type || item.property_type || '--'}
                          {item.location ? ` · ${item.location}` : ''}
                        </p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          Cập nhật: {formatDateTime(item.updated_at)} · Tạo: {formatDateTime(item.created_at)}
                          {item.expires_at ? ` · Hết hạn: ${formatDateTime(item.expires_at)}` : ''} ·{' '}
                          {item.public_view_count ?? 0} lượt xem
                        </p>
                        {(item.spam_flags || []).length > 0 && (
                          <p className="mt-1 flex items-center gap-1 text-[11px] text-rose-300">
                            <ShieldAlert className="h-3.5 w-3.5" />
                            Cờ spam: {(item.spam_flags || []).join(', ')}
                          </p>
                        )}
                        {(item.open_reports || []).length > 0 && (
                          <div className="mt-2 space-y-1 rounded-lg border border-rose-500/20 bg-rose-500/5 px-2.5 py-1.5">
                            {(item.open_reports || []).map(report => (
                              <p key={report.id} className="flex items-start gap-1.5 text-[11px] text-rose-200">
                                <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                                <span>
                                  {report.reason} <span className="text-rose-300/70">· {formatDateTime(report.created_at)}</span>
                                </span>
                              </p>
                            ))}
                          </div>
                        )}
                        {item.slug && (
                          <a
                            href={`/${item.slug}`}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-rose-400 hover:text-rose-300"
                          >
                            Xem tin công khai
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={busyApprove}
                        onClick={() => handleApprove(item)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {busyApprove ? 'Đang duyệt…' : 'Duyệt tin'}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setRejectingId(rejectingId === item.id ? null : item.id);
                          setRejectReason('');
                        }}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:border-rose-500/50 hover:text-rose-300"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Từ chối
                      </button>
                      {(item.status === 'draft' || item.status === 'rejected' || item.status === 'hidden') && (
                        <button
                          type="button"
                          disabled={busySubmit}
                          onClick={() => handleSubmit(item)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:border-indigo-500/50 hover:text-indigo-300 disabled:opacity-50"
                        >
                          <Send className="h-3.5 w-3.5" />
                          {busySubmit ? 'Đang gửi…' : 'Gửi duyệt lại'}
                        </button>
                      )}
                    </div>

                    {rejectingId === item.id && (
                      <div className="mt-2.5 flex flex-col gap-2 rounded-xl border border-rose-500/25 bg-rose-500/5 p-3 sm:flex-row">
                        <input
                          value={rejectReason}
                          onChange={event => setRejectReason(event.target.value)}
                          placeholder="Nhập lý do từ chối tin…"
                          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                        />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={busyReject}
                            onClick={() => handleReject(item)}
                            className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                          >
                            {busyReject ? 'Đang gửi…' : 'Xác nhận từ chối'}
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setRejectingId(null);
                              setRejectReason('');
                            }}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
                          >
                            Huỷ
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}

      {tab === 'reports' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-900 bg-slate-900/40 p-3">
            <span className="text-xs font-semibold text-slate-300">Danh sách báo cáo tin</span>
            <select
              value={reportsStatus}
              onChange={event => setReportsStatus(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              <option value="all">Tất cả trạng thái</option>
              <option value="open">Mới</option>
              <option value="resolved">Đã xử lý</option>
              <option value="dismissed">Bỏ qua</option>
            </select>
          </div>

          {loadingReports && reports.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 space-y-3">
              <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
              <p className="text-sm text-slate-400">Đang tải báo cáo…</p>
            </div>
          ) : reports.length === 0 ? (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Chưa có báo cáo tin nào.
            </div>
          ) : (
            <div className="space-y-2.5">
              {reports.map(report => {
                const busyResolve = actionKey === `${report.id}:resolved`;
                const busyDismiss = actionKey === `${report.id}:dismissed`;
                const busyReopen = actionKey === `${report.id}:open`;
                return (
                  <div key={report.id} className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-bold text-white">
                            {report.property_title || `Tin ${report.property_id}`}
                          </h3>
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                              REPORT_STATUS_STYLES[report.status] || 'border-slate-700 bg-slate-900 text-slate-300'
                            }`}
                          >
                            {REPORT_STATUS_LABELS[report.status] || report.status}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-300">{report.reason}</p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          Báo cáo lúc {formatDateTime(report.created_at)}
                          {report.reporter_user_id ? ` · Người báo cáo: ${report.reporter_user_id}` : ''}
                        </p>
                        {report.property_slug && (
                          <a
                            href={`/${report.property_slug}`}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-rose-400 hover:text-rose-300"
                          >
                            Xem tin công khai
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {report.status !== 'resolved' && (
                          <button
                            type="button"
                            disabled={busyResolve}
                            onClick={() => handleReportStatus(report, 'resolved')}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {busyResolve ? 'Đang lưu…' : 'Đã xử lý'}
                          </button>
                        )}
                        {report.status !== 'dismissed' && (
                          <button
                            type="button"
                            disabled={busyDismiss}
                            onClick={() => handleReportStatus(report, 'dismissed')}
                            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:border-rose-500/50 hover:text-rose-300 disabled:opacity-50"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                            {busyDismiss ? 'Đang lưu…' : 'Bỏ qua'}
                          </button>
                        )}
                        {report.status !== 'open' && (
                          <button
                            type="button"
                            disabled={busyReopen}
                            onClick={() => handleReportStatus(report, 'open')}
                            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white disabled:opacity-50"
                          >
                            {busyReopen ? 'Đang lưu…' : 'Mở lại'}
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {tab === 'policy' && (
        <div className="space-y-3">
          {loadingPolicy && !policy ? (
            <div className="flex flex-col items-center justify-center py-16 space-y-3">
              <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
              <p className="text-sm text-slate-400">Đang tải chính sách duyệt…</p>
            </div>
          ) : policy ? (
            <>
              <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                <h3 className="flex items-center gap-2 text-sm font-bold text-white">
                  <ShieldCheck className="h-4 w-4 text-rose-400" />
                  Quy tắc duyệt tin đăng
                </h3>
                <p className="mt-1 text-xs text-slate-400">
                  Tài khoản thuộc vai trò được chọn bên dưới sẽ phải chờ duyệt khi đăng tin. Nếu cấp bậc agent
                  của tài khoản nằm trong danh sách miễn duyệt, tin sẽ được tự động duyệt ngay khi gửi.
                </p>
              </div>

              <div className="grid gap-3 lg:grid-cols-2">
                <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                  <h4 className="text-xs font-bold uppercase tracking-wide text-slate-300">
                    1. Vai trò cần duyệt tin
                  </h4>
                  <p className="mt-1 text-[11px] text-slate-500">
                    Chọn các loại tài khoản bắt buộc phải kiểm duyệt trước khi hiển thị.
                  </p>
                  <div className="mt-3 space-y-2">
                    {POLICY_ROLE_OPTIONS.map(option => (
                      <label
                        key={option.key}
                        className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs text-slate-200 hover:border-slate-700"
                      >
                        <input
                          type="checkbox"
                          disabled={!canEditPolicy}
                          checked={(policy.require_roles || []).includes(option.key)}
                          onChange={() => togglePolicyValue('require_roles', option.key)}
                          className="rounded border-slate-700 bg-slate-950"
                        />
                        <span>{option.label}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                  <h4 className="text-xs font-bold uppercase tracking-wide text-slate-300">
                    2. Cấp bậc được miễn duyệt
                  </h4>
                  <p className="mt-1 text-[11px] text-slate-500">
                    Chọn các cấp bậc agent được tự động duyệt (kể cả khi vai trò thuộc diện cần duyệt).
                  </p>
                  <div className="mt-3 space-y-2">
                    {POLICY_TIER_OPTIONS.map(option => (
                      <label
                        key={option.key}
                        className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs text-slate-200 hover:border-slate-700"
                      >
                        <input
                          type="checkbox"
                          disabled={!canEditPolicy}
                          checked={(policy.exempt_tiers || []).includes(option.key)}
                          onChange={() => togglePolicyValue('exempt_tiers', option.key)}
                          className="rounded border-slate-700 bg-slate-950"
                        />
                        <span>{option.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                <p className="text-[11px] text-slate-500">
                  {canEditPolicy
                    ? 'Thay đổi có hiệu lực ngay cho các tin gửi/đăng sau khi lưu.'
                    : 'Chỉ Super Admin mới được sửa chính sách duyệt tin.'}
                </p>
                <button
                  type="button"
                  disabled={!canEditPolicy || savingPolicy}
                  onClick={() => void handleSavePolicy()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  {savingPolicy ? 'Đang lưu…' : 'Lưu chính sách'}
                </button>
              </div>
            </>
          ) : (
            <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
              Không tải được chính sách duyệt.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
