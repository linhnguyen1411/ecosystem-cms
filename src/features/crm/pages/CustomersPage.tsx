import React, { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { LayoutGrid, List, Mail, Pencil, Phone, Plus, Search, Sparkles, Trash2, Users, X } from 'lucide-react';
import PaginationBar, { DEFAULT_PAGE_SIZE } from '../../../components/common/PaginationBar';
import {
  analyzeCustomer,
  createCustomer,
  deleteCustomer,
  invalidateCrmModule,
  listCustomers,
  updateCustomer,
} from '../../../services/api';
import type { Customer } from '../../../types';

const VN_PHONE_RE = /^0\d{8,10}$/;

function isValidVnPhone(value: string): boolean {
  let digits = String(value || '').replace(/\D+/g, '');
  if (digits.startsWith('84') && digits.length >= 10) digits = `0${digits.slice(2)}`;
  return VN_PHONE_RE.test(digits);
}

function formatBudget(value: unknown): string {
  const num = Number(value);
  if (!Number.isFinite(num)) return '—';
  return num.toLocaleString('vi-VN', { maximumFractionDigits: 2 });
}

const PROPERTY_TYPE_OPTIONS = [
  'Đất nền',
  'Nhà Phố',
  'Căn Hộ',
  'Shophouse',
  'Kho xưởng',
  'Nhà hàng',
  'Khách sạn',
  'Biệt thự',
  'Villa',
  'Khác',
];

const EMPTY_CUSTOMER_FORM = {
  name: '',
  phone: '',
  email: '',
  source: 'facebook',
  budget: '5',
  interested_area: 'Hòa Xuân, Cẩm Lệ',
  property_type: 'Đất nền',
  status: 'new',
  notes: '',
};

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
  /** Optional: let App reload its customers list (Users panel / dashboard). */
  onCustomersChanged?: () => void;
  /** Optional: jump to chatbot with a draft prompt for this customer. */
  onDraftForCustomer?: (prompt: string) => void;
  initialSearch?: string;
};

export default function CustomersPage({
  onNotify,
  onCustomersChanged,
  onDraftForCustomer,
  initialSearch = '',
}: Props) {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [searchQuery, setSearchQuery] = useState(initialSearch);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [editingCustomerId, setEditingCustomerId] = useState<string | null>(null);
  const [newCustomerForm, setNewCustomerForm] = useState(EMPTY_CUSTOMER_FORM);
  const [saving, setSaving] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<'list' | 'grid'>('list');
  const isFirstSearch = useRef(true);

  const loadCustomers = useCallback(
    async (nextPage: number, search: string) => {
      setLoading(true);
      try {
        const result = await listCustomers({
          page: nextPage,
          limit: DEFAULT_PAGE_SIZE,
          search: search.trim() || undefined,
          sort: 'created_at_desc',
        });
        setCustomers(result.items);
        setPage(result.pagination.page);
        setTotal(result.pagination.total);
      } catch (e) {
        onNotify(e instanceof Error ? e.message : 'Không tải được danh sách khách hàng.', 'error');
        setCustomers([]);
        setTotal(0);
      } finally {
        setLoading(false);
      }
    },
    [onNotify],
  );

  useEffect(() => {
    const delay = isFirstSearch.current ? 0 : 350;
    isFirstSearch.current = false;
    const timer = window.setTimeout(() => {
      void loadCustomers(1, searchQuery);
    }, delay);
    return () => window.clearTimeout(timer);
  }, [searchQuery, loadCustomers]);

  const handleAnalyzeCustomer = async (id: string) => {
    setActionLoading(`analyze-cust-${id}`);
    try {
      const customer = await analyzeCustomer(id);
      onNotify(`AI đã phân tích chấm điểm tiềm năng: ${customer.lead_score} điểm.`, 'success');
      setCustomers(prev => prev.map(c => (c.id === id ? customer : c)));
      onCustomersChanged?.();
    } catch (e) {
      onNotify(e instanceof Error ? e.message : 'Lỗi liên kết AI phân tích.', 'error');
    } finally {
      setActionLoading(null);
    }
  };

  const openAddModal = () => {
    setEditingCustomerId(null);
    setNewCustomerForm(EMPTY_CUSTOMER_FORM);
    setShowAddModal(true);
  };

  const openEditModal = (cust: Customer) => {
    setEditingCustomerId(cust.id);
    setNewCustomerForm({
      name: cust.name || '',
      phone: cust.phone || '',
      email: cust.email || '',
      source: cust.source || 'website',
      budget: String(cust.budget ?? ''),
      interested_area: cust.interested_area || '',
      property_type: cust.property_type || 'Đất nền',
      status: cust.status || 'new',
      notes: cust.notes || '',
    });
    setShowAddModal(true);
  };

  const handleAddCustomer = async (e: FormEvent) => {
    e.preventDefault();
    const trimmedName = newCustomerForm.name.trim();
    const trimmedPhone = newCustomerForm.phone.trim();
    if (!trimmedName) {
      onNotify('Họ và tên khách hàng không được để trống.', 'error');
      return;
    }
    if (!trimmedPhone) {
      onNotify('Số điện thoại không được để trống.', 'error');
      return;
    }
    if (!isValidVnPhone(trimmedPhone)) {
      onNotify('Số điện thoại không hợp lệ (VD: 0947 92 43 43).', 'error');
      return;
    }
    setSaving(true);
    try {
      if (editingCustomerId) {
        const updated = await updateCustomer(editingCustomerId, { ...newCustomerForm, phone: trimmedPhone, name: trimmedName });
        onNotify('Đã cập nhật khách hàng CRM.', 'success');
        invalidateCrmModule();
        setCustomers(prev => prev.map(item => (item.id === updated.id ? updated : item)));
      } else {
        const customer = await createCustomer({ ...newCustomerForm, phone: trimmedPhone, name: trimmedName });
        onNotify('Đã thêm khách hàng mới thành công!', 'success');
        invalidateCrmModule();
        setCustomers(prev => [customer, ...prev]);
        setTotal(prev => prev + 1);
      }
      setShowAddModal(false);
      setEditingCustomerId(null);
      setNewCustomerForm(EMPTY_CUSTOMER_FORM);
      onCustomersChanged?.();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Lỗi lưu khách hàng.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteCustomer = async (id: string) => {
    setDeletingId(id);
    try {
      await deleteCustomer(id);
      onNotify('Đã xóa khách hàng khỏi CRM.', 'success');
      invalidateCrmModule();
      setCustomers(prev => prev.filter(item => item.id !== id));
      setTotal(prev => Math.max(0, prev - 1));
      setConfirmDeleteId(null);
      onCustomersChanged?.();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Lỗi xóa khách hàng.', 'error');
    } finally {
      setDeletingId(null);
    }
  };

  if (loading && customers.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 space-y-3">
        <div className="w-10 h-10 border-4 border-rose-500/20 border-t-rose-500 rounded-full animate-spin" />
        <p className="text-slate-400 text-sm">Đang tải khách hàng CRM…</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            Quản lý khách hàng CRM
          </h2>
          <p className="text-slate-400 text-sm">
            Quản lý vòng đời khách hàng bất động sản và kích hoạt AI Agent phân tích hành vi.
          </p>
        </div>
        <button
          type="button"
          onClick={openAddModal}
          className="bg-rose-600 hover:bg-rose-500 text-white font-semibold text-sm px-4 py-2.5 rounded-xl flex items-center justify-center gap-2 shadow-lg hover:shadow-rose-600/25 transition-all"
        >
          <Plus className="w-4 h-4" />
          <span>Thêm Khách Hàng CRM</span>
        </button>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-md">
          <Search className="w-4 h-4 text-slate-500 absolute left-3.5 top-3.5" />
          <input
            type="text"
            placeholder="Tìm theo tên, khu vực, loại hình…"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            className="w-full bg-slate-950 border border-slate-900 focus:border-rose-500/50 rounded-xl py-2.5 pl-10 pr-4 text-sm text-slate-100 placeholder-slate-500 focus:outline-none transition-all"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              className="absolute right-3 top-3.5 text-slate-500 hover:text-slate-300"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
        <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950 p-1">
          <button
            type="button"
            onClick={() => setViewMode('list')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              viewMode === 'list' ? 'bg-rose-600 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            <List className="w-3.5 h-3.5" /> Dạng danh sách
          </button>
          <button
            type="button"
            onClick={() => setViewMode('grid')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              viewMode === 'grid' ? 'bg-rose-600 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            <LayoutGrid className="w-3.5 h-3.5" /> Dạng thẻ
          </button>
        </div>
      </div>

      <div className={`space-y-3 ${loading ? 'opacity-60' : ''}`}>
        {customers.length === 0 && !loading ? (
          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 px-5 py-12 text-center text-sm text-slate-500">
            Chưa có khách hàng nào.
          </div>
        ) : viewMode === 'list' ? (
          <div className="overflow-x-auto rounded-2xl border border-slate-900 bg-slate-900/40">
            <table className="w-full min-w-[820px] text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-950/60 text-[11px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2.5 font-semibold">Khách hàng</th>
                  <th className="px-3 py-2.5 font-semibold">Phân loại</th>
                  <th className="px-3 py-2.5 font-semibold">Nguồn</th>
                  <th className="px-3 py-2.5 font-semibold">Nhu cầu</th>
                  <th className="px-3 py-2.5 font-semibold">Ghi chú</th>
                  <th className="px-3 py-2.5 text-right font-semibold">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-900">
                {customers.map(cust => (
                  <tr key={cust.id} className="transition-colors hover:bg-slate-900/60">
                    <td className="px-3 py-2.5 align-top">
                      <div className="font-bold text-white">{cust.name}</div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-slate-400">
                        <a href={`tel:${cust.phone}`} className="inline-flex items-center gap-1 hover:text-slate-200">
                          <Phone className="w-3 h-3 text-slate-500" /> {cust.phone}
                        </a>
                        <span className="inline-flex items-center gap-1">
                          <Mail className="w-3 h-3 text-slate-500" /> {cust.email || 'Chưa có email'}
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <div className="flex flex-col items-start gap-1">
                        <span
                          className={`rounded-full px-2 py-0.5 text-2xs font-bold ${
                            cust.status === 'hot'
                              ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                              : cust.status === 'warm'
                                ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                                : cust.status === 'new'
                                  ? 'bg-indigo-500/10 text-indigo-400 border border-indigo-500/20'
                                  : cust.status === 'closed'
                                    ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                                    : 'bg-slate-800 text-slate-500'
                          }`}
                        >
                          {cust.status.toUpperCase()}
                        </span>
                        <span className="text-[11px] font-semibold text-slate-400">{cust.lead_score} pts</span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <span
                        className={`rounded-lg px-2 py-1 text-[11px] font-semibold capitalize ${
                          cust.source === 'facebook'
                            ? 'bg-blue-600/10 text-blue-400 border border-blue-500/20'
                            : cust.source === 'zalo'
                              ? 'bg-sky-600/10 text-sky-400 border border-sky-500/20'
                              : cust.source === 'tiktok'
                                ? 'bg-pink-600/10 text-pink-400 border border-pink-500/20'
                                : 'bg-slate-950 text-slate-400 border border-slate-800'
                        }`}
                      >
                        {cust.source}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 align-top text-slate-300">
                      <div className="capitalize">{cust.property_type}</div>
                      <div className="mt-0.5 text-[11px] text-slate-500">{cust.interested_area}</div>
                      <div className="mt-0.5 text-[11px] font-semibold text-amber-400">Ngân sách {formatBudget(cust.budget)} tỷ</div>
                    </td>
                    <td className="max-w-[220px] px-3 py-2.5 align-top text-[11px] text-slate-400">
                      <p className="line-clamp-2">{cust.ai_summary || cust.notes || '—'}</p>
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <div className="flex flex-wrap items-center justify-end gap-1.5">
                        {onDraftForCustomer && (
                          <button
                            type="button"
                            onClick={() =>
                              onDraftForCustomer(
                                `Viết bài bán lô đất hợp gu khách hàng ${cust.name} dựa trên tài chính của họ.`,
                              )
                            }
                            className="text-[11px] text-slate-400 hover:text-rose-400"
                          >
                            Tạo bài
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => openEditModal(cust)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1.5 text-[11px] font-semibold text-slate-300 hover:border-slate-600 hover:text-white"
                        >
                          <Pencil className="w-3 h-3" /> Sửa
                        </button>
                        {confirmDeleteId === cust.id ? (
                          <span className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-1 py-0.5">
                            <button
                              type="button"
                              disabled={deletingId === cust.id}
                              onClick={() => void handleDeleteCustomer(cust.id)}
                              className="rounded bg-rose-600 px-2 py-1 text-[11px] font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                            >
                              {deletingId === cust.id ? 'Đang xóa…' : 'Xóa'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              className="px-2 py-1 text-[11px] text-slate-300 hover:text-white"
                            >
                              Hủy
                            </button>
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(cust.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2 py-1.5 text-[11px] font-semibold text-rose-300 hover:bg-rose-500/10"
                          >
                            <Trash2 className="w-3 h-3" /> Xóa
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void handleAnalyzeCustomer(cust.id)}
                          disabled={actionLoading === `analyze-cust-${cust.id}`}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-2.5 py-1.5 text-[11px] font-bold text-white shadow-md shadow-rose-600/10 transition-all hover:bg-rose-500 disabled:opacity-50"
                        >
                          <Sparkles className="w-3 h-3" />
                          <span>{actionLoading === `analyze-cust-${cust.id}` ? 'Đang chạy...' : 'Phân tích AI'}</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {customers.map(cust => (
              <article
                key={cust.id}
                className="flex flex-col rounded-2xl border border-slate-900 bg-slate-900/40 p-4 transition-colors hover:border-slate-800"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="truncate text-sm font-bold text-white">{cust.name}</h3>
                    <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                      <a href={`tel:${cust.phone}`} className="inline-flex items-center gap-1 hover:text-slate-200">
                        <Phone className="w-3 h-3 text-slate-500" /> {cust.phone}
                      </a>
                      <span className="inline-flex min-w-0 items-center gap-1">
                        <Mail className="w-3 h-3 shrink-0 text-slate-500" />
                        <span className="truncate">{cust.email || 'Chưa có email'}</span>
                      </span>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-2xs font-bold ${
                        cust.status === 'hot'
                          ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                          : cust.status === 'warm'
                            ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                            : cust.status === 'new'
                              ? 'bg-indigo-500/10 text-indigo-400 border border-indigo-500/20'
                              : cust.status === 'closed'
                                ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                                : 'bg-slate-800 text-slate-500'
                      }`}
                    >
                      {cust.status.toUpperCase()}
                    </span>
                    <span className="rounded-full border border-slate-800 bg-slate-950 px-2 py-0.5 text-2xs font-bold text-slate-300">
                      {cust.lead_score} pts
                    </span>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
                  <span
                    className={`rounded-lg px-2 py-1 font-semibold capitalize ${
                      cust.source === 'facebook'
                        ? 'bg-blue-600/10 text-blue-400 border border-blue-500/20'
                        : cust.source === 'zalo'
                          ? 'bg-sky-600/10 text-sky-400 border border-sky-500/20'
                          : cust.source === 'tiktok'
                            ? 'bg-pink-600/10 text-pink-400 border border-pink-500/20'
                            : 'bg-slate-950 text-slate-400 border border-slate-800'
                    }`}
                  >
                    {cust.source}
                  </span>
                  <span className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1 text-slate-300">
                    <span className="capitalize">{cust.property_type}</span> · {cust.interested_area}
                  </span>
                  <span className="rounded-lg border border-amber-500/20 bg-amber-500/10 px-2 py-1 font-semibold text-amber-400">
                    Ngân sách {formatBudget(cust.budget)} tỷ
                  </span>
                </div>

                {cust.notes && (
                  <p className="mt-2 line-clamp-2 text-xs italic text-slate-400">“{cust.notes}”</p>
                )}

                {cust.ai_summary && (
                  <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/60 p-2.5">
                    <span className="flex items-center gap-1 text-2xs font-bold uppercase tracking-wider text-rose-400">
                      <Sparkles className="w-3.5 h-3.5" /> AI tóm lược
                    </span>
                    <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-slate-400">{cust.ai_summary}</p>
                  </div>
                )}

                <div className="mt-3 flex items-center justify-end gap-2 border-t border-slate-900 pt-3">
                  {onDraftForCustomer && (
                    <button
                      type="button"
                      onClick={() =>
                        onDraftForCustomer(
                          `Viết bài bán lô đất hợp gu khách hàng ${cust.name} dựa trên tài chính của họ.`,
                        )
                      }
                      className="text-xs text-slate-400 hover:text-rose-400"
                    >
                      Tạo bài gửi khách
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => openEditModal(cust)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-semibold text-slate-300 hover:border-slate-600 hover:text-white"
                  >
                    <Pencil className="w-3.5 h-3.5" /> Sửa
                  </button>
                  {confirmDeleteId === cust.id ? (
                    <span className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-1 py-0.5">
                      <button
                        type="button"
                        disabled={deletingId === cust.id}
                        onClick={() => void handleDeleteCustomer(cust.id)}
                        className="rounded bg-rose-600 px-2 py-1 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                      >
                        {deletingId === cust.id ? 'Đang xóa…' : 'Xóa'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-2 py-1 text-xs text-slate-300 hover:text-white"
                      >
                        Hủy
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(cust.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2.5 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/10"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Xóa
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleAnalyzeCustomer(cust.id)}
                    disabled={actionLoading === `analyze-cust-${cust.id}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-bold text-white shadow-md shadow-rose-600/10 transition-all hover:bg-rose-500 disabled:opacity-50"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>{actionLoading === `analyze-cust-${cust.id}` ? 'Đang chạy...' : 'Phân tích AI'}</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      {total > DEFAULT_PAGE_SIZE && (
        <PaginationBar
          page={page}
          pageSize={DEFAULT_PAGE_SIZE}
          totalItems={total}
          onPageChange={nextPage => {
            void loadCustomers(nextPage, searchQuery);
          }}
          variant="dark"
        />
      )}

      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
          <div className="bg-slate-900 border border-slate-800 max-w-2xl w-full rounded-2xl shadow-2xl p-6 overflow-y-auto max-h-[90vh] space-y-6">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-lg font-bold text-white flex items-center gap-1.5">
                <Users className="w-5 h-5 text-rose-500" /> {editingCustomerId ? 'Sửa khách hàng CRM' : 'Thêm khách hàng CRM mới'}
              </h3>
              <button
                type="button"
                onClick={() => {
                  setShowAddModal(false);
                  setEditingCustomerId(null);
                }}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleAddCustomer} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Họ và tên khách hàng</label>
                  <input
                    type="text"
                    required
                    value={newCustomerForm.name}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, name: e.target.value })}
                    placeholder="Nguyễn Văn A"
                    className="w-full bg-slate-950 border border-slate-800 focus:border-rose-500 rounded-xl px-4 py-2.5 text-xs text-slate-200 focus:outline-none"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Số điện thoại</label>
                  <input
                    type="text"
                    required
                    value={newCustomerForm.phone}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, phone: e.target.value })}
                    placeholder="e.g. 09xxxxxxxx"
                    className="w-full bg-slate-950 border border-slate-800 focus:border-rose-500 rounded-xl px-4 py-2.5 text-xs text-slate-200 focus:outline-none"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Địa chỉ Email</label>
                  <input
                    type="email"
                    value={newCustomerForm.email}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, email: e.target.value })}
                    placeholder="optional@gmail.com"
                    className="w-full bg-slate-950 border border-slate-800 focus:border-rose-500 rounded-xl px-4 py-2.5 text-xs text-slate-200 focus:outline-none"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Kênh tìm đến (Source)</label>
                  <select
                    value={newCustomerForm.source}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, source: e.target.value })}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-200"
                  >
                    <option value="facebook">Facebook Ads/Page</option>
                    <option value="zalo">Zalo OA/Inbox</option>
                    <option value="tiktok">TikTok Video Comments</option>
                    <option value="website">Website Form/Chat</option>
                    <option value="referral">Môi giới / Giới thiệu</option>
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Ngân sách tài chính tối đa (Tỷ VND)</label>
                  <input
                    type="number"
                    step="0.1"
                    required
                    value={newCustomerForm.budget}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, budget: e.target.value })}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-200"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Khu vực địa lý chăm sóc</label>
                  <input
                    type="text"
                    required
                    value={newCustomerForm.interested_area}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, interested_area: e.target.value })}
                    placeholder="e.g. Hòa Xuân, Cẩm Lệ"
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-200"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Loại hình sản phẩm quan tâm</label>
                  <select
                    value={newCustomerForm.property_type}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, property_type: e.target.value })}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-200 animate-none"
                  >
                    {PROPERTY_TYPE_OPTIONS.map(option => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="block text-2xs font-semibold text-slate-400">Trạng thái khách hàng</label>
                  <select
                    value={newCustomerForm.status}
                    onChange={e => setNewCustomerForm({ ...newCustomerForm, status: e.target.value })}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-200"
                  >
                    <option value="new">NEW (Khách mới tinh hỏi thăm)</option>
                    <option value="warm">WARM (Có nhu cầu, đang phân vân)</option>
                    <option value="hot">HOT (Thiện chí cọc, tiền sẵn sàng)</option>
                    {editingCustomerId && (
                      <>
                        <option value="closed">CLOSED (Đã chốt)</option>
                        <option value="lost">LOST (Không còn nhu cầu)</option>
                      </>
                    )}
                  </select>
                </div>
              </div>

              <div className="space-y-1">
                <label className="block text-2xs font-semibold text-slate-400">Ghi chú sâu về nhu cầu cụ thể</label>
                <textarea
                  rows={3}
                  value={newCustomerForm.notes}
                  onChange={e => setNewCustomerForm({ ...newCustomerForm, notes: e.target.value })}
                  placeholder="Khách cần hướng Đông Nam, lòng đường trên 7m5..."
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
                />
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => {
                    setShowAddModal(false);
                    setEditingCustomerId(null);
                  }}
                  className="bg-slate-950 hover:bg-slate-800 text-slate-400 text-xs px-4 py-2 rounded-xl border border-slate-800"
                >
                  Bỏ qua
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs px-5 py-2 rounded-xl transition-all shadow-md shadow-rose-600/10 disabled:opacity-50"
                >
                  {saving ? 'Đang lưu…' : editingCustomerId ? 'Lưu thay đổi' : 'Tạo khách hàng'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
