import React, { useCallback, useEffect, useState } from 'react';
import { Link2, Megaphone, Plus, RefreshCw, Save, Trash2, X } from 'lucide-react';
import {
  createAffiliateLink,
  createAffiliateProduct,
  deleteAffiliateLink,
  deleteAffiliateProduct,
  getAffiliateClicks,
  listAffiliateLinks,
  listAffiliateProducts,
  updateAffiliateLink,
  updateAffiliateProduct,
  type AffiliateClicksReport,
  type AffiliateLink,
  type AffiliateProduct,
} from '../services/affiliateApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;
type Props = { onNotify: Notify };

const inputClass =
  'w-full rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-rose-500/60';

const SERVICES = [
  { value: '', label: 'Chưa gán dịch vụ' },
  { value: 'houseandlife', label: 'House & Life' },
  { value: 'bds', label: 'BĐS' },
  { value: 'varena', label: 'V-Arena' },
  { value: 'iqkids', label: 'IQ Kids' },
  { value: 'nongsan', label: 'Nông Sản Xanh' },
  { value: 'giaitri', label: 'Giải trí' },
];

function serviceLabel(value?: string | null): string {
  return SERVICES.find(item => item.value === value)?.label || value || '—';
}

function formatMoney(value?: number | null): string {
  if (value === null || value === undefined) return '—';
  return Number(value).toLocaleString('vi-VN');
}

export default function AffiliateAdminPage({ onNotify }: Props) {
  const [products, setProducts] = useState<AffiliateProduct[]>([]);
  const [links, setLinks] = useState<AffiliateLink[]>([]);
  const [clicks, setClicks] = useState<AffiliateClicksReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [days, setDays] = useState(30);
  const [clicksSite, setClicksSite] = useState('all');

  const [productFormOpen, setProductFormOpen] = useState(false);
  const [editingProductId, setEditingProductId] = useState<string | null>(null);
  const [pName, setPName] = useState('');
  const [pProvider, setPProvider] = useState('');
  const [pUrl, setPUrl] = useState('');
  const [pStatus, setPStatus] = useState('active');
  const [pService, setPService] = useState('');
  const [pCommissionNote, setPCommissionNote] = useState('');
  const [pRevenueNote, setPRevenueNote] = useState('');
  const [pRevenueAmount, setPRevenueAmount] = useState('');
  const [pRevenueEvidence, setPRevenueEvidence] = useState('');

  const [linkFormOpen, setLinkFormOpen] = useState(false);
  const [editingLinkId, setEditingLinkId] = useState<string | null>(null);
  const [lProductId, setLProductId] = useState('');
  const [lSlug, setLSlug] = useState('');
  const [lTarget, setLTarget] = useState('');
  const [lContext, setLContext] = useState('');
  const [lStatus, setLStatus] = useState('active');
  const [lService, setLService] = useState('');
  const [lPosition, setLPosition] = useState('');
  const [lCommissionNote, setLCommissionNote] = useState('');
  const [lRevenueNote, setLRevenueNote] = useState('');
  const [lRevenueAmount, setLRevenueAmount] = useState('');
  const [lRevenueEvidence, setLRevenueEvidence] = useState('');

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const [productRows, linkRows, clickReport] = await Promise.all([
          listAffiliateProducts(),
          listAffiliateLinks(),
          getAffiliateClicks(days, clicksSite || 'all'),
        ]);
        setProducts(Array.isArray(productRows) ? productRows : []);
        setLinks(Array.isArray(linkRows) ? linkRows : []);
        setClicks(clickReport);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được dữ liệu affiliate.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [clicksSite, days, onNotify],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const resetProductForm = () => {
    setEditingProductId(null);
    setPName('');
    setPProvider('');
    setPUrl('');
    setPStatus('active');
    setPService('');
    setPCommissionNote('');
    setPRevenueNote('');
    setPRevenueAmount('');
    setPRevenueEvidence('');
  };

  const saveProduct = async () => {
    if (!pName.trim()) {
      onNotify('Vui lòng nhập tên sản phẩm affiliate.', 'error');
      return;
    }
    if (pRevenueAmount.trim() && !pRevenueEvidence.trim()) {
      onNotify('Chỉ ghi nhận doanh thu khi có bằng chứng thực tế (mã đối soát, chứng từ hoặc xác nhận đối tác).', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: pName.trim(),
        provider: pProvider.trim(),
        url: pUrl.trim(),
        status: pStatus,
        service_key: pService,
        commission_note: pCommissionNote.trim(),
        revenue_note: pRevenueNote.trim(),
        revenue_amount: pRevenueAmount.trim() === '' ? undefined : Number(pRevenueAmount),
        revenue_evidence: pRevenueEvidence.trim() || undefined,
      };
      if (editingProductId) {
        const updated = await updateAffiliateProduct(editingProductId, payload);
        setProducts(prev => prev.map(item => (item.id === updated.id ? updated : item)));
        onNotify('Đã cập nhật sản phẩm affiliate.', 'success');
      } else {
        const created = await createAffiliateProduct(payload);
        setProducts(prev => [created, ...prev]);
        onNotify('Đã tạo sản phẩm affiliate.', 'success');
      }
      resetProductForm();
      setProductFormOpen(false);
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được sản phẩm affiliate.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const removeProduct = async (product: AffiliateProduct) => {
    if (!window.confirm(`Xóa sản phẩm affiliate "${product.name}"?`)) return;
    try {
      await deleteAffiliateProduct(product.id);
      setProducts(prev => prev.filter(item => item.id !== product.id));
      onNotify('Đã xóa sản phẩm affiliate.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không xóa được sản phẩm.', 'error');
    }
  };

  const resetLinkForm = () => {
    setEditingLinkId(null);
    setLProductId('');
    setLSlug('');
    setLTarget('');
    setLContext('');
    setLStatus('active');
    setLService('');
    setLPosition('');
    setLCommissionNote('');
    setLRevenueNote('');
    setLRevenueAmount('');
    setLRevenueEvidence('');
  };

  const saveLink = async () => {
    if (!lTarget.trim().startsWith('http')) {
      onNotify('URL đích phải bắt đầu bằng http:// hoặc https://.', 'error');
      return;
    }
    if (lRevenueAmount.trim() && !lRevenueEvidence.trim()) {
      onNotify('Chỉ ghi nhận doanh thu khi có bằng chứng thực tế (mã đối soát, chứng từ hoặc xác nhận đối tác).', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        product_id: lProductId || undefined,
        slug: lSlug.trim() || undefined,
        target_url: lTarget.trim(),
        context_key: lContext.trim(),
        status: lStatus,
        service_key: lService,
        position: lPosition.trim(),
        commission_note: lCommissionNote.trim(),
        revenue_note: lRevenueNote.trim(),
        revenue_amount: lRevenueAmount.trim() === '' ? undefined : Number(lRevenueAmount),
        revenue_evidence: lRevenueEvidence.trim() || undefined,
      };
      if (editingLinkId) {
        const updated = await updateAffiliateLink(editingLinkId, payload);
        setLinks(prev => prev.map(item => (item.id === updated.id ? updated : item)));
        onNotify('Đã cập nhật link affiliate.', 'success');
      } else {
        const created = await createAffiliateLink(payload);
        setLinks(prev => [created, ...prev]);
        onNotify('Đã tạo link affiliate.', 'success');
      }
      resetLinkForm();
      setLinkFormOpen(false);
      void load(true);
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được link affiliate.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const removeLink = async (link: AffiliateLink) => {
    if (!window.confirm(`Xóa link affiliate "${link.slug}"?`)) return;
    try {
      await deleteAffiliateLink(link.id);
      setLinks(prev => prev.filter(item => item.id !== link.id));
      onNotify('Đã xóa link affiliate.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không xóa được link.', 'error');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Megaphone className="h-5 w-5 text-rose-400" />
            Affiliate & Quảng cáo
          </h2>
          <p className="text-xs text-slate-400">
            Sản phẩm, link rút gọn /a/{'{slug}'} và lượt bấm theo sản phẩm/nội dung.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={clicksSite}
            onChange={e => setClicksSite(e.target.value)}
            className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white"
          >
            <option value="all">Tất cả dịch vụ</option>
            <option value="houseandlife">House & Life</option>
            <option value="bds">BĐS</option>
            <option value="varena">V-Arena</option>
            <option value="iqkids">IQ Kids</option>
            <option value="nongsan">Nông Sản Xanh</option>
            <option value="giaitri">Giải trí</option>
          </select>
          <select
            value={days}
            onChange={e => setDays(Number(e.target.value))}
            className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white"
          >
            <option value={7}>7 ngày</option>
            <option value={30}>30 ngày</option>
            <option value={90}>90 ngày</option>
          </select>
          <button
            type="button"
            onClick={() => void load(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Tải lại
          </button>
        </div>
      </div>

      {loading ? (
        <p className="py-8 text-center text-sm text-slate-400">Đang tải dữ liệu affiliate…</p>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
              <p className="text-xs text-slate-400">Tổng lượt bấm ({days} ngày)</p>
              <p className="mt-1 text-2xl font-bold text-white">{clicks?.total_clicks ?? 0}</p>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4 md:col-span-2">
              <p className="mb-2 text-xs font-semibold text-slate-300">Lượt bấm theo link</p>
              {(clicks?.by_link || []).length === 0 ? (
                <p className="text-xs text-slate-500">Chưa có lượt bấm nào.</p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {(clicks?.by_link || []).map(row => (
                    <span key={row.link_id || row.slug} className="rounded-xl border border-slate-800 px-2.5 py-1 text-xs text-slate-300">
                      <b className="text-white">{row.slug || row.link_id}</b> · {row.clicks} bấm
                    </span>
                  ))}
                </div>
              )}
              {(clicks?.by_product || []).length > 0 && (
                <p className="mt-2 text-xs text-slate-400">
                  Theo sản phẩm:{' '}
                  {(clicks?.by_product || []).map(item => `${item.product_name} (${item.clicks})`).join(' · ')}
                </p>
              )}
              {(clicks?.by_context || []).length > 0 && (
                <p className="mt-1 text-xs text-slate-400">
                  Theo ngữ cảnh:{' '}
                  {(clicks?.by_context || []).map(item => `${item.context_key || 'không gắn'} (${item.clicks})`).join(' · ')}
                </p>
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">Sản phẩm affiliate ({products.length})</h3>
              <button
                type="button"
                onClick={() => {
                  resetProductForm();
                  setProductFormOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white"
              >
                <Plus className="h-3.5 w-3.5" /> Thêm sản phẩm
              </button>
            </div>
            {productFormOpen && (
              <div className="mb-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                <div className="grid grid-cols-1 gap-2 md:grid-cols-4">
                  <input value={pName} onChange={e => setPName(e.target.value)} placeholder="Tên sản phẩm" className={inputClass} />
                  <input value={pProvider} onChange={e => setPProvider(e.target.value)} placeholder="Nhà cung cấp" className={inputClass} />
                  <input value={pUrl} onChange={e => setPUrl(e.target.value)} placeholder="https://..." className={inputClass} />
                  <select value={pStatus} onChange={e => setPStatus(e.target.value)} className={inputClass}>
                    <option value="active">Bật</option>
                    <option value="inactive">Tắt</option>
                  </select>
                  <select value={pService} onChange={e => setPService(e.target.value)} className={inputClass}>
                    {SERVICES.map(option => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  <input
                    value={pCommissionNote}
                    onChange={e => setPCommissionNote(e.target.value)}
                    placeholder="Ghi chú hoa hồng"
                    className={inputClass}
                  />
                  <input
                    value={pRevenueNote}
                    onChange={e => setPRevenueNote(e.target.value)}
                    placeholder="Ghi chú doanh thu"
                    className={inputClass}
                  />
                  <input
                    type="number"
                    min={0}
                    value={pRevenueAmount}
                    onChange={e => setPRevenueAmount(e.target.value)}
                    placeholder="Doanh thu ghi nhận (VND)"
                    className={inputClass}
                  />
                  <input
                    value={pRevenueEvidence}
                    onChange={e => setPRevenueEvidence(e.target.value)}
                    placeholder="Bằng chứng doanh thu (bắt buộc nếu có số tiền)"
                    className={`${inputClass} md:col-span-3`}
                  />
                </div>
                <div className="mt-2 flex justify-end gap-2">
                  <button type="button" onClick={() => setProductFormOpen(false)} className="inline-flex items-center gap-1 rounded-xl border border-slate-800 px-3 py-1.5 text-xs text-slate-300">
                    <X className="h-3.5 w-3.5" /> Hủy
                  </button>
                  <button type="button" disabled={saving} onClick={() => void saveProduct()} className="inline-flex items-center gap-1 rounded-xl bg-rose-500 px-3 py-1.5 text-xs font-bold text-white disabled:opacity-60">
                    <Save className="h-3.5 w-3.5" /> Lưu
                  </button>
                </div>
              </div>
            )}
            {products.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có sản phẩm affiliate.</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {products.map(product => (
                  <div key={product.id} className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-white">{product.name}</p>
                      <p className="truncate text-[11px] text-slate-400">
                        {product.provider || '—'} · {product.url || '—'} · {product.status}
                      </p>
                      <p className="truncate text-[11px] text-slate-500">
                        Dịch vụ: {serviceLabel(product.service_key)} · Hoa hồng: {product.commission_note || '—'} ·
                        Doanh thu:{' '}
                        {product.revenue_recorded !== null && product.revenue_recorded !== undefined
                          ? `${formatMoney(product.revenue_recorded)} ₫`
                          : product.revenue_recorded_status === 'needs_evidence'
                            ? 'cần bằng chứng'
                            : 'chưa ghi nhận'}
                        {product.revenue_note ? ` (${product.revenue_note})` : ''}
                      </p>
                    </div>
                    <div className="flex shrink-0 gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingProductId(product.id);
                          setPName(product.name);
                          setPProvider(product.provider || '');
                          setPUrl(product.url || '');
                          setPStatus(product.status);
                          setPService(product.service_key || '');
                          setPCommissionNote(product.commission_note || '');
                          setPRevenueNote(product.revenue_note || '');
                          setPRevenueAmount(
                            product.revenue_amount !== null && product.revenue_amount !== undefined
                              ? String(product.revenue_amount)
                              : '',
                          );
                          setPRevenueEvidence('');
                          setProductFormOpen(true);
                        }}
                        className="rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-200"
                      >
                        Sửa
                      </button>
                      <button type="button" onClick={() => void removeProduct(product)} className="rounded-lg border border-rose-500/30 px-2 py-1 text-[11px] text-rose-300">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="flex items-center gap-1.5 text-sm font-bold text-white">
                <Link2 className="h-4 w-4 text-rose-400" /> Link affiliate ({links.length})
              </h3>
              <button
                type="button"
                onClick={() => {
                  resetLinkForm();
                  setLinkFormOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white"
              >
                <Plus className="h-3.5 w-3.5" /> Thêm link
              </button>
            </div>
            {linkFormOpen && (
              <div className="mb-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                  <select value={lProductId} onChange={e => setLProductId(e.target.value)} className={inputClass}>
                    <option value="">Không gắn sản phẩm</option>
                    {products.map(product => (
                      <option key={product.id} value={product.id}>
                        {product.name}
                      </option>
                    ))}
                  </select>
                  <input value={lSlug} onChange={e => setLSlug(e.target.value)} placeholder="slug (tùy chọn)" className={inputClass} />
                  <input value={lTarget} onChange={e => setLTarget(e.target.value)} placeholder="https://url-dich..." className={inputClass} />
                  <input value={lContext} onChange={e => setLContext(e.target.value)} placeholder="ngữ cảnh (vd utility:loan)" className={inputClass} />
                  <select value={lStatus} onChange={e => setLStatus(e.target.value)} className={inputClass}>
                    <option value="active">Bật</option>
                    <option value="inactive">Tắt</option>
                  </select>
                  <select value={lService} onChange={e => setLService(e.target.value)} className={inputClass}>
                    {SERVICES.map(option => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  <input
                    value={lPosition}
                    onChange={e => setLPosition(e.target.value)}
                    placeholder="Vị trí hiển thị (vd sidebar bài viết)"
                    className={inputClass}
                  />
                  <input
                    value={lCommissionNote}
                    onChange={e => setLCommissionNote(e.target.value)}
                    placeholder="Ghi chú hoa hồng"
                    className={inputClass}
                  />
                  <input
                    value={lRevenueNote}
                    onChange={e => setLRevenueNote(e.target.value)}
                    placeholder="Ghi chú doanh thu"
                    className={inputClass}
                  />
                  <input
                    type="number"
                    min={0}
                    value={lRevenueAmount}
                    onChange={e => setLRevenueAmount(e.target.value)}
                    placeholder="Doanh thu ghi nhận (VND)"
                    className={inputClass}
                  />
                  <input
                    value={lRevenueEvidence}
                    onChange={e => setLRevenueEvidence(e.target.value)}
                    placeholder="Bằng chứng doanh thu (bắt buộc nếu có số tiền)"
                    className={inputClass}
                  />
                </div>
                <div className="mt-2 flex justify-end gap-2">
                  <button type="button" onClick={() => setLinkFormOpen(false)} className="inline-flex items-center gap-1 rounded-xl border border-slate-800 px-3 py-1.5 text-xs text-slate-300">
                    <X className="h-3.5 w-3.5" /> Hủy
                  </button>
                  <button type="button" disabled={saving} onClick={() => void saveLink()} className="inline-flex items-center gap-1 rounded-xl bg-rose-500 px-3 py-1.5 text-xs font-bold text-white disabled:opacity-60">
                    <Save className="h-3.5 w-3.5" /> Lưu
                  </button>
                </div>
              </div>
            )}
            {links.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có link affiliate.</p>
            ) : (
              <div className="space-y-2">
                {links.map(link => (
                  <div key={link.id} className="flex flex-col gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <p className="truncate font-mono text-sm text-white">/a/{link.slug}</p>
                      <p className="truncate text-[11px] text-slate-400">
                        {link.target_url} · {link.product?.name || 'Không gắn SP'} · {link.context_key || '—'} · {link.status}
                      </p>
                      <p className="truncate text-[11px] text-slate-500">
                        Dịch vụ: {serviceLabel(link.service_key)} · Vị trí: {link.position || '—'} · Hoa hồng:{' '}
                        {link.commission_note || '—'} · Doanh thu:{' '}
                        {link.revenue_recorded !== null && link.revenue_recorded !== undefined
                          ? `${formatMoney(link.revenue_recorded)} ₫ (có bằng chứng)`
                          : link.revenue_recorded_status === 'needs_evidence'
                            ? 'cần bằng chứng'
                            : 'chưa ghi nhận'}
                        {link.revenue_note ? ` (${link.revenue_note})` : ''}
                      </p>
                    </div>
                    <div className="flex shrink-0 gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingLinkId(link.id);
                          setLProductId(link.product_id || '');
                          setLSlug(link.slug);
                          setLTarget(link.target_url);
                          setLContext(link.context_key || '');
                          setLStatus(link.status);
                          setLService(link.service_key || '');
                          setLPosition(link.position || '');
                          setLCommissionNote(link.commission_note || '');
                          setLRevenueNote(link.revenue_note || '');
                          setLRevenueAmount(
                            link.revenue_amount !== null && link.revenue_amount !== undefined
                              ? String(link.revenue_amount)
                              : '',
                          );
                          setLRevenueEvidence('');
                          setLinkFormOpen(true);
                        }}
                        className="rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-200"
                      >
                        Sửa
                      </button>
                      <button type="button" onClick={() => void removeLink(link)} className="rounded-lg border border-rose-500/30 px-2 py-1 text-[11px] text-rose-300">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
