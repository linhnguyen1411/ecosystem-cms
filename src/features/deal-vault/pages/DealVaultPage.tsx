import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ExternalLink, Plus, RefreshCw, Save, Trash2, X } from 'lucide-react';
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
  type DealProvider,
  type DealProviderStatus,
  type DealSummary,
  type DealWidgetPayload,
} from '../services/dealVaultApi';
import { getServiceReports } from '../../service-cms/services/serviceCmsApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

const input =
  'w-full min-w-0 rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-xs text-white outline-none focus:border-rose-500/60';
const label = 'text-[11px] font-semibold text-slate-400';
const btn =
  'inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:border-rose-500/60 hover:text-white disabled:cursor-not-allowed disabled:opacity-40';
const btnPrimary =
  'inline-flex items-center gap-1 rounded-lg bg-rose-500 px-2.5 py-1.5 text-[11px] font-bold text-white hover:bg-rose-600 disabled:cursor-not-allowed disabled:opacity-40';

const SERVICES = [
  { value: 'houseandlife', label: 'House & Life' },
  { value: 'bds', label: 'BĐS' },
  { value: 'varena', label: 'V-Arena' },
  { value: 'iqkids', label: 'IQ Kids' },
  { value: 'nongsan', label: 'Nông Sản Xanh' },
  { value: 'giaitri', label: 'Giải trí' },
];

const SHOP_TYPES = [
  { value: 'mall', label: 'Mall' },
  { value: 'preferred', label: 'Preferred' },
  { value: 'shop', label: 'Shop thường' },
  { value: 'unknown', label: 'Không rõ' },
];

const SORT_OPTIONS = [
  { value: 'score', label: 'Điểm đề xuất' },
  { value: 'discount', label: 'Giảm giá nhiều' },
  { value: 'commission', label: 'Hoa hồng cao' },
  { value: 'price_asc', label: 'Giá thấp' },
  { value: 'price_desc', label: 'Giá cao' },
  { value: 'sales', label: 'Bán chạy' },
  { value: 'rating', label: 'Đánh giá cao' },
  { value: 'newest', label: 'Mới cập nhật' },
];

function serviceLabel(value?: string | null) {
  return SERVICES.find(item => item.value === value)?.label || value || '—';
}

function num(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function money(value?: number | null) {
  if (value === null || value === undefined) return '—';
  return `${Number(value).toLocaleString('vi-VN')}đ`;
}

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
    hour12: false,
  }).format(date);
}

function numOrUndef(value: string): number | undefined {
  if (value.trim() === '') return undefined;
  const n = Number(value);
  return Number.isFinite(n) ? n : undefined;
}

function providerLabel(item: DealProvider, all: DealProviderStatus | null): string {
  const shopeeVerified = Boolean(all?.providers.find(row => row.provider === 'shopee')?.permission_verified);
  switch (item.status) {
    case 'waiting_credentials':
      return 'Chưa cấp quyền truy cập';
    case 'credentials_present':
      return 'Có thông tin truy cập — chưa xác minh';
    case 'waiting_campaign_approval':
      return 'Chờ duyệt chiến dịch';
    case 'configured':
      return 'Đã cấu hình — chưa xác minh quyền';
    case 'available':
      return 'Nhập thủ công';
    case 'permission_verified':
      return shopeeVerified || item.permission_verified ? 'Đã xác minh quyền đọc' : 'Chưa xác minh quyền';
    case 'permission_error':
      return 'Lỗi xác minh quyền';
    case 'synced':
      return 'Đã đồng bộ';
    case 'waiting_permission':
      return 'Chờ cấp quyền';
    case 'waiting_feed_url':
      return 'Chờ cấu hình nguồn dữ liệu';
    case 'sync_error':
      return 'Lỗi đồng bộ';
    default:
      return item.message && !/env/i.test(item.message) ? item.message : 'Chưa rõ trạng thái';
  }
}

function providerTone(item: DealProvider, all: DealProviderStatus | null): string {
  const labelText = providerLabel(item, all);
  if (labelText === 'Đã xác minh quyền đọc' || labelText === 'Nhập thủ công' || labelText === 'Đã đồng bộ') {
    return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300';
  }
  if (labelText.startsWith('Lỗi')) return 'border-rose-500/40 bg-rose-500/10 text-rose-300';
  return 'border-amber-500/40 bg-amber-500/10 text-amber-300';
}

function providerReason(item: DealProvider): string {
  const raw = String(item.message || item.note || '').trim();
  if (!raw) return '—';
  if (/env|missing|_KEY|_SECRET|_ID|THIẾU/i.test(raw)) {
    return item.provider === 'manual'
      ? 'Nhập sản phẩm/link affiliate thật do quản trị viên cung cấp.'
      : 'Chưa có quyền truy cập thật trên server; không tự tạo deal mẫu.';
  }
  return raw;
}

function groupedPlacements(placements: DealPlacement[], connected: (serviceKey: string) => boolean) {
  return SERVICES.map(service => ({
    service,
    connected: connected(service.value),
    items: placements.filter(item => item.service_key === service.value),
  })).filter(group => group.items.length > 0);
}

export default function DealVaultPage({ onNotify }: { onNotify: Notify }) {
  const [summary, setSummary] = useState<DealSummary | null>(null);
  const [providers, setProviders] = useState<DealProviderStatus | null>(null);
  const [placements, setPlacements] = useState<DealPlacement[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [carts, setCarts] = useState<DealCart[]>([]);
  const [assignments, setAssignments] = useState<DealAssignment[]>([]);
  const [clickBySlug, setClickBySlug] = useState<Record<string, number>>({});
  const [clickStatus, setClickStatus] = useState<'loading' | 'ready' | 'unavailable'>('loading');
  const [totalRealClicks, setTotalRealClicks] = useState(0);
  const [excludedClicks, setExcludedClicks] = useState(0);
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
    service_key: 'all',
    keyword: '',
    category: '',
    sort: 'score',
    visible_only: false,
  });
  const [filterCategories, setFilterCategories] = useState<string[]>([]);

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
  const [showUnconnected, setShowUnconnected] = useState(false);

  const selectedCart = useMemo(
    () => carts.find(cart => cart.id === selectedCartId) || null,
    [carts, selectedCartId],
  );

  const connectedService = useCallback(
    (serviceKey: string) => {
      if (serviceKey === 'bds') return true;
      if ((summary?.by_service?.[serviceKey]?.real || 0) > 0) return true;
      if (carts.some(cart => cart.service_key === serviceKey)) return true;
      if (assignments.some(row => row.service_key === serviceKey)) return true;
      return false;
    },
    [assignments, carts, summary],
  );

  const placementGroups = useMemo(() => groupedPlacements(placements, connectedService), [placements, connectedService]);
  const visiblePlacements = useMemo(
    () =>
      placementGroups
        .filter(group => showUnconnected || group.connected)
        .flatMap(group => group.items),
    [placementGroups, showUnconnected],
  );
  const placementGroupsForSelect = useMemo(
    () => placementGroups.filter(group => showUnconnected || group.connected),
    [placementGroups, showUnconnected],
  );

  const effectiveAssignmentPlacement = useMemo(
    () =>
      visiblePlacements.some(item => item.code === assignmentForm.placement_code)
        ? assignmentForm.placement_code
        : visiblePlacements[0]?.code || '',
    [assignmentForm.placement_code, visiblePlacements],
  );
  const effectivePreviewPlacement = useMemo(
    () =>
      visiblePlacements.some(item => item.code === previewPlacement)
        ? previewPlacement
        : visiblePlacements[0]?.code || '',
    [previewPlacement, visiblePlacements],
  );
  const assignmentPlacement = useMemo(
    () => placements.find(item => item.code === effectiveAssignmentPlacement) || null,
    [effectiveAssignmentPlacement, placements],
  );
  const placementLabelByCode = useMemo(() => {
    const map: Record<string, string> = {};
    placements.forEach(item => {
      map[item.code] = `${serviceLabel(item.service_key)} · ${item.label}`;
    });
    return map;
  }, [placements]);

  const loadClicks = useCallback(async () => {
    setClickStatus('loading');
    try {
      const report = await getServiceReports({ days: 30, service_key: 'all', group_by: 'affiliate_link' });
      const map: Record<string, number> = {};
      for (const row of report.rows || []) {
        const slug = String(row.affiliate_link ?? '');
        if (slug && num(row.affiliate_clicks) > 0) map[slug] = num(row.affiliate_clicks);
      }
      setClickBySlug(map);
      setTotalRealClicks(num(report.totals.affiliate_clicks));
      setExcludedClicks(num(report.totals.smoke_events) + num(report.totals.sample_events));
      setClickStatus('ready');
    } catch {
      setClickBySlug({});
      setClickStatus('unavailable');
    }
  }, []);

  const loadDeals = useCallback(async () => {
    try {
      const data = await listDeals({
        service_key: filters.service_key === 'all' ? undefined : filters.service_key,
        keyword: filters.keyword.trim() || undefined,
        category: filters.category || undefined,
        sort: filters.sort,
        visible_only: filters.visible_only ? 1 : undefined,
      });
      setDeals(data.deals || []);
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
      setSelectedCartId(current =>
        current && (cartData.carts || []).some(cart => cart.id === current)
          ? current
          : cartData.carts?.[0]?.id || '',
      );
    } catch (error: any) {
      onNotify(error.message || 'Không tải được dữ liệu kho deal.', 'error');
    } finally {
      setLoading(false);
    }
    await Promise.all([loadDeals(), loadClicks()]);
  }, [loadClicks, loadDeals, onNotify]);

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    void loadDeals();
  }, [loadDeals]);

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

  useEffect(() => {
    let alive = true;
    const key = filters.service_key === 'all' ? 'bds' : filters.service_key;
    getDealTaxonomy(key)
      .then(data => {
        if (alive) setFilterCategories(data.categories || []);
      })
      .catch(() => {
        if (alive) setFilterCategories([]);
      });
    return () => {
      alive = false;
    };
  }, [filters.service_key]);

  const loadPreview = useCallback(async (code: string) => {
    if (!code) {
      setPreview(null);
      setEmbed(null);
      return;
    }
    try {
      const [widgetData, embedData] = await Promise.all([
        fetchDealWidget(code),
        getPlacementEmbed(code),
      ]);
      setPreview(widgetData);
      setEmbed(embedData);
    } catch (error: any) {
      onNotify(error.message || 'Không tải được xem trước widget.', 'error');
    }
  }, [onNotify]);

  useEffect(() => {
    void loadPreview(effectivePreviewPlacement);
  }, [effectivePreviewPlacement, loadPreview]);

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
        shop_name: '',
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
    if (deal.is_test) {
      onNotify('Deal kiểm thử không được đưa vào giỏ thật.', 'error');
      return;
    }
    if (!deal.is_visible) {
      onNotify('Deal đang bị ẩn, không thể thêm vào giỏ.', 'error');
      return;
    }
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
      setNewCart({ service_key: newCart.service_key, name: '', note: '' });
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

  const submitAssignment = async () => {
    if (!effectiveAssignmentPlacement || !assignmentForm.cart_id) {
      onNotify('Chọn vị trí và giỏ deal cần gán.', 'error');
      return;
    }
    try {
      await createAssignment({
        placement_code: effectiveAssignmentPlacement,
        cart_id: assignmentForm.cart_id,
        starts_at: assignmentForm.starts_at ? new Date(assignmentForm.starts_at).toISOString() : undefined,
        ends_at: assignmentForm.ends_at ? new Date(assignmentForm.ends_at).toISOString() : undefined,
      });
      onNotify('Đã gán giỏ vào vị trí hiển thị.', 'success');
      setAssignmentForm(prev => ({ ...prev, starts_at: '', ends_at: '' }));
      await loadAll();
      await loadPreview(effectivePreviewPlacement);
    } catch (error: any) {
      onNotify(error.message || 'Không gán được vị trí.', 'error');
    }
  };

  const shopeeProvider = providers?.providers.find(item => item.provider === 'shopee') || null;
  const accesstradeProvider = providers?.providers.find(item => item.provider === 'accesstrade') || null;
  const probeDisabledReason = !shopeeProvider
    ? 'Chưa tải được trạng thái nguồn.'
    : shopeeProvider.status === 'waiting_credentials'
      ? 'Chưa cấu hình quyền truy cập Shopee trên server.'
      : '';
  const syncDisabledReason = !providers
    ? 'Chưa tải được trạng thái nguồn.'
    : syncForm.provider === 'shopee'
      ? shopeeProvider?.permission_verified
        ? ''
        : 'Chưa xác minh quyền Shopee — chưa thể đồng bộ.'
      : accesstradeProvider?.status === 'configured'
        ? ''
        : 'Chưa có xác nhận chiến dịch ACCESSTRADE.';

  const runProbe = async () => {
    if (probeDisabledReason) {
      onNotify(probeDisabledReason, 'info');
      return;
    }
    setBusy('probe');
    try {
      const result = await probeShopee();
      onNotify(
        result.permission_verified
          ? 'Shopee đã xác minh quyền đọc.'
          : 'Chưa xác minh được quyền đọc Shopee; chưa đồng bộ.',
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
    if (syncDisabledReason) {
      onNotify(syncDisabledReason, 'info');
      return;
    }
    setBusy('sync');
    try {
      const result = await syncDealProvider(syncForm);
      const message = String(result.message || '');
      onNotify(
        message || (result.status === 'synced' ? 'Đã đồng bộ deal thật.' : 'Chưa đồng bộ được deal thật.'),
        result.status === 'synced' ? 'success' : 'info',
      );
      await loadAll();
    } catch (error: any) {
      onNotify(error.message || 'Không đồng bộ được nguồn.', 'error');
    } finally {
      setBusy('');
    }
  };

  if (loading && !summary) {
    return <div className="p-4 text-sm text-slate-400">Đang tải kho deal…</div>;
  }

  const connectedCartServices = servicesWithCarts(carts);
  const assignableCarts = assignmentPlacement
    ? carts.filter(cart => cart.service_key === assignmentPlacement.service_key)
    : [];
  const clickLabel = (deal: Deal) => {
    if (deal.is_test) return 'Không tính click (deal kiểm thử)';
    if (clickStatus === 'unavailable') return 'Chưa nối dữ liệu click thật';
    if (clickStatus === 'loading') return 'Đang tải click thật…';
    const slug = deal.affiliate_link_slug || '';
    const clicks = slug ? clickBySlug[slug] : undefined;
    if (clicks) return `Click thật 30 ngày: ${clicks}`;
    return totalRealClicks > 0 ? 'Click thật 30 ngày: 0' : 'Chưa có click thật 30 ngày';
  };

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="text-base font-bold text-white">Kho deal & vị trí hiển thị affiliate</h2>
          <p className="mt-0.5 text-[11px] leading-relaxed text-slate-400">
            Một luồng: Kho deal → Giỏ → Vị trí → Xem trước & mã nhúng → Đếm click. Deal kiểm thử không vào giỏ thật và không lên widget.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button type="button" className={btnPrimary} onClick={() => setShowImport(v => !v)}>
            <Plus className="h-3.5 w-3.5" /> {showImport ? 'Đóng nhập tay' : 'Nhập deal thật'}
          </button>
          <button type="button" className={btn} onClick={() => void loadAll()}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Tải lại
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        <SummaryCard label="Deal thật" value={summary?.real_deals ?? 0} tone="text-emerald-300" note="Có thể vào giỏ và widget" />
        <SummaryCard
          label="Deal kiểm thử (loại)"
          value={summary?.test_deals ?? 0}
          tone={summary?.test_deals ? 'text-amber-300' : 'text-slate-300'}
          note="Không tính là deal thật"
        />
        <SummaryCard label="Giỏ / vị trí đã gán" value={`${summary?.total_carts ?? 0} / ${summary?.total_assignments ?? 0}`} />
        <SummaryCard
          label="Click thật 30 ngày"
          value={clickStatus === 'ready' ? totalRealClicks : clickStatus === 'loading' ? '…' : '—'}
          tone="text-rose-300"
          note={
            clickStatus === 'ready'
              ? excludedClicks > 0
                ? `${excludedClicks} sự kiện smoke/mẫu đã loại`
                : 'Chỉ tính click thật'
              : 'Chưa tải được báo cáo click'
          }
        />
      </div>

      {showImport && (
        <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <div>
            <h3 className="text-sm font-bold text-white">Nhập deal thật thủ công</h3>
            <p className="text-[11px] text-slate-400">
              Chỉ nhập sản phẩm/link affiliate thật do bạn cung cấp. Tên chứa test/smoke/staging/sample sẽ tự gắn nhãn kiểm thử và không lên widget.
            </p>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0">
              <label className={label}>Dịch vụ</label>
              <select className={input} value={importService} onChange={e => setImportService(e.target.value)}>
                {SERVICES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </div>
            <div className="min-w-0 sm:col-span-2">
              <label className={label}>Tên sản phẩm</label>
              <input className={input} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Danh mục</label>
              <select className={input} value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>
                <option value="">— Chọn danh mục —</option>
                {importCategories.map(item => <option key={item} value={item}>{item}</option>)}
              </select>
            </div>
            <div className="min-w-0">
              <label className={label}>Product ID</label>
              <input className={input} value={form.product_id} onChange={e => setForm({ ...form, product_id: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Shop ID</label>
              <input className={input} value={form.shop_id} onChange={e => setForm({ ...form, shop_id: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Tên shop</label>
              <input className={input} value={form.shop_name} onChange={e => setForm({ ...form, shop_name: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Loại shop</label>
              <select className={input} value={form.shop_type} onChange={e => setForm({ ...form, shop_type: e.target.value })}>
                {SHOP_TYPES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </div>
            <div className="min-w-0 sm:col-span-2">
              <label className={label}>Link affiliate thật</label>
              <input className={input} value={form.affiliate_link} onChange={e => setForm({ ...form, affiliate_link: e.target.value })} />
            </div>
            <div className="min-w-0 sm:col-span-2">
              <label className={label}>Ảnh (URL)</label>
              <input className={input} value={form.image} onChange={e => setForm({ ...form, image: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Giá hiện tại</label>
              <input className={input} inputMode="numeric" value={form.current_price} onChange={e => setForm({ ...form, current_price: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Giá gốc</label>
              <input className={input} inputMode="numeric" value={form.original_price} onChange={e => setForm({ ...form, original_price: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Hoa hồng %</label>
              <input className={input} inputMode="decimal" value={form.commission_percent} onChange={e => setForm({ ...form, commission_percent: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Lượt bán</label>
              <input className={input} inputMode="numeric" value={form.sales} onChange={e => setForm({ ...form, sales: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Đánh giá (0-5)</label>
              <input className={input} inputMode="decimal" value={form.rating} onChange={e => setForm({ ...form, rating: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Tồn kho</label>
              <input className={input} inputMode="numeric" value={form.stock} onChange={e => setForm({ ...form, stock: e.target.value })} />
            </div>
            <div className="min-w-0">
              <label className={label}>Hết hạn promo</label>
              <input className={input} type="datetime-local" value={form.promo_expires_at} onChange={e => setForm({ ...form, promo_expires_at: e.target.value })} />
            </div>
          </div>
          <button type="button" className={btnPrimary} disabled={busy === 'import'} onClick={() => void submitImport()}>
            <Save className="h-3.5 w-3.5" /> {busy === 'import' ? 'Đang lưu…' : 'Lưu deal thật'}
          </button>
        </div>
      )}

      <section className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">1. Kho deal ({deals.length})</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={label}>Giỏ nhận deal:</span>
            <select
              className={`${input} w-auto max-w-[240px]`}
              value={selectedCartId}
              onChange={e => setSelectedCartId(e.target.value)}
            >
              <option value="">— Chọn giỏ —</option>
              {carts.map(cart => (
                <option key={cart.id} value={cart.id}>
                  {serviceLabel(cart.service_key)} · {cart.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          <select
            className={input}
            value={filters.service_key}
            onChange={e => setFilters({ ...filters, service_key: e.target.value, category: '' })}
          >
            <option value="all">Tất cả dịch vụ</option>
            {SERVICES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <input
            className={input}
            placeholder="Từ khóa"
            value={filters.keyword}
            onChange={e => setFilters({ ...filters, keyword: e.target.value })}
          />
          <select
            className={input}
            value={filters.category}
            disabled={filters.service_key === 'all'}
            title={filters.service_key === 'all' ? 'Chọn dịch vụ để lọc danh mục' : undefined}
            onChange={e => setFilters({ ...filters, category: e.target.value })}
          >
            <option value="">{filters.service_key === 'all' ? 'Chọn dịch vụ để lọc danh mục' : 'Mọi danh mục'}</option>
            {filterCategories.map(item => <option key={item} value={item}>{item}</option>)}
          </select>
          <select
            className={input}
            value={filters.sort}
            onChange={e => setFilters({ ...filters, sort: e.target.value })}
          >
            {SORT_OPTIONS.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <label className="flex items-center gap-1.5 rounded-lg border border-slate-800 px-2 py-1.5 text-[11px] text-slate-300">
            <input
              type="checkbox"
              checked={filters.visible_only}
              onChange={e => setFilters({ ...filters, visible_only: e.target.checked })}
            />
            Chỉ deal đang hiển thị
          </label>
        </div>

        {deals.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-700 p-3 text-xs text-slate-500">
            Chưa có deal thật nào khớp bộ lọc. Nhập deal thật hoặc chờ cấp quyền nguồn affiliate.
          </p>
        ) : (
          <div className="space-y-2">
            {deals.map(deal => {
              const isTest = Boolean(deal.is_test);
              const canAdd =
                !isTest &&
                deal.is_visible &&
                Boolean(selectedCart) &&
                selectedCart?.service_key === deal.service_key &&
                !selectedCart?.deal_ids.includes(deal.id);
              const addHint = isTest
                ? 'Deal kiểm thử không được thêm vào giỏ thật.'
                : !deal.is_visible
                  ? 'Deal đang bị ẩn.'
                  : !selectedCart
                    ? 'Chọn hoặc tạo giỏ cùng dịch vụ trước.'
                    : selectedCart.service_key !== deal.service_key
                      ? 'Giỏ đang chọn không cùng dịch vụ.'
                      : selectedCart.deal_ids.includes(deal.id)
                        ? 'Đã có trong giỏ.'
                        : '';
              return (
                <div
                  key={deal.id}
                  className={`min-w-0 rounded-xl border p-2 ${
                    isTest ? 'border-amber-500/40 bg-amber-500/5' : 'border-slate-800 bg-slate-950/40'
                  }`}
                >
                  <div className="flex flex-wrap items-start gap-2">
                    {deal.image && (
                      <img src={deal.image} alt="" className="h-12 w-12 shrink-0 rounded-lg object-cover" loading="lazy" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {isTest ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/50 bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-bold text-amber-300">
                            <AlertTriangle className="h-3 w-3" /> Deal kiểm thử
                          </span>
                        ) : (
                          <span className="rounded-full border border-emerald-500/40 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                            Deal thật
                          </span>
                        )}
                        <span className="break-words text-xs font-bold text-white">{deal.name}</span>
                        <span className="rounded-full border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {serviceLabel(deal.service_key)}
                        </span>
                        <span
                          className={`rounded-full border px-1.5 py-0.5 text-[10px] font-semibold ${
                            deal.is_visible
                              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                              : 'border-slate-700 bg-slate-800/60 text-slate-400'
                          }`}
                        >
                          {deal.is_visible ? 'Đang hiển thị' : 'Tạm ẩn'}
                        </span>
                        <span className="rounded-full border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {deal.source}
                        </span>
                      </div>
                      {isTest && (
                        <p className="mt-1 text-[11px] font-semibold text-amber-300/90">
                          Không vào giỏ thật, không lên widget công khai, không tính vào KPI.
                        </p>
                      )}
                      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-300">
                        <span className="font-bold text-rose-300">{money(deal.current_price)}</span>
                        <span className="text-slate-500 line-through">{money(deal.original_price)}</span>
                        <span>Giảm {deal.discount_percent ?? 0}%</span>
                        <span>HH {deal.commission_percent != null ? `${deal.commission_percent}%` : '—'}</span>
                        <span>Ước tính {money(deal.estimated_commission)}</span>
                        <span>Bán {deal.sales ?? '—'}</span>
                        <span>★ {deal.rating ?? '—'}</span>
                        <span>Kho {deal.stock ?? '—'}</span>
                        <span className="break-words">{deal.shop_name || deal.shop_id} ({deal.shop_type})</span>
                        <span>Đồng bộ {formatSaigon(deal.sync_time)}</span>
                        <span className="font-semibold text-slate-200">{clickLabel(deal)}</span>
                      </div>
                      {deal.hidden_reasons.length > 0 && (
                        <p className="mt-1 text-[11px] text-amber-300/90">
                          Lý do ẩn: {deal.hidden_reasons.join(' · ')}
                        </p>
                      )}
                      <p className="mt-1 break-words text-[11px] text-slate-500" title={deal.score_reasons.join('; ')}>
                        Điểm đề xuất <b className="text-slate-200">{deal.score}</b>: {deal.score_reasons.slice(0, 3).join(' · ')}
                        {deal.score_reasons.length > 3 ? '…' : ''}
                      </p>
                      {historyDeal === deal.id && (
                        <div className="mt-1 max-h-32 overflow-auto rounded-lg border border-slate-800 p-1.5 text-[10px] text-slate-400">
                          {historyRows.length === 0 ? 'Chưa có lịch sử.' : historyRows.map((row, i) => (
                            <div key={i}>
                              {formatSaigon(String(row.at || ''))} · giá {money(row.current_price as number)} · kho {String(row.stock ?? '—')} · {String(row.status || '')}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1">
                      <button
                        type="button"
                        className={btnPrimary}
                        disabled={!canAdd}
                        title={addHint || undefined}
                        onClick={() => void addDealToCart(deal)}
                      >
                        + Giỏ
                      </button>
                      {!isTest && (
                        <>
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
                          <button type="button" className={btn} onClick={() => void toggleHistory(deal.id)}>
                            Lịch sử
                          </button>
                          <a href={deal.affiliate_link} target="_blank" rel="sponsored nofollow noopener" className={btn}>
                            Link <ExternalLink className="h-3 w-3" />
                          </a>
                        </>
                      )}
                    </div>
                  </div>
                  {addHint && !isTest && (
                    <p className="mt-1 text-right text-[10px] text-slate-500">{addHint}</p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      <div className="grid min-w-0 gap-3 xl:grid-cols-2">
        <section className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <h3 className="text-sm font-bold text-white">2. Giỏ deal theo dịch vụ</h3>
          <div className="grid gap-2 sm:grid-cols-4">
            <select
              className={input}
              value={newCart.service_key}
              onChange={e => setNewCart({ ...newCart, service_key: e.target.value })}
            >
              {SERVICES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
            <input
              className={`${input} sm:col-span-2`}
              placeholder="Tên giỏ"
              value={newCart.name}
              onChange={e => setNewCart({ ...newCart, name: e.target.value })}
            />
            <button type="button" className={btnPrimary} onClick={() => void createNewCart()}>
              <Plus className="h-3.5 w-3.5" /> Tạo giỏ
            </button>
          </div>
          {carts.length === 0 && (
            <p className="text-xs text-slate-500">Chưa có giỏ nào. Tạo giỏ theo dịch vụ rồi thêm deal thật ở bước 1.</p>
          )}
          {carts.map(cart => (
            <div
              key={cart.id}
              className={`min-w-0 rounded-xl border p-2 space-y-1.5 ${
                cart.id === selectedCartId ? 'border-rose-500/40 bg-rose-500/5' : 'border-slate-800 bg-slate-950/40'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0 text-xs font-bold text-white">
                  <span className="break-words">
                    {serviceLabel(cart.service_key)} · {cart.name}
                  </span>
                  <span className="ml-1 text-[10px] font-normal text-slate-500">
                    {cart.deal_count} deal · Ước tính HH {money(cart.estimated_commission_total)}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1">
                  <button type="button" className={btn} onClick={() => setSelectedCartId(cart.id)}>
                    Chọn giỏ
                  </button>
                  <button
                    type="button"
                    className={btn}
                    onClick={() => {
                      updateCart(cart.id, { enabled: !cart.enabled })
                        .then(() => loadAll())
                        .catch((error: any) => onNotify(error.message || 'Không cập nhật được giỏ.', 'error'));
                    }}
                  >
                    {cart.enabled ? 'Đang bật' : 'Đang tắt'}
                  </button>
                  <button
                    type="button"
                    className={btn}
                    onClick={() => {
                      if (window.confirm(`Xóa giỏ "${cart.name}"?`)) {
                        deleteCart(cart.id)
                          .then(() => loadAll())
                          .catch((error: any) => onNotify(error.message || 'Không xóa được giỏ.', 'error'));
                      }
                    }}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
              {cart.note && <p className="break-words text-[11px] text-slate-500">{cart.note}</p>}
              <div className="space-y-1">
                {cart.deals.length === 0 && (
                  <p className="text-[11px] text-slate-500">Giỏ trống — chọn giỏ này rồi bấm “+ Giỏ” ở deal thật cùng dịch vụ.</p>
                )}
                {cart.deals.map((deal, index) => (
                  <div key={deal.id} className="flex items-center gap-1 rounded-lg border border-slate-800 px-1.5 py-1 text-[11px]">
                    <span className="w-4 shrink-0 text-slate-500">{index + 1}</span>
                    <span className="min-w-0 flex-1 break-words text-slate-200">{deal.name}</span>
                    <button type="button" className={btn} onClick={() => void moveDealInCart(cart, index, -1)}>↑</button>
                    <button type="button" className={btn} onClick={() => void moveDealInCart(cart, index, 1)}>↓</button>
                    <button type="button" className={btn} onClick={() => void removeDealFromCart(cart, deal.id)}>
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </section>

        <section className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-white">3. Vị trí hiển thị</h3>
            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-400">
              <input
                type="checkbox"
                checked={showUnconnected}
                onChange={e => setShowUnconnected(e.target.checked)}
              />
              Hiện dịch vụ chưa nối dữ liệu
            </label>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <div className="min-w-0">
              <label className={label}>Vị trí</label>
              <select
                className={input}
                value={effectiveAssignmentPlacement}
                onChange={e => setAssignmentForm({ ...assignmentForm, placement_code: e.target.value, cart_id: '' })}
              >
                {placementGroupsForSelect.map(group => (
                  <optgroup
                    key={group.service.value}
                    label={`${group.service.label}${group.connected ? '' : ' — Chưa nối dữ liệu'}`}
                  >
                    {group.items.map(item => (
                      <option key={item.code} value={item.code}>{item.label}</option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </div>
            <div className="min-w-0">
              <label className={label}>Giỏ gán vào vị trí</label>
              <select
                className={input}
                value={assignmentForm.cart_id}
                onChange={e => setAssignmentForm({ ...assignmentForm, cart_id: e.target.value })}
              >
                <option value="">— Chọn giỏ —</option>
                {assignableCarts.map(cart => (
                  <option key={cart.id} value={cart.id}>{cart.name} ({cart.deal_count} deal)</option>
                ))}
              </select>
            </div>
            <div className="min-w-0">
              <label className={label}>Bắt đầu (không bắt buộc)</label>
              <input
                className={input}
                type="datetime-local"
                value={assignmentForm.starts_at}
                onChange={e => setAssignmentForm({ ...assignmentForm, starts_at: e.target.value })}
              />
            </div>
            <div className="flex min-w-0 items-end gap-1.5">
              <div className="min-w-0 flex-1">
                <label className={label}>Kết thúc (không bắt buộc)</label>
                <input
                  className={input}
                  type="datetime-local"
                  value={assignmentForm.ends_at}
                  onChange={e => setAssignmentForm({ ...assignmentForm, ends_at: e.target.value })}
                />
              </div>
              <button
                type="button"
                className={btnPrimary}
                disabled={!effectiveAssignmentPlacement || !assignmentForm.cart_id}
                onClick={() => void submitAssignment()}
              >
                Gán
              </button>
            </div>
          </div>
          {assignmentPlacement && assignableCarts.length === 0 && (
            <p className="text-[11px] text-amber-300/90">
              {assignmentPlacement.service_key === 'bds' || connectedService(assignmentPlacement.service_key)
                ? `Chưa có giỏ cho ${serviceLabel(assignmentPlacement.service_key)}. Tạo giỏ ở bước 2 trước.`
                : `${serviceLabel(assignmentPlacement.service_key)} chưa nối dữ liệu — chưa có giỏ deal thật.`}
            </p>
          )}
          {assignments.length === 0 ? (
            <p className="text-xs text-slate-500">Chưa có lịch gán vị trí.</p>
          ) : (
            <div className="space-y-1.5">
              {assignments.map(row => (
                <div
                  key={row.id}
                  className="flex flex-wrap items-center justify-between gap-1.5 rounded-lg border border-slate-800 bg-slate-950/40 px-2 py-1.5 text-[11px]"
                >
                  <span className="break-words font-semibold text-slate-200">
                    {placementLabelByCode[row.placement_code] || row.placement_code}
                  </span>
                  <span className="break-words text-slate-400">
                    {carts.find(cart => cart.id === row.cart_id)?.name || 'Giỏ đã xóa'}
                  </span>
                  <span className="text-slate-500">
                    {row.starts_at ? formatSaigon(row.starts_at) : 'Bây giờ'} → {row.ends_at ? formatSaigon(row.ends_at) : 'Không giới hạn'}
                  </span>
                  <button
                    type="button"
                    className={btn}
                    onClick={() => {
                      deleteAssignment(row.id)
                        .then(() => {
                          onNotify('Đã gỡ lịch gán.', 'success');
                          return loadAll();
                        })
                        .catch((error: any) => onNotify(error.message || 'Không gỡ được lịch.', 'error'));
                    }}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">4. Xem trước trang vệ tinh & mã nhúng</h3>
          <div className="flex flex-wrap items-center gap-1.5">
            <select
              className={`${input} w-auto max-w-[260px]`}
              value={effectivePreviewPlacement}
              onChange={e => setPreviewPlacement(e.target.value)}
            >
              {placementGroupsForSelect.map(group => (
                <optgroup
                  key={group.service.value}
                  label={`${group.service.label}${group.connected ? '' : ' — Chưa nối dữ liệu'}`}
                >
                  {group.items.map(item => (
                    <option key={item.code} value={item.code}>{item.label}</option>
                  ))}
                </optgroup>
              ))}
            </select>
            <button
              type="button"
              className={btn}
              disabled={!effectivePreviewPlacement}
              onClick={() => void loadPreview(effectivePreviewPlacement)}
            >
              <RefreshCw className="h-3 w-3" /> Tải xem trước
            </button>
          </div>
        </div>

        {embed && (
          <div
            className={`rounded-xl border p-2.5 text-[11px] leading-relaxed ${
              embed.is_production_ready && embed.environment === 'production'
                ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-200'
                : 'border-amber-500/40 bg-amber-500/10 text-amber-200'
            }`}
          >
            {embed.is_production_ready && embed.environment === 'production' ? (
              <p className="font-bold">Mã nhúng dùng tên miền HTTPS thật — có thể dán lên trang vệ tinh.</p>
            ) : (
              <p className="font-bold">
                Chỉ dùng thử trên staging (HTTP/IP). Chưa dùng mã nhúng này cho trang công khai cho tới khi CMS có tên miền HTTPS thật.
              </p>
            )}
            <p className="mt-0.5 opacity-90">{embed.note}</p>
          </div>
        )}

        <div className="grid min-w-0 gap-3 lg:grid-cols-2">
          <div className="min-w-0 rounded-2xl border border-slate-700 bg-white p-3 text-slate-900">
            <div className="mb-2 flex items-center justify-between gap-2 border-b border-slate-200 pb-2">
              <span className="text-xs font-black">TRANG VỆ TINH MÔ PHỎNG</span>
              <span className="truncate text-[10px] text-slate-500">
                {placementLabelByCode[effectivePreviewPlacement] || effectivePreviewPlacement}
              </span>
            </div>
            <div className="mb-2 h-3 w-2/3 rounded bg-slate-200" />
            <div className="mb-3 h-2 w-full rounded bg-slate-100" />
            <div className="rounded-xl border border-slate-200 p-2">
              {preview?.items?.length ? (
                <div className="space-y-2">
                  <p className="text-[11px] font-bold text-slate-700">{preview.cart?.name || 'Giỏ deal'}</p>
                  {preview.items.map(item => (
                    <a
                      key={item.id}
                      href={item.click_url}
                      target="_blank"
                      rel={item.rel}
                      className="flex items-center gap-2 rounded-lg border border-slate-200 p-2 no-underline"
                    >
                      {item.image && <img src={item.image} alt="" className="h-12 w-12 shrink-0 rounded object-cover" />}
                      <span className="min-w-0 flex-1">
                        <span className="block break-words text-[11px] font-semibold text-slate-900">{item.name}</span>
                        <span className="block text-[11px] font-bold text-red-600">
                          {money(item.current_price)}{' '}
                          <span className="text-[10px] font-normal text-slate-400 line-through">{money(item.original_price)}</span>
                        </span>
                        <span className="block break-words text-[10px] text-slate-500">
                          {item.affiliate_disclosure}
                        </span>
                      </span>
                    </a>
                  ))}
                  <p className="text-[10px] leading-relaxed text-slate-500">{preview.disclosure}</p>
                </div>
              ) : (
                <p className="text-[11px] text-slate-500">
                  {preview?.empty_state?.message || 'Chưa có giỏ nào được gán vào vị trí này.'}
                </p>
              )}
            </div>
          </div>
          <div className="min-w-0 space-y-2">
            <label className={label}>Mã nhúng (dán 1 lần vào trang vệ tinh)</label>
            <textarea className={`${input} h-28 font-mono`} readOnly value={embed?.embed_html || ''} />
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                className={btn}
                disabled={!embed?.embed_html}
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
              {preview && (
                <a className={btn} href={embed?.api_url || '#'} target="_blank" rel="noopener noreferrer">
                  Mở API widget <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
            <p className={label}>Đường dẫn API widget</p>
            <input className={`${input} font-mono`} readOnly value={embed?.api_url || ''} />
            <p className={label}>Script widget</p>
            <input className={`${input} font-mono`} readOnly value={embed?.script_url || ''} />
            {preview && (
              <p className="text-[10px] text-slate-500">
                Cache {preview.cache_ttl_seconds}s · tạo lúc {formatSaigon(preview.generated_at)}
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-white">5. Nguồn deal & đồng bộ</h3>
            <p className="text-[11px] text-slate-400">
              Chưa có quyền thật thì không đồng bộ và không tạo deal mẫu; chỉ nhập deal thật thủ công.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <select
              className={`${input} w-auto`}
              value={syncForm.service_key}
              onChange={e => setSyncForm(prev => ({ ...prev, service_key: e.target.value }))}
            >
              {SERVICES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
            <select
              className={`${input} w-auto`}
              value={syncForm.provider}
              onChange={e => setSyncForm(next => ({ ...next, provider: e.target.value }))}
            >
              <option value="shopee">Shopee Affiliate</option>
              <option value="accesstrade">ACCESSTRADE</option>
            </select>
            <button
              type="button"
              className={btn}
              disabled={Boolean(syncDisabledReason) || busy === 'sync'}
              title={syncDisabledReason || undefined}
              onClick={() => void runSync()}
            >
              {busy === 'sync' ? 'Đang đồng bộ…' : 'Đồng bộ'}
            </button>
            <button
              type="button"
              className={btn}
              disabled={Boolean(probeDisabledReason) || busy === 'probe'}
              title={probeDisabledReason || undefined}
              onClick={() => void runProbe()}
            >
              {busy === 'probe' ? 'Đang kiểm tra…' : 'Kiểm tra quyền Shopee'}
            </button>
          </div>
        </div>
        {(syncDisabledReason || probeDisabledReason) && (
          <div className="space-y-0.5 text-[11px]">
            {syncDisabledReason && <p className="text-amber-300/90">Đồng bộ đang tắt: {syncDisabledReason}</p>}
            {probeDisabledReason && <p className="text-amber-300/90">Kiểm tra quyền đang tắt: {probeDisabledReason}</p>}
          </div>
        )}
        {providers && (
          <>
            <p className="break-words text-[11px] text-amber-300/90">{providers.message}</p>
            <div className="grid min-w-0 gap-2 md:grid-cols-3">
              {providers.providers.map(item => (
                <div key={item.provider} className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/40 p-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-200">
                      {item.provider === 'shopee'
                        ? 'Shopee Affiliate'
                        : item.provider === 'accesstrade'
                          ? 'ACCESSTRADE'
                          : 'Nhập thủ công'}
                    </span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${providerTone(item, providers)}`}>
                      {providerLabel(item, providers)}
                    </span>
                  </div>
                  <p className="mt-1 break-words text-[11px] leading-relaxed text-slate-400">{providerReason(item)}</p>
                  {item.checked_at && (
                    <p className="mt-1 text-[10px] text-slate-500">Kiểm tra lúc {formatSaigon(item.checked_at)}</p>
                  )}
                </div>
              ))}
            </div>
          </>
        )}
        {connectedCartServices.length > 0 && (
          <p className="text-[10px] text-slate-500">
            Dịch vụ đang có giỏ: {connectedCartServices.map(serviceLabel).join(', ')}.
          </p>
        )}
      </section>
    </div>
  );
}

function SummaryCard({
  label,
  value,
  tone = 'text-white',
  note,
}: {
  label: string;
  value: number | string;
  tone?: string;
  note?: string;
}) {
  return (
    <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-0.5 break-words text-xl font-bold leading-tight ${tone}`}>{value}</p>
      {note && <p className="mt-0.5 break-words text-[10px] text-slate-500">{note}</p>}
    </div>
  );
}

function servicesWithCarts(carts: DealCart[]): string[] {
  return Array.from(new Set(carts.map(cart => cart.service_key)));
}
