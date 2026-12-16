import React, { useCallback, useEffect, useState } from 'react';
import { History, RefreshCw, Search } from 'lucide-react';
import { apiRequest } from '../../../services/api';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;
type Props = { onNotify: Notify };

type AuditRow = {
  id: string;
  actor_id?: string | null;
  action: string;
  entity_type: string;
  entity_id?: string | null;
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
  'rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white outline-none focus:border-rose-500/60';

function summarize(value?: Record<string, unknown> | null): string {
  if (!value || Object.keys(value).length === 0) return '—';
  return JSON.stringify(value).slice(0, 160);
}

export default function AuditLogPage({ onNotify }: Props) {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [entityType, setEntityType] = useState('');
  const [action, setAction] = useState('');

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const params = new URLSearchParams({ page: String(page), limit: '50' });
        if (entityType.trim()) params.set('entity_type', entityType.trim());
        if (action.trim()) params.set('action', action.trim());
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
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <History className="h-5 w-5 text-rose-400" />
            Nhật ký hoạt động
          </h2>
          <p className="text-xs text-slate-400">Ai làm gì, khi nào, trên đối tượng nào và kết quả thay đổi.</p>
        </div>
        <button
          type="button"
          onClick={() => void load(true)}
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Tải lại
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <input
          value={entityType}
          onChange={e => {
            setPage(1);
            setEntityType(e.target.value);
          }}
          placeholder="Đối tượng (vd site_product)"
          className={`${inputClass} w-full sm:w-52`}
        />
        <input
          value={action}
          onChange={e => {
            setPage(1);
            setAction(e.target.value);
          }}
          placeholder="Hành động (vd update)"
          className={`${inputClass} w-full sm:w-40`}
        />
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white"
        >
          <Search className="h-3.5 w-3.5" /> Lọc
        </button>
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
          {rows.map(row => (
            <div key={row.id} className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-full bg-rose-500/15 px-2 py-0.5 font-semibold text-rose-300">
                    {row.action}
                  </span>
                  <span className="font-mono text-slate-300">{row.entity_type}</span>
                  {row.entity_id && <span className="font-mono text-slate-500">{row.entity_id}</span>}
                </div>
                <span className="text-[11px] text-slate-500">
                  {row.created_at ? new Date(row.created_at).toLocaleString('vi-VN', { hour12: false }) : '—'}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-400">
                Người thực hiện: <span className="font-mono text-slate-300">{row.actor_id || 'hệ thống'}</span>
                {row.ip ? ` · IP ${row.ip}` : ''}
              </p>
              <div className="mt-2 grid grid-cols-1 gap-2 text-[11px] md:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-2">
                  <p className="mb-1 text-slate-500">Trước</p>
                  <p className="break-all font-mono text-slate-300">{summarize(row.before)}</p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-2">
                  <p className="mb-1 text-slate-500">Sau</p>
                  <p className="break-all font-mono text-slate-300">{summarize(row.after)}</p>
                </div>
              </div>
            </div>
          ))}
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
