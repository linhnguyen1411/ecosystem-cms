import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Package, Plus, RefreshCw, Save, X } from 'lucide-react';
import {
  createSiteProduct,
  listCmsModules,
  listSiteProducts,
  updateSiteProduct,
  type SiteProduct,
} from '../services/siteProductsApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = { onNotify: Notify };

const KIND_OPTIONS = [
  { value: 'flagship', label: 'Sản phẩm mũi nhọn' },
  { value: 'satellite', label: 'Sản phẩm vệ tinh' },
  { value: 'internal', label: 'Nội bộ' },
];

const STATUS_OPTIONS = [
  { value: 'active', label: 'Đang hoạt động' },
  { value: 'inactive', label: 'Tạm tắt' },
  { value: 'planned', label: 'Đang lên kế hoạch' },
];

type ModuleInfo = { key: string; name: string; status: string; schema: string; features: string[] };

const inputClass =
  'w-full rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-rose-500/60';

export default function SiteProductsPage({ onNotify }: Props) {
  const [products, setProducts] = useState<SiteProduct[]>([]);
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const [key, setKey] = useState('');
  const [name, setName] = useState('');
  const [domain, setDomain] = useState('');
  const [kind, setKind] = useState('satellite');
  const [status, setStatus] = useState('active');
  const [path, setPath] = useState('/');
  const [featuresText, setFeaturesText] = useState('{}');

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const [items, moduleData] = await Promise.all([listSiteProducts(), listCmsModules()]);
        setProducts(Array.isArray(items) ? items : []);
        setModules(moduleData.modules || []);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được danh sách sản phẩm vệ tinh.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [onNotify],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const counts = useMemo(() => {
    const active = products.filter(item => item.status === 'active').length;
    return { total: products.length, active };
  }, [products]);

  const resetForm = () => {
    setEditingId(null);
    setKey('');
    setName('');
    setDomain('');
    setKind('satellite');
    setStatus('active');
    setPath('/');
    setFeaturesText('{}');
  };

  const startEdit = (product: SiteProduct) => {
    setEditingId(product.id);
    setShowForm(true);
    setKey(product.key);
    setName(product.name);
    setDomain(product.domain || '');
    setKind(product.kind || 'satellite');
    setStatus(product.status || 'active');
    setPath(product.path || '/');
    setFeaturesText(JSON.stringify(product.features || {}, null, 2));
  };

  const save = async () => {
    if (!name.trim()) {
      onNotify('Vui lòng nhập tên sản phẩm.', 'error');
      return;
    }
    if (!editingId && !/^[a-z0-9][a-z0-9_-]{1,31}$/.test(key.trim().toLowerCase())) {
      onNotify('Mã sản phẩm gồm chữ thường, số, gạch (2-32 ký tự).', 'error');
      return;
    }
    let features: Record<string, unknown>;
    try {
      const parsed = JSON.parse(featuresText || '{}');
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('object');
      features = parsed as Record<string, unknown>;
    } catch {
      onNotify('Tính năng bật/tắt phải là JSON object hợp lệ.', 'error');
      return;
    }
    const existingConfig =
      (editingId ? products.find(item => item.id === editingId)?.config : null) || {};
    const config = { ...existingConfig, path: path.trim() || '/', features };
    setSaving(true);
    try {
      if (editingId) {
        const updated = await updateSiteProduct(editingId, {
          name: name.trim(),
          domain: domain.trim(),
          kind,
          status,
          config,
        });
        setProducts(prev => prev.map(item => (item.id === updated.id ? updated : item)));
        onNotify('Đã cập nhật sản phẩm vệ tinh.', 'success');
      } else {
        const created = await createSiteProduct({
          key: key.trim().toLowerCase(),
          name: name.trim(),
          domain: domain.trim(),
          kind,
          status,
          config,
        });
        setProducts(prev => [...prev, created].sort((a, b) => a.key.localeCompare(b.key)));
        onNotify('Đã tạo sản phẩm vệ tinh.', 'success');
      }
      resetForm();
      setShowForm(false);
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được sản phẩm vệ tinh.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const toggleStatus = async (product: SiteProduct) => {
    const nextStatus = product.status === 'active' ? 'inactive' : 'active';
    try {
      const updated = await updateSiteProduct(product.id, { status: nextStatus });
      setProducts(prev => prev.map(item => (item.id === updated.id ? updated : item)));
      onNotify(nextStatus === 'active' ? 'Đã bật sản phẩm.' : 'Đã tắt sản phẩm.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không đổi được trạng thái.', 'error');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Package className="h-5 w-5 text-rose-400" />
            Sản phẩm vệ tinh
          </h2>
          <p className="text-xs text-slate-400">
            Registry mã, tên, trạng thái, tên miền/đường dẫn và tính năng bật/tắt.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs text-slate-300">
            Tổng <b className="text-white">{counts.total}</b> · Bật <b className="text-emerald-300">{counts.active}</b>
          </span>
          <button
            type="button"
            onClick={() => void load(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Tải lại
          </button>
          <button
            type="button"
            onClick={() => {
              resetForm();
              setShowForm(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white hover:bg-rose-600"
          >
            <Plus className="h-3.5 w-3.5" /> Thêm sản phẩm
          </button>
        </div>
      </div>

      {showForm && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-bold text-white">
              {editingId ? 'Sửa sản phẩm vệ tinh' : 'Tạo sản phẩm vệ tinh'}
            </h3>
            <button
              type="button"
              onClick={() => {
                resetForm();
                setShowForm(false);
              }}
              className="rounded-lg p-1 text-slate-400 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-300">Mã sản phẩm</label>
              <input
                value={key}
                onChange={e => setKey(e.target.value)}
                disabled={Boolean(editingId)}
                placeholder="bds"
                className={`${inputClass} disabled:opacity-60`}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-300">Tên hiển thị</label>
              <input
                value={name}
                onChange={e => setName(e.target.value)}
                placeholder="Bất động sản"
                className={inputClass}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-300">Tên miền (không gồm https://)</label>
              <input
                value={domain}
                onChange={e => setDomain(e.target.value)}
                placeholder="nhap-ten-mien.vn"
                className={inputClass}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-300">Loại</label>
              <select value={kind} onChange={e => setKind(e.target.value)} className={inputClass}>
                {KIND_OPTIONS.map(option => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-300">Trạng thái</label>
              <select value={status} onChange={e => setStatus(e.target.value)} className={inputClass}>
                {STATUS_OPTIONS.map(option => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-xs font-semibold text-slate-300">Đường dẫn hiển thị</label>
              <input value={path} onChange={e => setPath(e.target.value)} placeholder="/" className={inputClass} />
            </div>
            <div className="space-y-1 md:col-span-3">
              <label className="text-xs font-semibold text-slate-300">
                Tính năng bật/tắt (JSON, ví dụ {'{"listings": true}'})
              </label>
              <textarea
                value={featuresText}
                onChange={e => setFeaturesText(e.target.value)}
                rows={3}
                className={`${inputClass} font-mono text-xs`}
              />
            </div>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                resetForm();
                setShowForm(false);
              }}
              className="rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300"
            >
              Hủy
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void save()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white disabled:opacity-60"
            >
              <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu…' : 'Lưu'}
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <p className="py-8 text-center text-sm text-slate-400">Đang tải sản phẩm vệ tinh…</p>
      ) : products.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
          Chưa có sản phẩm vệ tinh nào.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {products.map(product => (
            <div key={product.id} className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold text-white">{product.name}</p>
                  <p className="font-mono text-[11px] text-slate-400">{product.key}</p>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    product.status === 'active'
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : product.status === 'planned'
                        ? 'bg-amber-500/15 text-amber-300'
                        : 'bg-slate-800 text-slate-400'
                  }`}
                >
                  {STATUS_OPTIONS.find(item => item.value === product.status)?.label || product.status}
                </span>
              </div>
              <div className="mt-2 space-y-1 text-xs text-slate-400">
                <p>Loại: {KIND_OPTIONS.find(item => item.value === product.kind)?.label || product.kind}</p>
                <p>Tên miền: {product.domain || '—'}</p>
                <p>Đường dẫn: {product.path || '/'}</p>
                <p className="truncate">Tính năng: {JSON.stringify(product.features || {})}</p>
              </div>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  onClick={() => startEdit(product)}
                  className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:border-rose-500/40"
                >
                  Sửa
                </button>
                <button
                  type="button"
                  onClick={() => void toggleStatus(product)}
                  className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:border-rose-500/40"
                >
                  {product.status === 'active' ? 'Tắt' : 'Bật'}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {modules.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
          <h3 className="mb-2 text-sm font-bold text-white">Ranh giới mô-đun backend</h3>
          <div className="flex flex-wrap gap-2">
            {modules.map(mod => (
              <span
                key={mod.key}
                className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-1.5 text-xs text-slate-300"
              >
                <b className="font-mono text-white">{mod.key}</b> · {mod.name} ·{' '}
                <span className={mod.status === 'active' ? 'text-emerald-300' : 'text-slate-500'}>
                  {mod.status}
                </span>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
