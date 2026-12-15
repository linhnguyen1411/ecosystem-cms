import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Calculator,
  ExternalLink,
  RefreshCw,
  Save,
  Search,
  X,
} from 'lucide-react';
import {
  listAdminUtilities,
  updateUtilityTool,
  type UtilityTool,
} from '../services/utilitiesApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
};

function formatDateTime(iso?: string | null): string {
  if (!iso) return '--';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('vi-VN', { hour12: false });
}

export default function UtilitiesAdminPage({ onNotify }: Props) {
  const [tools, setTools] = useState<UtilityTool[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [formulaVersion, setFormulaVersion] = useState('');
  const [status, setStatus] = useState<'active' | 'inactive'>('active');
  const [assumptionsText, setAssumptionsText] = useState('{}');

  const loadTools = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await listAdminUtilities();
        setTools(Array.isArray(data) ? data : []);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được danh sách tiện ích.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [onNotify],
  );

  useEffect(() => {
    void loadTools();
  }, [loadTools]);

  const counts = useMemo(() => {
    const active = tools.filter(tool => tool.status === 'active').length;
    return { total: tools.length, active, inactive: tools.length - active };
  }, [tools]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return tools.filter(tool => {
      const matchesStatus = statusFilter === 'all' || tool.status === statusFilter;
      if (!matchesStatus) return false;
      if (!needle) return true;
      return [tool.name, tool.key, tool.slug, tool.description]
        .map(value => String(value || '').toLowerCase())
        .some(value => value.includes(needle));
    });
  }, [tools, search, statusFilter]);

  const startEdit = (tool: UtilityTool) => {
    setEditingKey(tool.key);
    setName(tool.name || '');
    setDescription(tool.description || '');
    setFormulaVersion(tool.formula_version || '');
    setStatus(tool.status === 'inactive' ? 'inactive' : 'active');
    setAssumptionsText(JSON.stringify(tool.assumptions || {}, null, 2));
  };

  const cancelEdit = () => {
    setEditingKey(null);
  };

  const saveEdit = async () => {
    if (!editingKey) return;
    const trimmedName = name.trim();
    if (!trimmedName) {
      onNotify('Tên tiện ích không được để trống.', 'error');
      return;
    }
    if (!formulaVersion.trim()) {
      onNotify('Phiên bản công thức không được để trống.', 'error');
      return;
    }
    let assumptions: Record<string, unknown>;
    try {
      const parsed = JSON.parse(assumptionsText || '{}');
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('object');
      }
      assumptions = parsed as Record<string, unknown>;
    } catch {
      onNotify('Giả định phải là JSON dạng object hợp lệ.', 'error');
      return;
    }

    setSaving(true);
    try {
      const updated = await updateUtilityTool(editingKey, {
        name: trimmedName,
        description: description.trim(),
        formula_version: formulaVersion.trim(),
        status,
        assumptions,
      });
      setTools(prev => prev.map(tool => (tool.key === updated.key ? updated : tool)));
      setEditingKey(null);
      onNotify('Đã lưu cấu hình tiện ích.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được tiện ích.', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Calculator className="h-5 w-5 text-rose-400" />
            Quản trị tiện ích
          </h2>
          <p className="text-xs text-slate-400">
            Tên, mô tả, phiên bản công thức, giả định và trạng thái hiển thị công khai.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
            <span className="text-slate-500">Tổng</span>{' '}
            <span className="font-bold text-white">{counts.total}</span>
          </div>
          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
            Bật <span className="font-bold">{counts.active}</span>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs text-slate-400">
            Tắt <span className="font-bold">{counts.inactive}</span>
          </div>
          <button
            type="button"
            onClick={() => void loadTools(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-rose-500/40 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Tải lại
          </button>
        </div>
      </div>

      <div className="flex flex-col gap-2 rounded-2xl border border-slate-900 bg-slate-900/40 p-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={event => setSearch(event.target.value)}
            placeholder="Tìm theo tên, key, slug hoặc mô tả…"
            className="w-full rounded-xl border border-slate-800 bg-slate-950 py-2 pl-9 pr-8 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500/50 focus:outline-none"
          />
          {search && (
            <button
              type="button"
              onClick={() => setSearch('')}
              className="absolute right-2.5 top-2.5 text-slate-500 hover:text-slate-300"
              aria-label="Xoá tìm kiếm"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <select
          value={statusFilter}
          onChange={event => setStatusFilter(event.target.value)}
          className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500/50 focus:outline-none"
        >
          <option value="all">Tất cả trạng thái</option>
          <option value="active">Đang bật</option>
          <option value="inactive">Đang tắt</option>
        </select>
      </div>

      {editingKey && (
        <div className="rounded-2xl border border-rose-500/30 bg-slate-900/60 p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-white">
              Sửa tiện ích <span className="font-mono text-xs text-rose-300">{editingKey}</span>
            </h3>
            <button
              type="button"
              onClick={cancelEdit}
              className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-900 hover:text-white"
              aria-label="Đóng form sửa"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <label className="space-y-1 md:col-span-2">
              <span className="block text-xs font-semibold text-slate-400">Tên tiện ích</span>
              <input
                type="text"
                value={name}
                onChange={event => setName(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="block text-xs font-semibold text-slate-400">Phiên bản công thức</span>
              <input
                type="text"
                value={formulaVersion}
                onChange={event => setFormulaVersion(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <label className="space-y-1 md:col-span-2">
              <span className="block text-xs font-semibold text-slate-400">Mô tả</span>
              <textarea
                value={description}
                onChange={event => setDescription(event.target.value)}
                rows={2}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="block text-xs font-semibold text-slate-400">Trạng thái</span>
              <select
                value={status}
                onChange={event => setStatus(event.target.value === 'inactive' ? 'inactive' : 'active')}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
              >
                <option value="active">Đang bật</option>
                <option value="inactive">Đang tắt</option>
              </select>
            </label>
          </div>

          <label className="block space-y-1">
            <span className="block text-xs font-semibold text-slate-400">
              Giả định (JSON object)
            </span>
            <textarea
              value={assumptionsText}
              onChange={event => setAssumptionsText(event.target.value)}
              rows={8}
              spellCheck={false}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-[11px] leading-relaxed text-slate-200 focus:border-rose-500 focus:outline-none"
            />
          </label>

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={cancelEdit}
              className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-600"
            >
              Huỷ
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void saveEdit()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? 'Đang lưu…' : 'Lưu thay đổi'}
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center gap-2 rounded-2xl border border-slate-900 bg-slate-900/40 py-10 text-xs text-slate-400">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-rose-500/30 border-t-rose-500" />
          Đang tải tiện ích…
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
          Không có tiện ích phù hợp.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {filtered.map(tool => {
            const active = tool.status === 'active';
            const inputs = Array.isArray(tool.inputs) ? tool.inputs : [];
            const assumptionKeys = Object.keys(tool.assumptions || {});
            return (
              <div
                key={tool.key}
                className="flex flex-col gap-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="truncate text-sm font-bold text-white">{tool.name}</h3>
                    <p className="font-mono text-[11px] text-slate-500">
                      {tool.key} · /tien-ich/{tool.slug}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                      active
                        ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                        : 'border-slate-700 bg-slate-950 text-slate-400'
                    }`}
                  >
                    {active ? 'Đang bật' : 'Đang tắt'}
                  </span>
                </div>

                {tool.description && (
                  <p className="text-xs leading-relaxed text-slate-400">{tool.description}</p>
                )}

                <div className="flex flex-wrap gap-1.5 text-[10px] text-slate-500">
                  <span className="rounded-md border border-slate-800 bg-slate-950 px-2 py-0.5">
                    Công thức: <span className="text-slate-300">{tool.formula_version || '--'}</span>
                  </span>
                  <span className="rounded-md border border-slate-800 bg-slate-950 px-2 py-0.5">
                    Cập nhật: <span className="text-slate-300">{formatDateTime(tool.updated_at)}</span>
                  </span>
                  <span className="rounded-md border border-slate-800 bg-slate-950 px-2 py-0.5">
                    {inputs.length} đầu vào · {assumptionKeys.length} giả định
                  </span>
                </div>

                {inputs.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {inputs.slice(0, 6).map(input => (
                      <span
                        key={input.name}
                        className="rounded-md bg-slate-950 px-1.5 py-0.5 text-[10px] text-slate-400"
                        title={`${input.name} (${input.type})`}
                      >
                        {input.label}
                      </span>
                    ))}
                    {inputs.length > 6 && (
                      <span className="text-[10px] text-slate-600">+{inputs.length - 6}</span>
                    )}
                  </div>
                )}

                <div className="mt-auto flex items-center justify-end gap-2 pt-1">
                  <a
                    href={`/tien-ich/${tool.slug}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1.5 text-[11px] font-semibold text-slate-300 hover:border-slate-600 hover:text-white"
                  >
                    <ExternalLink className="h-3 w-3" />
                    Xem công khai
                  </a>
                  <button
                    type="button"
                    onClick={() => startEdit(tool)}
                    className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-[11px] font-semibold text-rose-200 hover:bg-rose-500/20"
                  >
                    Sửa
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
