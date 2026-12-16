import { useCallback, useEffect, useMemo, useState } from 'react';
import { CalendarCheck, RefreshCw, Save, X } from 'lucide-react';
import {
  getContentPlan,
  patchContentPlanItem,
  type ContentPlan,
  type ContentPlanItem,
} from '../services/serviceCmsApi';
import { KpiCard, SERVICE_ORDER, inputClass, serviceLabel, smallInputClass } from '../components/ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

const SERVICES = [
  { value: 'all', label: 'Tất cả dịch vụ' },
  ...SERVICE_ORDER.map(key => ({ value: key, label: serviceLabel(key) })),
];

const STATUSES = [
  { value: 'planned', label: 'Kế hoạch' },
  { value: 'draft', label: 'Nháp' },
  { value: 'published', label: 'Đã đăng' },
  { value: 'paused', label: 'Tạm dừng' },
];

const APPROVALS = [
  { value: 'pending', label: 'Chờ duyệt' },
  { value: 'approved', label: 'Đã duyệt chính xác từng chữ' },
  { value: 'rejected', label: 'Từ chối' },
];

const TYPES = [
  { value: 'article', label: 'Bài viết' },
  { value: 'utility', label: 'Tiện ích' },
  { value: 'tool', label: 'Công cụ' },
  { value: 'game', label: 'Game' },
  { value: 'product_page', label: 'Trang sản phẩm' },
  { value: 'waitlist', label: 'Danh sách chờ' },
];

const DECISIONS = [
  { value: 'pending', label: 'Chưa quyết định' },
  { value: 'keep', label: 'Giữ' },
  { value: 'fix', label: 'Sửa' },
  { value: 'stop', label: 'Dừng' },
];

const METRIC_FIELDS = [
  { key: 'views', label: 'Lượt xem' },
  { key: 'clicks', label: 'Click' },
  { key: 'utility_uses', label: 'Dùng tiện ích' },
  { key: 'affiliate_clicks', label: 'Click affiliate' },
] as const;

const METRIC_SOURCES = [
  { value: 'not_connected', label: 'Chưa nối dữ liệu' },
  { value: 'manual', label: 'Nhập tay có kiểm chứng' },
  { value: 'connected', label: 'Đã nối đo lường' },
];

function num(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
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

type Draft = {
  status: string;
  approval_status: string;
  distribution_source: string;
  metrics: Record<string, string>;
  metrics_source: string;
  decision: string;
  decision_note: string;
};

function draftFromItem(item: ContentPlanItem): Draft {
  const metrics: Record<string, string> = {};
  METRIC_FIELDS.forEach(field => {
    metrics[field.key] = String(item.metrics?.[field.key] ?? 0);
  });
  return {
    status: item.status || 'draft',
    approval_status: item.approval_status || 'pending',
    distribution_source: item.distribution_source || '',
    metrics,
    metrics_source: item.metrics_source || 'not_connected',
    decision: item.decision || 'pending',
    decision_note: item.decision_note || '',
  };
}

export default function ContentPlanPage({ onNotify }: { onNotify: Notify }) {
  const [plan, setPlan] = useState<ContentPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [serviceFilter, setServiceFilter] = useState('all');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getContentPlan();
        setPlan(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được kế hoạch nội dung 14 ngày.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [onNotify],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const items = useMemo(() => {
    if (!plan) return [];
    if (serviceFilter === 'all') return plan.items;
    return plan.items.filter(item => item.service_key === serviceFilter);
  }, [plan, serviceFilter]);

  const steps = useMemo(() => {
    const published = items.filter(item => item.status === 'published').length;
    const decided = items.filter(item => item.decision !== 'pending').length;
    const keep = items.filter(item => item.decision === 'keep').length;
    const fix = items.filter(item => item.decision === 'fix').length;
    const stop = items.filter(item => item.decision === 'stop').length;
    const notConnected = items.filter(item => (item.metrics_source || 'not_connected') === 'not_connected').length;
    const days = new Set(items.map(item => item.day));
    return { published, decided, keep, fix, stop, notConnected, days: days.size };
  }, [items]);

  const startEdit = (item: ContentPlanItem) => {
    setEditingId(item.id);
    setDraft(draftFromItem(item));
  };

  const cancelEdit = () => {
    setEditingId(null);
    setDraft(null);
  };

  const saveItem = async (item: ContentPlanItem) => {
    if (!draft) return;
    setSaving(true);
    try {
      const metrics: Record<string, number> = {};
      const isConnected = draft.metrics_source !== 'not_connected';
      for (const field of METRIC_FIELDS) {
        if (!isConnected) {
          metrics[field.key] = 0;
          continue;
        }
        const value = Number(draft.metrics[field.key] ?? 0);
        if (!Number.isFinite(value) || value < 0) {
          onNotify(`Chỉ số ${field.label} phải là số nguyên không âm.`, 'error');
          setSaving(false);
          return;
        }
        metrics[field.key] = Math.trunc(value);
      }
      const updated = await patchContentPlanItem(item.id, {
        status: draft.status,
        approval_status: draft.approval_status,
        distribution_source: draft.distribution_source,
        metrics,
        metrics_source: draft.metrics_source || 'not_connected',
        decision: draft.decision,
        decision_note: draft.decision_note,
      });
      setPlan(updated);
      cancelEdit();
      onNotify('Đã lưu cập nhật mục kế hoạch nội dung.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được mục kế hoạch nội dung.', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <CalendarCheck className="h-5 w-5 shrink-0 text-rose-400" /> Kế hoạch nội dung 14 ngày
          </h2>
          <p className="text-xs text-slate-400">
            Kế hoạch dạng nháp/chờ duyệt chính xác từng chữ; chỉ đánh dấu đã đăng sau khi duyệt. Chỉ số theo dõi: lượt
            xem, click, dùng tiện ích, click affiliate và chất lượng truy cập. Chỉ gắn liên kết BĐS khi thực sự liên quan.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={serviceFilter}
            onChange={e => setServiceFilter(e.target.value)}
            className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white"
          >
            {SERVICES.map(item => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => void load(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Tải lại
          </button>
        </div>
      </div>

      {loading && !plan ? (
        <p className="py-12 text-center text-sm text-slate-400">Đang tải kế hoạch 14 ngày…</p>
      ) : plan ? (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
            <KpiCard label="Bắt đầu" value={<span className="text-base">{plan.start_date}</span>} />
            <KpiCard label="Ngày đánh giá" value={<span className="text-base">{plan.review_date}</span>} hint={`Sau ${plan.total_days} ngày`} />
            <KpiCard label="Mục trong kế hoạch" value={items.length} hint={`${steps.days} ngày có nội dung`} />
            <KpiCard label="Chưa nối số liệu" value={steps.notConnected} accent="text-amber-300" />
            <KpiCard label="Đã đăng" value={steps.published} accent="text-emerald-300" />
            <KpiCard label="Giữ / Sửa / Dừng" value={`${steps.keep} / ${steps.fix} / ${steps.stop}`} />
            <KpiCard label="Đã quyết định" value={steps.decided} hint="Dựa trên số liệu thật" />
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
            Quy tắc quyết định: {plan.decision_rule} · Nguồn kế hoạch: {plan.source === 'stored' ? 'đã lưu' : 'mặc định'} ·
            Cập nhật: {formatTime(plan.updated_at)}
          </div>

          <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
            <h3 className="mb-2 text-sm font-bold text-white">Lịch nội dung ({items.length} mục)</h3>
            {items.length === 0 ? (
              <p className="text-xs text-slate-500">Không có mục nào cho dịch vụ này.</p>
            ) : (
              <div className="space-y-2">
                {items.map(item => {
                  const isEditing = editingId === item.id;
                  const notConnected = (item.metrics_source || 'not_connected') === 'not_connected';
                  return (
                    <div key={item.id} className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="rounded-md bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-bold text-rose-300">
                              Ngày {item.day}
                            </span>
                            <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] font-semibold text-slate-300">
                              {serviceLabel(item.service_key)}
                            </span>
                            <span className="text-[11px] text-slate-500">{item.scheduled_date}</span>
                            <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                              {TYPES.find(t => t.value === item.content_type)?.label || item.content_type}
                            </span>
                            <span
                              className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                                item.status === 'published'
                                  ? 'bg-emerald-500/15 text-emerald-300'
                                  : item.status === 'draft'
                                    ? 'bg-amber-500/15 text-amber-300'
                                    : 'bg-slate-800 text-slate-400'
                              }`}
                            >
                              {STATUSES.find(s => s.value === item.status)?.label || item.status}
                            </span>
                            <span
                              className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                                (item.approval_status || 'pending') === 'approved'
                                  ? 'bg-emerald-500/15 text-emerald-300'
                                  : (item.approval_status || 'pending') === 'rejected'
                                    ? 'bg-rose-500/15 text-rose-300'
                                    : 'bg-amber-500/15 text-amber-300'
                              }`}
                            >
                              {APPROVALS.find(a => a.value === (item.approval_status || 'pending'))?.label || item.approval_status}
                            </span>
                            <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-300">
                              {DECISIONS.find(d => d.value === item.decision)?.label || item.decision}
                            </span>
                          </div>
                          <p className="mt-1 break-words text-sm font-semibold text-white">{item.title}</p>
                          <p className="mt-0.5 break-words text-[11px] text-slate-400">
                            Kênh: {item.channel || '—'} · Phân phối: {item.distribution_source || '—'} · Trang đích liên
                            quan:{' '}
                            <span className="break-all font-mono">
                              {item.target_bds_url || 'Không gắn liên kết BĐS'}
                            </span>
                          </p>
                          {notConnected ? (
                            <p className="mt-0.5 text-[11px] font-semibold text-amber-300/90">
                              Chưa nối dữ liệu số liệu cho mục này.
                            </p>
                          ) : (
                            <p className="mt-0.5 break-words text-[11px] text-slate-400">
                              Xem {num(item.metrics.views)} · Click {num(item.metrics.clicks)} · Dùng tiện ích{' '}
                              {num(item.metrics.utility_uses)} · Click affiliate {num(item.metrics.affiliate_clicks)} · Nguồn
                              số liệu:{' '}
                              <span className="font-mono">
                                {METRIC_SOURCES.find(s => s.value === item.metrics_source)?.label || item.metrics_source}
                              </span>
                            </p>
                          )}
                          {item.decision_note && (
                            <p className="mt-0.5 break-words text-[11px] text-slate-500">Ghi chú: {item.decision_note}</p>
                          )}
                        </div>
                        <div className="flex shrink-0 gap-1.5">
                          {isEditing ? (
                            <button
                              type="button"
                              onClick={cancelEdit}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-300"
                            >
                              <X className="h-3 w-3" /> Hủy
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => startEdit(item)}
                              className="rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:border-rose-500/40"
                            >
                              Cập nhật
                            </button>
                          )}
                        </div>
                      </div>

                      {isEditing && draft && (
                        <div className="mt-3 space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                            <div className="space-y-1">
                              <label className="text-[11px] font-semibold text-slate-400">Trạng thái đăng</label>
                              <select
                                value={draft.status}
                                onChange={e => setDraft({ ...draft, status: e.target.value })}
                                className={smallInputClass}
                              >
                                {STATUSES.map(option => (
                                  <option key={option.value} value={option.value}>
                                    {option.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                            <div className="space-y-1">
                              <label className="text-[11px] font-semibold text-slate-400">Duyệt nội dung</label>
                              <select
                                value={draft.approval_status}
                                onChange={e => setDraft({ ...draft, approval_status: e.target.value })}
                                className={smallInputClass}
                              >
                                {APPROVALS.map(option => (
                                  <option key={option.value} value={option.value}>
                                    {option.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                            <div className="space-y-1">
                              <label className="text-[11px] font-semibold text-slate-400">Quyết định</label>
                              <select
                                value={draft.decision}
                                onChange={e => setDraft({ ...draft, decision: e.target.value })}
                                className={smallInputClass}
                              >
                                {DECISIONS.map(option => (
                                  <option key={option.value} value={option.value}>
                                    {option.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                            <div className="space-y-1 md:col-span-2">
                              <label className="text-[11px] font-semibold text-slate-400">Nguồn phân phối</label>
                              <input
                                value={draft.distribution_source}
                                onChange={e => setDraft({ ...draft, distribution_source: e.target.value })}
                                className={smallInputClass}
                              />
                            </div>
                            <div className="space-y-1">
                              <label className="text-[11px] font-semibold text-slate-400">Nguồn số liệu</label>
                              <select
                                value={draft.metrics_source}
                                onChange={e => setDraft({ ...draft, metrics_source: e.target.value })}
                                className={smallInputClass}
                              >
                                {METRIC_SOURCES.map(option => (
                                  <option key={option.value} value={option.value}>
                                    {option.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </div>
                          {draft.metrics_source === 'not_connected' ? (
                            <p className="rounded-lg border border-amber-500/20 bg-amber-500/5 px-2 py-1.5 text-[11px] text-amber-200/90">
                              Chưa nối dữ liệu: không hiển thị số 0 như số đo thật. Chọn nguồn số liệu khác nếu có số liệu
                              nhập tay/đã kết nối.
                            </p>
                          ) : (
                            <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
                              {METRIC_FIELDS.map(field => (
                                <div key={field.key} className="space-y-1">
                                  <label className="text-[11px] font-semibold text-slate-400">{field.label}</label>
                                  <input
                                    type="number"
                                    min={0}
                                    value={draft.metrics[field.key] ?? '0'}
                                    onChange={e =>
                                      setDraft({
                                        ...draft,
                                        metrics: { ...draft.metrics, [field.key]: e.target.value },
                                      })
                                    }
                                    className={smallInputClass}
                                  />
                                </div>
                              ))}
                            </div>
                          )}
                          <div className="space-y-1">
                            <label className="text-[11px] font-semibold text-slate-400">Ghi chú quyết định</label>
                            <input
                              value={draft.decision_note}
                              onChange={e => setDraft({ ...draft, decision_note: e.target.value })}
                              placeholder="Lý do giữ/sửa/dừng dựa trên số liệu thật…"
                              className={inputClass}
                            />
                          </div>
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={cancelEdit}
                              className="rounded-xl border border-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-300"
                            >
                              Hủy
                            </button>
                            <button
                              type="button"
                              disabled={saving}
                              onClick={() => void saveItem(item)}
                              className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-1.5 text-xs font-bold text-white disabled:opacity-60"
                            >
                              <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu…' : 'Lưu mục'}
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </>
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
          Không tải được kế hoạch nội dung 14 ngày.
        </div>
      )}
    </div>
  );
}
