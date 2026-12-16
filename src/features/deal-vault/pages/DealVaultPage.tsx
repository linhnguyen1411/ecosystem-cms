import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ExternalLink, Plus, RefreshCw, Save, Trash2, X } from 'lucide-react';
import {
  createAssignment,
  createCart,
  deleteAssignment,
  deleteCart,
  fetchDealWidget,
  getDealHistory,
  getDealProviders,
  getDealSummary,
  getDealTaxonomy,
  getPlacementEmbed,
  importDeals,
  listAssignments,
  listCarts,
  listDeals,
  listPlacements,
  probeShopee,
  syncDealProvider,
  updateCart,
  updateDeal,
  type Deal,
  type DealAssignment,
  type DealCart,
  type DealEmbed,
  type DealPlacement,
  type DealProviderStatus,
  type DealSummary,
  type DealWidgetPayload,
} from '../services/dealVaultApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

const input =
  'w-full rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-xs text-white outline-none focus:border-rose-500/60';
const label = 'text-[11px] font-semibold text-slate-400';
const btn =
  'inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white disabled:opacity-50';
const btnPrimary =
  'inline-flex items-center gap-1 rounded-lg bg-rose-500 px-2.5 py-1.5 text-[11px] font-bold text-white hover:bg-rose-600 disabled:opacity-50';

const SERVICES = [
  { value: 'bds', label: 'BĐS' },
  { value: 'varena', label: 'V-Arena' },
  { value: 'farm', label: 'Nông Sản Xanh' },
  { value: 'iqkids', label: 'IQ Kids' },
];
const SHOP_TYPES = [
  { value: 'mall', label: 'Mall' },
  { value: 'preferred', label: 'Preferred' },
  { value: 'shop', label: 'Shop thường' },
  { value: 'unknown', label: 'Không rõ' },
];

function serviceLabel(value?: string | null) {
  return SERVICES.find(item => item.value === value)?.label || value || '—';
}
function money(value?: number | null) {
  if (value === null || value === undefined) return '—';
  return `${Number(value).toLocaleString('vi-VN')}đ`;
}
function dateShort(value?: string | null) {
  if (!value) return '—';
  return value.replace('T', ' ').replace('Z', '').slice(0, 16);
}
function numOrUndef(value: string): number | undefined {
  if (value.trim() === '') return undefined;
  const n = Number(value);
  return Number.isFinite(n) ? n : undefined;
}

function statusColor(status: string) {
  if (status === 'visible' || status === 'available' || status === 'permission_verified' || status === 'configured' || status === 'synced') {
    return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300';
  }
  if (status === 'hidden' || status === 'permission_error' || status === 'sync_error') {
    return 'border-rose-500/40 bg-rose-500/10 text-rose-300';
  }
  return 'border-amber-500/40 bg-amber-500/10 text-amber-300';
}

export default function DealVaultPage({ onNotify }: { onNotify: Notify }) {
  const [summary, setSummary] = useState<DealSummary | null>(null);
  const [providers, setProviders] = useState<DealProviderStatus | null>(null);
  const [placements, setPlacements] = useState<DealPlacement[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [warnings, setWarnings] = useState<Array<{ deal_id: string; name: string; reasons: string[] }>>([]);
  const [carts, setCarts] = useState<DealCart[]>([]);
  const [assignments, setAssignments] = useState<DealAssignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');

  const [showImport, setShowImport] = useState(false);
  const [importService, setImportService] = useState('bds');
  const [importCategories, setImportCategories] = useState<string[]>([]);
  const [form, setForm] = useState({
    name: '',
    product_id: '',
    shop_id: '',
    shop_name: '',
    shop_type: 'shop',
    affiliate_link: '',
    image: '',
    current_price: '',
    original_price: '',
    commission_percent: '',
    sales: '',
    rating: '',
    stock: '',
    category: '',
    promo_expires_at: '',
  });

  const [filters, setFilters] = useState({
    service_key: '',
    category: '',
    keyword: '',
    min_discount: '',
    min_commission: '',
    min_price: '',
    max_price: '',
    min_sales: '',
    min_rating: '',
    shop_type: 'all',
    in_stock: false,
    expiring_soon: false,
    visible_only: false,
    sort: 'score',
  });

  const [selectedCartId, setSelectedCartId] = useState('');
  const [newCart, setNewCart] = useState({ service_key: 'bds', name: '', note: '' });
  const [assignmentForm, setAssignmentForm] = useState({
    placement_code: 'bds:trang-chinh',
    cart_id: '',
    starts_at: '',
    ends_at: '',
  });
  const [previewPlacement, setPreviewPlacement] = useState('bds:trang-chinh');
  const [preview, setPreview] = useState<DealWidgetPayload | null>(null);
  const [embed, setEmbed] = useState<DealEmbed | null>(null);
  const [historyDeal, setHistoryDeal] = useState<string | null>(null);
  const [historyRows, setHistoryRows] = useState<Array<Record<string, unknown>>>([]);
  const [syncForm, setSyncForm] = useState({ service_key: 'bds', provider: 'shopee' });

  const selectedCart = useMemo(
    () => carts.find(cart => cart.id === selectedCartId) || null,
    [carts, selectedCartId],
  );

  const loadDeals = useCallback(async () => {
    try {
      const data = await listDeals({
        ...filters,
        min_discount: filters.min_discount || undefined,
        min_commission: filters.min_commission || undefined,
        min_price: filters.min_price || undefined,
        max_price: filters.max_price || undefined,
        min_sales: filters.min_sales || undefined,
        min_rating: filters.min_rating || undefined,
        shop_type: filters.shop_type === 'all' ? undefined : filters.shop_type,
        in_stock: filters.in_stock ? 1 : undefined,
        expiring_soon: filters.expiring_soon ? 1 : undefined,
        visible_only: filters.visible_only ? 1 : undefined,
      });
      setDeals(data.deals);
      setWarnings(data.warnings || []);
    } catch (error: any) {
      onNotify(error.message || 'Không tải được kho deal.', 'error');
    }
  }, [filters, onNotify]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [summaryData, providerData, placementRows, cartData, assignmentData] = await Promise.all([
        getDealSummary(),
        getDealProviders(),
        listPlacements(),
        listCarts(),
        listAssignments(),
      ]);
      setSummary(summaryData);
      setProviders(providerData);
      setPlacements(placementRows);
      setCarts(cartData.carts || []);
      setAssignments(assignmentData.assignments || []);
      setSelectedCartId(current => current || cartData.carts?.[0]?.id || '');
    } catch (error: any) {
      onNotify(error.message || 'Không tải được dữ liệu kho deal.', 'error');
    } finally {
      setLoading(false);
    }
    await loadDeals();
  }, [loadDeals, onNotify]);

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    let alive = true;
    getDealTaxonomy(importService)
      .then(data => {
        if (alive) setImportCategories(data.categories || []);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [importService]);

  const loadPreview = useCallback(async () => {
    if (!previewPlacement) return;
    try {
      const [widgetData, embedData] = await Promise.all([
        fetchDealWidget(previewPlacement),
        getPlacementEmbed(previewPlacement),
      ]);
      setPreview(widgetData);
      setEmbed(embedData);
    } catch (error: any) {
      onNotify(error.message || 'Không tải được xem trước widget.', 'error');
    }
  }, [previewPlacement, onNotify]);

  useEffect(() => {
    void loadPreview();
  }, [loadPreview]);

  const submitImport = async () => {
    if (!form.name.trim() || !form.product_id.trim() || !form.shop_id.trim() || !form.affiliate_link.trim()) {
      onNotify('Cần tên, product_id, shop_id và link affiliate thật.', 'error');
      return;
    }
    if (form.current_price.trim() === '') {
      onNotify('Cần giá hiện tại thật từ nguồn.', 'error');
      return;
    }
    setBusy('import');
    try {
      const item: Record<string, unknown> = {
        name: form.name.trim(),
        product_id: form.product_id.trim(),
        shop_id: form.shop_id.trim(),
        shop_name: form.shop_name.trim(),
        shop_type: form.shop_type,
        affiliate_link: form.affiliate_link.trim(),
        image: form.image.trim(),
        current_price: numOrUndef(form.current_price),
        original_price: numOrUndef(form.original_price),
        commission_percent: numOrUndef(form.commission_percent),
        sales: numOrUndef(form.sales),
        rating: numOrUndef(form.rating),
        stock: numOrUndef(form.stock),
        category: form.category,
        promo_expires_at: form.promo_expires_at ? new Date(form.promo_expires_at).toISOString() : undefined,
      };
      const result = await importDeals({ service_key: importService, source: 'manual', items: [item] });
      onNotify(`Đã nhập thủ công: ${result.created} mới, ${result.updated} cập nhật.`, 'success');
      setForm(prev => ({
        ...prev,
        name: '',
        product_id: '',
        shop_id: '',
        affiliate_link: '',
        image: '',
        current_price: '',
        original_price: '',
        commission_percent: '',
        sales: '',
        rating: '',
        stock: '',
        promo_expires_at: '',
      }));
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không nhập được deal.', 'error');
    } finally {
      setBusy('');
    }
  };

  const patchDeal = async (deal: Deal, payload: Record<string, unknown>, message: string) => {
    try {
      await updateDeal(deal.id, payload);
      onNotify(message, 'success');
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không cập nhật được deal.', 'error');
    }
  };

  const addDealToCart = async (deal: Deal) => {
    if (!selectedCart) {
      onNotify('Chọn hoặc tạo một giỏ deal trước.', 'error');
      return;
    }
    if (selectedCart.service_key !== deal.service_key) {
      onNotify('Deal không cùng dịch vụ với giỏ đang chọn.', 'error');
      return;
    }
    if (selectedCart.deal_ids.includes(deal.id)) {
      onNotify('Deal đã có trong giỏ.', 'info');
      return;
    }
    try {
      await updateCart(selectedCart.id, { deal_ids: [...selectedCart.deal_ids, deal.id] });
      onNotify('Đã thêm deal vào giỏ.', 'success');
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không thêm được deal vào giỏ.', 'error');
    }
  };

  const toggleHistory = async (dealId: string) => {
    if (historyDeal === dealId) {
      setHistoryDeal(null);
      return;
    }
    try {
      const data = await getDealHistory(dealId);
      setHistoryDeal(dealId);
      setHistoryRows(data.history || []);
    } catch (error: any) {
      onNotify(error.message || 'Không tải được lịch sử giá.', 'error');
    }
  };

  const createNewCart = async () => {
    if (!newCart.name.trim()) {
      onNotify('Nhập tên giỏ deal.', 'error');
      return;
    }
    try {
      const created = await createCart({
        service_key: newCart.service_key,
        name: newCart.name.trim(),
        note: newCart.note.trim(),
        deal_ids: [],
      });
      setNewCart({ service_key: 'bds', name: '', note: '' });
      setSelectedCartId(created.id);
      onNotify('Đã tạo giỏ deal.', 'success');
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không tạo được giỏ deal.', 'error');
    }
  };

  const moveDealInCart = async (cart: DealCart, index: number, direction: -1 | 1) => {
    const next = [...cart.deal_ids];
    const target = index + direction;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    try {
      await updateCart(cart.id, { deal_ids: next });
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không sắp xếp được giỏ.', 'error');
    }
  };

  const removeDealFromCart = async (cart: DealCart, dealId: string) => {
    try {
      await updateCart(cart.id, { deal_ids: cart.deal_ids.filter(id => id !== dealId) });
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không gỡ được deal khỏi giỏ.', 'error');
    }
  };

  const saveCartSchedule = async (cart: DealCart, patch: Record<string, unknown>) => {
    try {
      await updateCart(cart.id, patch);
      onNotify('Đã cập nhật giỏ deal.', 'success');
      await loadAll();
      await loadPreview();
    } catch (error: any) {
      onNotify(error.message || 'Không cập nhật được giỏ.', 'error');
    }
  };

  const submitAssignment = async () => {
    if (!assignmentForm.cart_id) {
      onNotify('Chọn giỏ deal cần gán vào vị trí.', 'error');
      return;
    }
    try {
      await createAssignment({
        placement_code: assignmentForm.placement_code,
        cart_id: assignmentForm.cart_id,
        starts_at: assignmentForm.starts_at ? new Date(assignmentForm.starts_at).toISOString() : undefined,
        ends_at: assignmentForm.ends_at ? new Date(assignmentForm.ends_at).toISOString() : undefined,
      });
      onNotify('Đã gán giỏ vào vị trí hiển thị.', 'success');
      setAssignmentForm(prev => ({ ...prev, starts_at: '', ends_at: '' }));
      await loadAll();
      await loadPreview();
    } catch (error: any) {
      onNotify(error.message || 'Không gán được vị trí.', 'error');
    }
  };

  const runProbe = async () => {
    setBusy('probe');
    try {
      const result = await probeShopee();
      onNotify(
        result.permission_verified
          ? 'Shopee Affiliate API đã xác minh quyền đọc.'
          : `Shopee: ${result.status}${result.missing_env?.length ? ` (thiếu ${result.missing_env.join(', ')})` : ''}`,
        result.permission_verified ? 'success' : 'info',
      );
      setProviders(await getDealProviders());
    } catch (error: any) {
      onNotify(error.message || 'Không kiểm tra được quyền Shopee.', 'error');
    } finally {
      setBusy('');
    }
  };

  const runSync = async () => {
    setBusy('sync');
    try {
      const result = await syncDealProvider(syncForm);
      onNotify(String(result.message || `Đồng bộ: ${result.status}`), result.status === 'synced' ? 'success' : 'info');
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không đồng bộ được nguồn.', 'error');
    } finally {
      setBusy('');
    }
  };

  if (loading) {
    return <div className="p-4 text-sm text-slate-400">Đang tải kho deal…</div>;
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
        <div>
          <h2 className="text-base font-bold text-white">Kho deal & vị trí hiển thị affiliate</h2>
          <p className="mt-0.5 text-[11px] text-slate-400">
            {summary
              ? `${summary.total_deals} deal · ${summary.total_carts} giỏ · ${summary.total_assignments} lịch gán · tự ẩn sau ${summary.max_age_hours}h · ${warnings.length} cảnh báo`
              : 'Chưa có dữ liệu'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button type="button" className={btnPrimary} onClick={() => setShowImport(v => !v)}>
            <Plus className="h-3.5 w-3.5" /> {showImport ? 'Đóng nhập tay' : 'Nhập thủ công'}
          </button>
          <button type="button" className={btn} onClick={() => void loadAll()}>
            <RefreshCw className="h-3.5 w-3.5" /> Tải lại
          </button>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">Nguồn dữ liệu (không bịa sản phẩm)</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            <select
              className={input}
              value={syncForm.service_key}
              onChange={e => setSyncForm(prev => ({ ...prev, service_key: e.target.value }))}
            >
              {SERVICES.map(item => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
            <select
              className={input}
              value={syncForm.provider}
              onChange={e => setSyncForm(prev => ({ ...prev, provider: e.target.value }))}
            >
              <option value="shopee">Shopee Affiliate Open API</option>
              <option value="accesstrade">ACCESSTRADE</option>
            </select>
            <button type="button" className={btn} disabled={busy === 'sync'} onClick={() => void runSync()}>
              {busy === 'sync' ? 'Đang đồng bộ…' : 'Đồng bộ thử'}
            </button>
            <button type="button" className={btn} disabled={busy === 'probe'} onClick={() => void runProbe()}>
              {busy === 'probe' ? 'Đang kiểm tra…' : 'Kiểm tra quyền Shopee'}
            </button>
          </div>
        </div>
        {providers && (
          <>
            <p className="text-[11px] text-amber-300/90">{providers.message}</p>
            <div className="grid gap-2 md:grid-cols-3">
              {providers.providers.map(item => (
                <div key={item.provider} className="rounded-xl border border-slate-800 bg-slate-950/40 p-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase text-slate-200">{item.provider}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${statusColor(item.status)}`}>
                      {item.status}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-slate-400">{item.message || item.note || '—'}</p>
                  {item.missing_env && item.missing_env.length > 0 && (
                    <p className="mt-1 break-all font-mono text-[10px] text-slate-500">
                      Thiếu env: {item.missing_env.join(', ')}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      {showImport && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <h3 className="text-sm font-bold text-white">Nhập thủ công sản phẩm/link affiliate thật</h3>
          <p className="text-[11px] text-slate-400">
            Chỉ nhập dữ liệu thật do bạn cung cấp từ Shopee/ACCESSTRADE; hệ thống không tự điền giá/hoa hồng.
          </p>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className={label}>Dịch vụ</label>
              <select className={input} value={importService} onChange={e => setImportService(e.target.value)}>
                {SERVICES.map(item => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className={label}>Tên sản phẩm</label>
              <input className={input} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
            </div>
            <div>
              <label className={label}>Danh mục</label>
              <select className={input} value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>
                <option value="">— Chọn danh mục —</option>
                {importCategories.map(item => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
            </div>
            <div>
              <label className={label}>Product ID</label>
              <input className={input} value={form.product_id} onChange={e => setForm({ ...form, product_id: e.target.value })} />
            </div>
            <div>
              <label className={label}>Shop ID</label>
              <input className={input} value={form.shop_id} onChange={e => setForm({ ...form, shop_id: e.target.value })} />
            </div>
            <div>
              <label className={label}>Tên shop</label>
              <input className={input} value={form.shop_name} onChange={e => setForm({ ...form, shop_name: e.target.value })} />
            </div>
            <div>
              <label className={label}>Loại shop</label>
              <select className={input} value={form.shop_type} onChange={e => setForm({ ...form, shop_type: e.target.value })}>
                {SHOP_TYPES.map(item => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className={label}>Link affiliate thật</label>
              <input className={input} value={form.affiliate_link} onChange={e => setForm({ ...form, affiliate_link: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label className={label}>Ảnh (URL)</label>
              <input className={input} value={form.image} onChange={e => setForm({ ...form, image: e.target.value })} />
            </div>
            <div>
              <label className={label}>Giá hiện tại</label>
              <input className={input} inputMode="numeric" value={form.current_price} onChange={e => setForm({ ...form, current_price: e.target.value })} />
            </div>
            <div>
              <label className={label}>Giá gốc</label>
              <input className={input} inputMode="numeric" value={form.original_price} onChange={e => setForm({ ...form, original_price: e.target.value })} />
            </div>
            <div>
              <label className={label}>Hoa hồng %</label>
              <input className={input} inputMode="decimal" value={form.commission_percent} onChange={e => setForm({ ...form, commission_percent: e.target.value })} />
            </div>
            <div>
              <label className={label}>Lượt bán</label>
              <input className={input} inputMode="numeric" value={form.sales} onChange={e => setForm({ ...form, sales: e.target.value })} />
            </div>
            <div>
              <label className={label}>Đánh giá (0-5)</label>
              <input className={input} inputMode="decimal" value={form.rating} onChange={e => setForm({ ...form, rating: e.target.value })} />
            </div>
            <div>
              <label className={label}>Tồn kho</label>
              <input className={input} inputMode="numeric" value={form.stock} onChange={e => setForm({ ...form, stock: e.target.value })} />
            </div>
            <div>
              <label className={label}>Hết hạn promo</label>
              <input className={input} type="datetime-local" value={form.promo_expires_at} onChange={e => setForm({ ...form, promo_expires_at: e.target.value })} />
            </div>
          </div>
          <button type="button" className={btnPrimary} disabled={busy === 'import'} onClick={() => void submitImport()}>
            <Save className="h-3.5 w-3.5" /> {busy === 'import' ? 'Đang lưu…' : 'Lưu deal thật'}
          </button>
        </div>
      )}

      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">Bộ lọc deal</h3>
          {warnings.length > 0 && (
            <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
              {warnings.length} deal bị ẩn/cảnh báo
            </span>
          )}
        </div>
        <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <select className={input} value={filters.service_key} onChange={e => setFilters({ ...filters, service_key: e.target.value })}>
            <option value="">Tất cả dịch vụ</option>
            {SERVICES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <input className={input} placeholder="Từ khóa" value={filters.keyword} onChange={e => setFilters({ ...filters, keyword: e.target.value })} />
          <input className={input} placeholder="Danh mục" value={filters.category} onChange={e => setFilters({ ...filters, category: e.target.value })} />
          <input className={input} placeholder="Giảm tối thiểu %" value={filters.min_discount} onChange={e => setFilters({ ...filters, min_discount: e.target.value })} />
          <input className={input} placeholder="HH tối thiểu %" value={filters.min_commission} onChange={e => setFilters({ ...filters, min_commission: e.target.value })} />
          <select className={input} value={filters.shop_type} onChange={e => setFilters({ ...filters, shop_type: e.target.value })}>
            <option value="all">Mọi loại shop</option>
            {SHOP_TYPES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <input className={input} placeholder="Giá từ" value={filters.min_price} onChange={e => setFilters({ ...filters, min_price: e.target.value })} />
          <input className={input} placeholder="Giá đến" value={filters.max_price} onChange={e => setFilters({ ...filters, max_price: e.target.value })} />
          <input className={input} placeholder="Lượt bán từ" value={filters.min_sales} onChange={e => setFilters({ ...filters, min_sales: e.target.value })} />
          <input className={input} placeholder="Rating từ" value={filters.min_rating} onChange={e => setFilters({ ...filters, min_rating: e.target.value })} />
          <select className={input} value={filters.sort} onChange={e => setFilters({ ...filters, sort: e.target.value })}>
            <option value="score">Xếp hạng điểm deal</option>
            <option value="discount">Giảm giá nhiều</option>
            <option value="commission">Hoa hồng cao</option>
            <option value="price_asc">Giá thấp</option>
            <option value="price_desc">Giá cao</option>
            <option value="sales">Bán chạy</option>
            <option value="rating">Đánh giá cao</option>
            <option value="newest">Mới cập nhật</option>
          </select>
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-300">
            <label className="inline-flex items-center gap-1">
              <input type="checkbox" checked={filters.in_stock} onChange={e => setFilters({ ...filters, in_stock: e.target.checked })} /> Còn hàng
            </label>
            <label className="inline-flex items-center gap-1">
              <input type="checkbox" checked={filters.expiring_soon} onChange={e => setFilters({ ...filters, expiring_soon: e.target.checked })} /> Sắp hết hạn
            </label>
            <label className="inline-flex items-center gap-1">
              <input type="checkbox" checked={filters.visible_only} onChange={e => setFilters({ ...filters, visible_only: e.target.checked })} /> Chỉ đang hiển thị
            </label>
          </div>
        </div>
        <button type="button" className={btnPrimary} onClick={() => void loadDeals()}>Áp dụng lọc</button>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">Deal ({deals.length})</h3>
          <div className="flex items-center gap-1.5">
            <span className={label}>Giỏ nhận deal:</span>
            <select className={input} value={selectedCartId} onChange={e => setSelectedCartId(e.target.value)}>
              <option value="">— Chọn giỏ —</option>
              {carts.map(cart => (
                <option key={cart.id} value={cart.id}>{serviceLabel(cart.service_key)} · {cart.name}</option>
              ))}
            </select>
          </div>
        </div>
        {deals.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-700 p-3 text-xs text-slate-500">
            Chưa có deal thật nào khớp bộ lọc. Nhập thủ công hoặc chờ quyền Shopee/ACCESSTRADE.
          </p>
        ) : (
          <div className="space-y-2">
            {deals.map(deal => (
              <div key={deal.id} className="rounded-xl border border-slate-800 bg-slate-950/40 p-2">
                <div className="flex flex-wrap items-start gap-2">
                  {deal.image && (
                    <img src={deal.image} alt="" className="h-12 w-12 rounded-lg object-cover" loading="lazy" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-xs font-bold text-white">{deal.name}</span>
                      <span className="rounded-full border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                        {serviceLabel(deal.service_key)}
                      </span>
                      <span className={`rounded-full border px-1.5 py-0.5 text-[10px] font-semibold ${statusColor(deal.status)}`}>
                        {deal.status}
                      </span>
                      <span className="rounded-full border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                        {deal.source}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-300">
                      <span className="font-bold text-rose-300">{money(deal.current_price)}</span>
                      <span className="text-slate-500 line-through">{money(deal.original_price)}</span>
                      <span>Giảm {deal.discount_percent ?? 0}%</span>
                      <span>HH {deal.commission_percent != null ? `${deal.commission_percent}%` : '—'}</span>
                      <span>Ước tính {money(deal.estimated_commission)}</span>
                      <span>Bán {deal.sales ?? '—'}</span>
                      <span>★ {deal.rating ?? '—'}</span>
                      <span>Kho {deal.stock ?? '—'}</span>
                      <span>{deal.shop_name || deal.shop_id} ({deal.shop_type})</span>
                      <span>Đồng bộ {dateShort(deal.sync_time)}</span>
                    </div>
                    {deal.hidden_reasons.length > 0 && (
                      <p className="mt-1 text-[11px] text-amber-300/90">
                        Cảnh báo ẩn: {deal.hidden_reasons.join(' · ')}
                      </p>
                    )}
                    <p className="mt-1 text-[11px] text-slate-500" title={deal.score_reasons.join('; ')}>
                      Điểm deal <b className="text-slate-200">{deal.score}</b>: {deal.score_reasons.slice(0, 3).join(' · ')}
                      {deal.score_reasons.length > 3 ? '…' : ''}
                    </p>
                    {historyDeal === deal.id && (
                      <div className="mt-1 max-h-32 overflow-auto rounded-lg border border-slate-800 p-1.5 text-[10px] text-slate-400">
                        {historyRows.length === 0 ? 'Chưa có lịch sử.' : historyRows.map((row, i) => (
                          <div key={i}>
                            {dateShort(String(row.at || ''))} · giá {money(row.current_price as number)} · kho {String(row.stock ?? '—')} · {String(row.status || '')}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <button type="button" className={btn} onClick={() => void addDealToCart(deal)}>+ Giỏ</button>
                    <button
                      type="button"
                      className={btn}
                      onClick={() => void patchDeal(deal, { enabled: !deal.enabled }, deal.enabled ? 'Đã tạm ẩn deal.' : 'Đã bật lại deal.')}
                    >
                      {deal.enabled ? 'Tạm ẩn' : 'Bật lại'}
                    </button>
                    <button
                      type="button"
                      className={btn}
                      onClick={() => void patchDeal(deal, { link_status: deal.link_status === 'broken' ? 'ok' : 'broken' }, 'Đã cập nhật trạng thái link.')}
                    >
                      {deal.link_status === 'broken' ? 'Link ổn' : 'Link lỗi'}
                    </button>
                    <button type="button" className={btn} onClick={() => void toggleHistory(deal.id)}>Lịch sử</button>
                    <a href={deal.affiliate_link} target="_blank" rel="sponsored nofollow noopener" className={btn}>
                      Link <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="grid gap-3 xl:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <h3 className="text-sm font-bold text-white">Giỏ / bộ sưu tập theo dịch vụ</h3>
          <div className="grid gap-2 sm:grid-cols-4">
            <select className={input} value={newCart.service_key} onChange={e => setNewCart({ ...newCart, service_key: e.target.value })}>
              {SERVICES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
            <input className={input} placeholder="Tên giỏ" value={newCart.name} onChange={e => setNewCart({ ...newCart, name: e.target.value })} />
            <input className={input} placeholder="Ghi chú" value={newCart.note} onChange={e => setNewCart({ ...newCart, note: e.target.value })} />
            <button type="button" className={btnPrimary} onClick={() => void createNewCart()}>Tạo giỏ</button>
          </div>
          {carts.length === 0 && <p className="text-xs text-slate-500">Chưa có giỏ nào.</p>}
          {carts.map(cart => (
            <div key={cart.id} className="rounded-xl border border-slate-800 bg-slate-950/40 p-2 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-bold text-white">
                  {serviceLabel(cart.service_key)} · {cart.name}
                  <span className="ml-1 text-[10px] font-normal text-slate-500">
                    {cart.deal_count} deal · Ước tính HH {money(cart.estimated_commission_total)}
                  </span>
                </div>
                <div className="flex gap-1">
                  <button
                    type="button"
                    className={btn}
                    onClick={() => void saveCartSchedule(cart, { enabled: !cart.enabled })}
                  >
                    {cart.enabled ? 'Đang bật' : 'Đang tắt'}
                  </button>
                  <button
                    type="button"
                    className={btn}
                    onClick={() => {
                      if (window.confirm(`Xóa giỏ "${cart.name}"?`)) {
                        deleteCart(cart.id).then(() => loadAll()).catch((e: any) => onNotify(e.message || 'Không xóa được giỏ.', 'error'));
                      }
                    }}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
              <div className="space-y-1">
                {cart.deals.length === 0 && <p className="text-[11px] text-slate-500">Giỏ trống — bấm “+ Giỏ” ở danh sách deal.</p>}
                {cart.deals.map((deal, index) => (
                  <div key={deal.id} className="flex items-center gap-1 rounded-lg border border-slate-800 px-1.5 py-1 text-[11px]">
                    <span className="w-4 text-slate-500">{index + 1}</span>
                    <span className="min-w-0 flex-1 truncate text-slate-200">{deal.name}</span>
                    <button type="button" className={btn} onClick={() => void moveDealInCart(cart, index, -1)}>↑</button>
                    <button type="button" className={btn} onClick={() => void moveDealInCart(cart, index, 1)}>↓</button>
                    <button type="button" className={btn} onClick={() => void removeDealFromCart(cart, deal.id)}>
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
              <div className="grid gap-1.5 sm:grid-cols-3">
                <label className="text-[10px] text-slate-500">
                  Ghi chú
                  <input
                    className={input}
                    defaultValue={cart.note}
                    onBlur={e => {
                      if (e.target.value !== cart.note) void saveCartSchedule(cart, { note: e.target.value });
                    }}
                  />
                </label>
                <label className="text-[10px] text-slate-500">
                  Bắt đầu
                  <input
                    className={input}
                    type="datetime-local"
                    defaultValue={cart.start_at ? cart.start_at.slice(0, 16) : ''}
                    onBlur={e => {
                      const next = e.target.value ? new Date(e.target.value).toISOString() : null;
                      if (next !== (cart.start_at || null)) void saveCartSchedule(cart, { start_at: next });
                    }}
                  />
                </label>
                <label className="text-[10px] text-slate-500">
                  Kết thúc
                  <input
                    className={input}
                    type="datetime-local"
                    defaultValue={cart.end_at ? cart.end_at.slice(0, 16) : ''}
                    onBlur={e => {
                      const next = e.target.value ? new Date(e.target.value).toISOString() : null;
                      if (next !== (cart.end_at || null)) void saveCartSchedule(cart, { end_at: next });
                    }}
                  />
                </label>
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <h3 className="text-sm font-bold text-white">Vị trí hiển thị (mỗi vị trí 1 giỏ active, có lịch đổi ca)</h3>
          <div className="grid gap-2 sm:grid-cols-4">
            <select
              className={input}
              value={assignmentForm.placement_code}
              onChange={e => setAssignmentForm({ ...assignmentForm, placement_code: e.target.value })}
            >
              {placements.map(item => (
                <option key={item.code} value={item.code}>{item.code} — {item.label}</option>
              ))}
            </select>
            <select
              className={input}
              value={assignmentForm.cart_id}
              onChange={e => setAssignmentForm({ ...assignmentForm, cart_id: e.target.value })}
            >
              <option value="">— Chọn giỏ —</option>
              {carts
                .filter(cart => cart.service_key === placementByCode(placements, assignmentForm.placement_code)?.service_key)
                .map(cart => (
                  <option key={cart.id} value={cart.id}>{cart.name}</option>
                ))}
            </select>
            <input className={input} type="datetime-local" title="Bắt đầu" value={assignmentForm.starts_at} onChange={e => setAssignmentForm({ ...assignmentForm, starts_at: e.target.value })} />
            <div className="flex gap-1">
              <input className={input} type="datetime-local" title="Kết thúc" value={assignmentForm.ends_at} onChange={e => setAssignmentForm({ ...assignmentForm, ends_at: e.target.value })} />
              <button type="button" className={btnPrimary} onClick={() => void submitAssignment()}>Gán</button>
            </div>
          </div>
          {assignments.length === 0 && <p className="text-xs text-slate-500">Chưa có lịch gán vị trí.</p>}
          {assignments.map(row => (
            <div key={row.id} className="flex flex-wrap items-center justify-between gap-1 rounded-lg border border-slate-800 bg-slate-950/40 px-2 py-1.5 text-[11px]">
              <span className="font-mono text-slate-300">{row.placement_code}</span>
              <span className="text-slate-400">
                {carts.find(cart => cart.id === row.cart_id)?.name || row.cart_id}
              </span>
              <span className="text-slate-500">
                {row.starts_at ? dateShort(row.starts_at) : '∞'} → {row.ends_at ? dateShort(row.ends_at) : '∞'}
              </span>
              <button
                type="button"
                className={btn}
                onClick={() => {
                  deleteAssignment(row.id).then(() => { onNotify('Đã gỡ lịch gán.', 'success'); return loadAll(); }).catch((e: any) => onNotify(e.message || 'Không gỡ được lịch.', 'error'));
                }}
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">Xem trước trang vệ tinh mô phỏng + mã nhúng</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            <select className={input} value={previewPlacement} onChange={e => setPreviewPlacement(e.target.value)}>
              {placements.map(item => (
                <option key={item.code} value={item.code}>{item.code}</option>
              ))}
            </select>
            <button type="button" className={btn} onClick={() => void loadPreview()}>
              <RefreshCw className="h-3 w-3" /> Tải xem trước
            </button>
          </div>
        </div>
        <div className="grid gap-3 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-700 bg-white p-3 text-slate-900">
            <div className="mb-2 flex items-center justify-between border-b border-slate-200 pb-2">
              <span className="text-xs font-black">TRANG VỆ TINH MÔ PHỎNG</span>
              <span className="text-[10px] text-slate-500">{previewPlacement}</span>
            </div>
            <div className="mb-2 h-3 w-2/3 rounded bg-slate-200" />
            <div className="mb-3 h-2 w-full rounded bg-slate-100" />
            <div className="rounded-xl border border-slate-200 p-2">
              {preview?.items?.length ? (
                <div className="space-y-2">
                  <p className="text-[11px] font-bold text-slate-700">{preview.cart?.name}</p>
                  {preview.items.map(item => (
                    <a
                      key={item.id}
                      href={item.click_url}
                      target="_blank"
                      rel={item.rel}
                      className="flex items-center gap-2 rounded-lg border border-slate-200 p-2 no-underline"
                    >
                      {item.image && <img src={item.image} alt="" className="h-12 w-12 rounded object-cover" />}
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[11px] font-semibold text-slate-900">{item.name}</span>
                        <span className="block text-[11px] font-bold text-red-600">
                          {money(item.current_price)}{' '}
                          <span className="text-[10px] font-normal text-slate-400 line-through">{money(item.original_price)}</span>
                        </span>
                        <span className="block text-[10px] text-slate-500">
                          {item.affiliate_disclosure} · {item.rel}
                        </span>
                      </span>
                    </a>
                  ))}
                  <p className="text-[10px] leading-relaxed text-slate-500">{preview.disclosure}</p>
                </div>
              ) : (
                <p className="text-[11px] text-slate-500">{preview?.empty_state?.message || 'Chưa có widget.'}</p>
              )}
            </div>
          </div>
          <div className="space-y-2">
            <label className={label}>Mã nhúng (dán 1 lần vào trang vệ tinh)</label>
            <textarea className={`${input} h-28 font-mono`} readOnly value={embed?.embed_html || ''} />
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                className={btn}
                onClick={() => {
                  if (!embed?.embed_html) return;
                  navigator.clipboard?.writeText(embed.embed_html).then(
                    () => onNotify('Đã copy mã nhúng.', 'success'),
                    () => onNotify('Không copy được tự động; hãy chọn và copy thủ công.', 'info'),
                  );
                }}
              >
                Copy mã nhúng
              </button>
              <a className={btn} href={embed?.api_url || '#'} target="_blank" rel="noopener noreferrer">
                Mở API widget <ExternalLink className="h-3 w-3" />
              </a>
            </div>
            <p className={label}>API dùng theo placement</p>
            <input className={`${input} font-mono`} readOnly value={embed?.api_url || ''} />
            <p className="text-[11px] text-slate-400">{embed?.note || ''}</p>
            {preview && (
              <p className="text-[10px] text-slate-500">
                Cache TTL {preview.cache_ttl_seconds}s · tạo lúc {dateShort(preview.generated_at)}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function placementByCode(placements: DealPlacement[], code: string) {
  return placements.find(item => item.code === code);
}
