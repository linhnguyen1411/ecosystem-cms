import { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, History, RefreshCw } from 'lucide-react';
import { apiRequest } from '../../../services/api';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;
type Props = { onNotify: Notify };

type AuditRow = {
  id: string;
  actor_id?: string | null;
  actor_label?: string;
  action: string;
  action_label?: string;
  entity_type: string;
  entity_label?: string;
  entity_id?: string | null;
  summary?: string;
  before?: Record<string, unknown> | null;
  after?: Record<string, unknown> | null;
  ip?: string | null;
  user_agent?: string | null;
  created_at?: string | null;
};

type AuditResponse = {
  items: AuditRow[];
  pagination: { page: number; limit: number; total: number; totalPages: number };
};

const inputClass =
  'min-w-0 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white outline-none focus:border-rose-500/60';

const ACTION_OPTIONS = [
  { value: '', label: 'Mọi hành động' },
  { value: 'create', label: 'Thêm mới' },
  { value: 'update', label: 'Cập nhật' },
  { value: 'delete', label: 'Xóa' },
  { value: 'login', label: 'Đăng nhập' },
  { value: 'logout', label: 'Đăng xuất' },
  { value: 'approve', label: 'Duyệt' },
  { value: 'reject', label: 'Từ chối' },
  { value: 'import', label: 'Nhập dữ liệu' },
  { value: 'sync', label: 'Đồng bộ' },
];

const ENTITY_OPTIONS = [
  { value: '', label: 'Mọi đối tượng' },
  { value: 'site_product', label: 'Dịch vụ/sản phẩm vận hành' },
  { value: 'content_plan', label: 'Kế hoạch nội dung' },
  { value: 'service_health', label: 'Sức khỏe dịch vụ' },
  { value: 'deal_vault', label: 'Kho deal' },
  { value: 'deal_cart', label: 'Giỏ deal' },
  { value: 'deal_assignment', label: 'Lịch gán vị trí' },
  { value: 'deal', label: 'Deal' },
  { value: 'user', label: 'Người dùng' },
  { value: 'role', label: 'Vai trò' },
  { value: 'article', label: 'Bài viết' },
  { value: 'affiliate_product', label: 'Sản phẩm affiliate' },
  { value: 'affiliate_link', label: 'Link affiliate' },
  { value: 'settings', label: 'Cấu hình hệ thống' },
];

const FIELD_LABELS: Record<string, string> = {
  name: 'Tên',
  key: 'Mã',
  domain: 'Tên miền',
  kind: 'Loại',
  status: 'Trạng thái',
  admin_url: 'URL quản trị riêng',
  admin_enabled: 'Bật nút quản trị riêng',
  public_url: 'URL công khai',
  hotline: 'Hotline',
  path: 'Đường dẫn',
  notes: 'Ghi chú',
  brand: 'Thương hiệu',
  start_date: 'Ngày bắt đầu',
  approval_status: 'Trạng thái duyệt',
  decision: 'Quyết định',
  title: 'Tiêu đề',
  role: 'Vai trò',
  email: 'Email',
  keys: 'Nhóm cấu hình',
  provider: 'Nguồn',
  imported: 'Số deal mới',
  updated: 'Số deal cập nhật',
  created: 'Số bản ghi mới',
  service_key: 'Dịch vụ',
  placement_code: 'Vị trí hiển thị',
  cart_id: 'Giỏ deal',
  link_status: 'Trạng thái link',
  hidden_reasons: 'Lý do ẩn',
};

function formatSaigon(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('vi-VN', {
    timeZone: 'Asia/Saigon',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date);
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'Có' : 'Không';
  if (typeof value === 'string') return value || '—';
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '—';
  if (Array.isArray(value)) return value.length === 0 ? '—' : value.map(displayValue).join(', ');
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>);
    if (entries.length === 0) return '—';
    return entries.map(([key, item]) => `${FIELD_LABELS[key] || key}: ${displayValue(item)}`).join('; ');
  }
  return String(value);
}

function changedFields(before?: Record<string, unknown> | null, after?: Record<string, unknown> | null): string[] {
  const keys = new Set([...Object.keys(before || {}), ...Object.keys(after || {})]);
  const result: string[] = [];
  keys.forEach(key => {
    const prev = before ? before[key] : undefined;
    const next = after ? after[key] : undefined;
    if (JSON.stringify(prev) !== JSON.stringify(next)) result.push(key);
  });
  return result;
}

export default function AuditLogPage({ onNotify }: Props) {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [entityType, setEntityType] = useState('');
  const [action, setAction] = useState('');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const params = new URLSearchParams({ page: String(page), limit: '30' });
        if (entityType) params.set('entity_type', entityType);
        if (action) params.set('action', action);
        const data = await apiRequest<AuditResponse>(`/api/audit-logs?${params.toString()}`);
        setRows(data.items || []);
        setTotal(data.pagination?.total || 0);
        setTotalPages(Math.max(1, data.pagination?.totalPages || 1));
      } catch (error: any) {
        onNotify(error.message || 'Không tải được nhật ký hoạt động.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [action, entityType, onNotify, page],
  );

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <History className="h-5 w-5 shrink-0 text-rose-400" /> Nhật ký hoạt động
          </h2>
          <p className="text-xs text-slate-400">Ai làm gì, khi nào, trên đối tượng nào — diễn giải bằng câu chữ, chi tiết mở khi cần.</p>
        </div>
        <button
          type="button"
          onClick={() => void load(true)}
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Tải lại
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <select
          value={entityType}
          onChange={e => {
            setPage(1);
            setEntityType(e.target.value);
          }}
          className={`${inputClass} w-full sm:w-56`}
        >
          {ENTITY_OPTIONS.map(option => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        <select
          value={action}
          onChange={e => {
            setPage(1);
            setAction(e.target.value);
          }}
          className={`${inputClass} w-full sm:w-44`}
        >
          {ACTION_OPTIONS.map(option => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        <span className="text-xs text-slate-500">Tổng {total} bản ghi</span>
      </div>

      {loading ? (
        <p className="py-8 text-center text-sm text-slate-400">Đang tải nhật ký…</p>
      ) : rows.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
          Chưa có bản ghi phù hợp.
        </p>
      ) : (
        <div className="space-y-2">
          {rows.map(row => {
            const isOpen = Boolean(expanded[row.id]);
            const before = row.before || {};
            const after = row.after || {};
            const changed = changedFields(row.before, row.after);
            return (
              <div key={row.id} className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
                <div className="flex flex-col gap-1.5 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1">
                    <p className="break-words text-sm font-semibold text-white">
                      {row.summary || `${row.actor_label || 'Hệ thống'} đã ${row.action_label || row.action} ${row.entity_label || 'dữ liệu'}.`}
                    </p>
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 font-semibold text-rose-300">
                        {row.action_label || row.action}
                      </span>
                      <span className="rounded-full border border-slate-700 px-2 py-0.5 text-slate-300">
                        {row.entity_label || row.entity_type}
                      </span>
                      <span className="text-slate-400">Người thực hiện: {row.actor_label || 'Hệ thống'}</span>
                      {row.ip && <span className="text-slate-500">· IP {row.ip}</span>}
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                    <span className="text-[11px] text-slate-500">{formatSaigon(row.created_at)}</span>
                    {(changed.length > 0 || row.before || row.after) && (
                      <button
                        type="button"
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2 py-1 text-[11px] text-slate-300 hover:text-white"
                        onClick={() => setExpanded(prev => ({ ...prev, [row.id]: !prev[row.id] }))}
                      >
                        {isOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                        {isOpen ? 'Ẩn chi tiết' : 'Chi tiết'}
                      </button>
                    )}
                  </div>
                </div>
                {isOpen && (
                  <div className="mt-2 min-w-0 rounded-xl border border-slate-800 bg-slate-950/50 p-2">
                    {changed.length === 0 ? (
                      <p className="text-[11px] text-slate-500">Không có thay đổi chi tiết được ghi lại.</p>
                    ) : (
                      <div className="space-y-1.5">
                        {changed.map(key => (
                          <div key={key} className="grid min-w-0 gap-1 text-[11px] sm:grid-cols-[140px_1fr]">
                            <span className="font-semibold text-slate-400">{FIELD_LABELS[key] || key}</span>
                            <span className="min-w-0 break-words text-slate-300">
                              {key in before && (
                                <span className="text-slate-500 line-through decoration-slate-600">
                                  {displayValue(before[key])}
                                </span>
                              )}
                              {key in before && key in after && ' → '}
                              {key in after && <span className="text-slate-200">{displayValue(after[key])}</span>}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 text-xs text-slate-300">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage(prev => Math.max(1, prev - 1))}
            className="rounded-lg border border-slate-800 px-3 py-1.5 disabled:opacity-40"
          >
            Trước
          </button>
          <span>
            Trang {page}/{totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage(prev => Math.min(totalPages, prev + 1))}
            className="rounded-lg border border-slate-800 px-3 py-1.5 disabled:opacity-40"
          >
            Sau
          </button>
        </div>
      )}
    </div>
  );
}
