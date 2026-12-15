import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CalendarCheck,
  CheckCircle2,
  Clock,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { listCustomers, listProperties } from '../../../services/api';
import type { Customer, Property } from '../../../types';
import {
  createViewing,
  deleteViewing,
  listViewings,
  updateViewing,
  type ViewingRecord,
  type ViewingStatus,
} from '../services/viewingsApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
  onChanged?: () => void;
};

const VIEWING_STATUS_OPTIONS: Array<{ value: ViewingStatus; label: string; className: string }> = [
  { value: 'scheduled', label: 'Đã hẹn', className: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300' },
  { value: 'done', label: 'Đã xem', className: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' },
  { value: 'cancelled', label: 'Đã huỷ', className: 'border-rose-500/30 bg-rose-500/10 text-rose-300' },
  { value: 'no_show', label: 'Không đến', className: 'border-amber-500/30 bg-amber-500/10 text-amber-300' },
];

function statusMeta(status?: string) {
  return (
    VIEWING_STATUS_OPTIONS.find(option => option.value === status) || VIEWING_STATUS_OPTIONS[0]
  );
}

function pad(value: number): string {
  return String(value).padStart(2, '0');
}

function toLocalInput(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

function fromIsoToLocalInput(iso?: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return toLocalInput(date);
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return '--';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('vi-VN', { hour12: false });
}

function defaultScheduleInput(): string {
  const date = new Date(Date.now() + 60 * 60 * 1000);
  date.setMinutes(0, 0, 0);
  return toLocalInput(date);
}

export default function ViewingsPage({ onNotify, onChanged }: Props) {
  const [viewings, setViewings] = useState<ViewingRecord[]>([]);
  const [properties, setProperties] = useState<Property[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [statusFilter, setStatusFilter] = useState('all');
  const [upcomingOnly, setUpcomingOnly] = useState('all');
  const [actionKey, setActionKey] = useState<string | null>(null);

  const [propertyId, setPropertyId] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [scheduledAt, setScheduledAt] = useState(defaultScheduleInput);
  const [note, setNote] = useState('');
  const [creating, setCreating] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editScheduledAt, setEditScheduledAt] = useState('');
  const [editNote, setEditNote] = useState('');

  const loadViewings = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await listViewings({
          status: statusFilter,
          upcoming: upcomingOnly === 'upcoming',
        });
        setViewings(Array.isArray(data) ? data : []);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được danh sách lịch xem.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [statusFilter, upcomingOnly, onNotify],
  );

  useEffect(() => {
    void loadViewings();
  }, [loadViewings]);

  useEffect(() => {
    let cancelled = false;
    const loadOptions = async () => {
      setLoadingOptions(true);
      const [propertyResult, customerResult] = await Promise.allSettled([
        listProperties({ page: 1, limit: 200, sort: 'created_at_desc' }),
        listCustomers({ page: 1, limit: 200 }),
      ]);
      if (cancelled) return;
      if (propertyResult.status === 'fulfilled') {
        setProperties(propertyResult.value.items || []);
      }
      if (customerResult.status === 'fulfilled') {
        setCustomers(customerResult.value.items || []);
      }
      setLoadingOptions(false);
    };
    void loadOptions();
    return () => {
      cancelled = true;
    };
  }, []);

  const propertyById = useMemo(() => {
    const map = new Map<string, Property>();
    properties.forEach(item => map.set(item.id, item));
    return map;
  }, [properties]);

  const customerById = useMemo(() => {
    const map = new Map<string, Customer>();
    customers.forEach(item => map.set(item.id, item));
    return map;
  }, [customers]);

  const replaceViewing = (updated: ViewingRecord) => {
    setViewings(prev => prev.map(item => (item.id === updated.id ? updated : item)));
  };

  const handleCreate = async () => {
    if (!propertyId) {
      onNotify('Vui lòng chọn bất động sản cần xem.', 'error');
      return;
    }
    if (!scheduledAt) {
      onNotify('Vui lòng chọn thời gian xem nhà.', 'error');
      return;
    }
    const scheduled = new Date(scheduledAt);
    if (Number.isNaN(scheduled.getTime())) {
      onNotify('Thời gian xem nhà không hợp lệ.', 'error');
      return;
    }
    setCreating(true);
    try {
      const created = await createViewing({
        property_id: propertyId,
        customer_id: customerId || undefined,
        scheduled_at: scheduled.toISOString(),
        result_note: note.trim() || undefined,
      });
      onNotify('Đã tạo lịch xem mới.', 'success');
      setViewings(prev => [...prev, created].sort((a, b) => String(a.scheduled_at || '').localeCompare(String(b.scheduled_at || ''))));
      setNote('');
      setCustomerId('');
      setScheduledAt(defaultScheduleInput());
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không tạo được lịch xem.', 'error');
    } finally {
      setCreating(false);
    }
  };

  const handleStatusChange = async (viewing: ViewingRecord, status: ViewingStatus) => {
    setActionKey(`${viewing.id}:status`);
    try {
      const updated = await updateViewing(viewing.id, { status });
      replaceViewing(updated);
      onNotify('Đã cập nhật trạng thái lịch xem.', 'success');
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không cập nhật được lịch xem.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const handleDelete = async (viewing: ViewingRecord) => {
    if (!window.confirm('Xoá vĩnh viễn lịch xem này? Thao tác không thể hoàn tác.')) return;
    setActionKey(`${viewing.id}:delete`);
    try {
      await deleteViewing(viewing.id);
      setViewings(prev => prev.filter(item => item.id !== viewing.id));
      if (editingId === viewing.id) setEditingId(null);
      onNotify('Đã xoá lịch xem.', 'success');
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không xoá được lịch xem.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const startEdit = (viewing: ViewingRecord) => {
    setEditingId(viewing.id);
    setEditScheduledAt(fromIsoToLocalInput(viewing.scheduled_at));
    setEditNote(viewing.result_note || '');
  };

  const handleSaveEdit = async (viewing: ViewingRecord) => {
    setActionKey(`${viewing.id}:edit`);
    try {
      const parsed = editScheduledAt ? new Date(editScheduledAt) : null;
      if (editScheduledAt && (!parsed || Number.isNaN(parsed.getTime()))) {
        onNotify('Thời gian xem nhà không hợp lệ.', 'error');
        return;
      }
      const updated = await updateViewing(viewing.id, {
        scheduled_at: parsed ? parsed.toISOString() : undefined,
        result_note: editNote.trim(),
      });
      replaceViewing(updated);
      setEditingId(null);
      onNotify('Đã cập nhật lịch xem.', 'success');
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không cập nhật được lịch xem.', 'error');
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
              <CalendarCheck className="h-5 w-5 text-rose-400" />
              Lịch xem nhà
            </h2>
            <p className="text-xs text-slate-400">
              Đặt lịch xem theo bất động sản và khách hàng, cập nhật trạng thái và ghi chú kết quả.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={statusFilter}
              onChange={event => setStatusFilter(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              <option value="all">Tất cả trạng thái</option>
              {VIEWING_STATUS_OPTIONS.map(option => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <select
              value={upcomingOnly}
              onChange={event => setUpcomingOnly(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
            >
              <option value="all">Tất cả lịch</option>
              <option value="upcoming">Sắp diễn ra</option>
            </select>
            <button
              type="button"
              onClick={() => loadViewings()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Tải lại
            </button>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
        <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-white">
          <Plus className="h-4 w-4 text-rose-400" />
          Tạo lịch xem mới
        </h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Bất động sản</label>
            <select
              value={propertyId}
              onChange={event => setPropertyId(event.target.value)}
              disabled={loadingOptions}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none disabled:opacity-50"
            >
              <option value="">-- Chọn bất động sản --</option>
              {properties.map(item => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Khách hàng (không bắt buộc)</label>
            <select
              value={customerId}
              onChange={event => setCustomerId(event.target.value)}
              disabled={loadingOptions}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none disabled:opacity-50"
            >
              <option value="">-- Không gắn khách hàng --</option>
              {customers.map(item => (
                <option key={item.id} value={item.id}>
                  {item.name}
                  {item.phone ? ` · ${item.phone}` : ''}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Thời gian xem</label>
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={event => setScheduledAt(event.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-400">Ghi chú ban đầu</label>
            <input
              value={note}
              onChange={event => setNote(event.target.value)}
              placeholder="Ví dụ: khách xem buổi sáng…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none"
            />
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={creating}
            onClick={handleCreate}
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
          >
            <CalendarCheck className="h-3.5 w-3.5" />
            {creating ? 'Đang tạo…' : 'Tạo lịch xem'}
          </button>
          {loadingOptions && (
            <span className="text-[11px] text-slate-500">Đang tải danh sách bất động sản / khách hàng…</span>
          )}
        </div>
      </div>

      {loading && viewings.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-16 space-y-3">
          <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
          <p className="text-sm text-slate-400">Đang tải lịch xem…</p>
        </div>
      ) : viewings.length === 0 ? (
        <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
          Chưa có lịch xem nào phù hợp.
        </div>
      ) : (
        <div className="space-y-2.5">
          {viewings.map(viewing => {
            const meta = statusMeta(viewing.status);
            const property = viewing.property_id ? propertyById.get(viewing.property_id) : undefined;
            const customer = viewing.customer_id ? customerById.get(viewing.customer_id) : undefined;
            const busyStatus = actionKey === `${viewing.id}:status`;
            const busyEdit = actionKey === `${viewing.id}:edit`;
            return (
              <div key={viewing.id} className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-bold text-white">
                        {property?.title || `Tin ${viewing.property_id || '--'}`}
                      </h3>
                      <span className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${meta.className}`}>
                        {meta.label}
                      </span>
                    </div>
                    <p className="mt-1 flex items-center gap-1 text-xs text-slate-300">
                      <Clock className="h-3.5 w-3.5 text-slate-500" />
                      {formatDateTime(viewing.scheduled_at)}
                    </p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      Khách hàng: {customer ? `${customer.name}${customer.phone ? ` · ${customer.phone}` : ''}` : viewing.customer_id || 'Chưa gắn khách'}
                      {viewing.lead_id ? ` · Lead: ${viewing.lead_id}` : ''}
                      {viewing.sale_id ? ` · Sale: ${viewing.sale_id}` : ''}
                    </p>
                    {viewing.result_note && (
                      <p className="mt-1.5 rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-1.5 text-[11px] text-slate-300">
                        Ghi chú: {viewing.result_note}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={viewing.status}
                      disabled={busyStatus}
                      onChange={event => handleStatusChange(viewing, event.target.value as ViewingStatus)}
                      className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none disabled:opacity-50"
                    >
                      {VIEWING_STATUS_OPTIONS.map(option => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => (editingId === viewing.id ? setEditingId(null) : startEdit(viewing))}
                      className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-rose-500/50 hover:text-white"
                    >
                      {editingId === viewing.id ? 'Đóng' : 'Sửa lịch / ghi chú'}
                    </button>
                    {viewing.status === 'done' && (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    )}
                    <button
                      type="button"
                      disabled={actionKey === `${viewing.id}:delete`}
                      onClick={() => handleDelete(viewing)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Xoá
                    </button>
                  </div>
                </div>

                {editingId === viewing.id && (
                  <div className="mt-3 grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-400">Thời gian xem</label>
                      <input
                        type="datetime-local"
                        value={editScheduledAt}
                        onChange={event => setEditScheduledAt(event.target.value)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-[11px] font-semibold text-slate-400">Ghi chú kết quả</label>
                      <div className="flex gap-2">
                        <input
                          value={editNote}
                          onChange={event => setEditNote(event.target.value)}
                          placeholder="Kết quả buổi xem…"
                          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={busyEdit}
                          onClick={() => handleSaveEdit(viewing)}
                          className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                        >
                          {busyEdit ? 'Đang lưu…' : 'Lưu'}
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
