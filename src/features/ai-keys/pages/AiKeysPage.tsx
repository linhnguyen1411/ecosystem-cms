import React, { FormEvent, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  X,
  XCircle,
  Zap,
} from 'lucide-react';
import {
  createAiKey,
  deleteAiKey,
  fetchAiKeys,
  resetAiKeyUsage,
  testAiKey,
  testDraftAiKey,
  updateAiKey,
  type AiKeyAccount,
  type AiKeyTestResult,
  type AiPoolSummary,
  type AiProviderPreset,
} from '../services/aiKeysApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type FormState = {
  provider: string;
  label: string;
  baseUrl: string;
  model: string;
  apiKey: string;
  dailyTokenLimit: string;
  monthlyTokenLimit: string;
  priority: string;
  enabled: boolean;
};

const EMPTY_FORM: FormState = {
  provider: 'groq',
  label: '',
  baseUrl: '',
  model: '',
  apiKey: '',
  dailyTokenLimit: '',
  monthlyTokenLimit: '',
  priority: '100',
  enabled: true,
};

function formatNumber(n: number | null | undefined): string {
  if (n == null) return '0';
  return n.toLocaleString('vi-VN');
}

function formatDate(iso: string | null): string {
  if (!iso) return '--';
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')} · ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`;
}

function barColor(percent: number): string {
  if (percent >= 90) return 'bg-rose-500';
  if (percent >= 70) return 'bg-amber-400';
  return 'bg-emerald-500';
}

function QuotaBar({
  label,
  used,
  limit,
  percent,
}: {
  label: string;
  used: number;
  limit: number | null;
  percent: number | null;
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-slate-400">{label}</span>
        <span className={percent != null && percent >= 90 ? 'text-rose-300' : 'text-slate-200'}>
          {formatNumber(used)} / {limit != null ? formatNumber(limit) : '∞'}
        </span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
        <div
          className={`h-full rounded-full ${percent != null ? barColor(percent) : 'bg-slate-600'}`}
          style={{ width: `${percent != null ? Math.max(2, percent) : 2}%` }}
        />
      </div>
      {percent != null && <p className="text-[10px] text-slate-500">Đã dùng {percent}%</p>}
    </div>
  );
}

export default function AiKeysPage({ onNotify }: { onNotify: Notify }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<AiKeyAccount[]>([]);
  const [summary, setSummary] = useState<AiPoolSummary>({ total: 0, enabled: 0, available: 0, exhausted: 0 });
  const [presets, setPresets] = useState<AiProviderPreset[]>([]);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [draftTesting, setDraftTesting] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [draftResult, setDraftResult] = useState<AiKeyTestResult | null>(null);

  const activePreset = useMemo(
    () => presets.find(p => p.id === form.provider),
    [presets, form.provider],
  );

  const load = async () => {
    try {
      setError(null);
      const data = await fetchAiKeys();
      setAccounts(data.accounts);
      setSummary(data.summary);
      setPresets(data.presets);
      setForm(prev => {
        const preset =
          data.presets.find(p => p.id === prev.provider) || data.presets[0];
        if (!preset) return prev;
        const untouched = !prev.baseUrl && !prev.model && !prev.label && !prev.apiKey;
        if (!untouched) return prev;
        return {
          ...prev,
          provider: preset.id,
          baseUrl: preset.baseUrl,
          model: preset.defaultModel,
          label: preset.label,
        };
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không tải được danh sách key.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const patchForm = (patch: Partial<FormState>) => setForm(prev => ({ ...prev, ...patch }));

  const chooseProvider = (providerId: string) => {
    const preset = presets.find(p => p.id === providerId);
    patchForm({
      provider: providerId,
      baseUrl: preset?.baseUrl || '',
      model: preset?.defaultModel || '',
      label: editingId ? form.label : preset?.label || '',
    });
    setDraftResult(null);
  };

  const resetForm = () => {
    const preset = presets.find(p => p.id === EMPTY_FORM.provider) || presets[0];
    setForm({
      ...EMPTY_FORM,
      provider: preset?.id || EMPTY_FORM.provider,
      baseUrl: preset?.baseUrl || '',
      model: preset?.defaultModel || '',
      label: preset?.label || '',
    });
    setEditingId(null);
    setDraftResult(null);
  };

  const startEdit = (account: AiKeyAccount) => {
    setEditingId(account.id);
    setForm({
      provider: account.provider,
      label: account.label,
      baseUrl: account.baseUrl,
      model: account.model,
      apiKey: '',
      dailyTokenLimit: account.dailyTokenLimit != null ? String(account.dailyTokenLimit) : '',
      monthlyTokenLimit: account.monthlyTokenLimit != null ? String(account.monthlyTokenLimit) : '',
      priority: String(account.priority),
      enabled: account.enabled,
    });
    setDraftResult(null);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        provider: form.provider,
        label: form.label.trim() || undefined,
        baseUrl: form.baseUrl.trim(),
        model: form.model.trim(),
        apiKey: form.apiKey.trim() || undefined,
        enabled: form.enabled,
        priority: form.priority ? Number(form.priority) : undefined,
        dailyTokenLimit: form.dailyTokenLimit ? Number(form.dailyTokenLimit) : null,
        monthlyTokenLimit: form.monthlyTokenLimit ? Number(form.monthlyTokenLimit) : null,
      };
      if (editingId) {
        await updateAiKey(editingId, payload);
        onNotify('Đã cập nhật API key.', 'success');
      } else {
        if (!form.apiKey.trim()) {
          onNotify('Vui lòng dán API key.', 'error');
          return;
        }
        await createAiKey({ ...payload, apiKey: form.apiKey.trim() });
        onNotify('Đã thêm API key vào kho.', 'success');
      }
      resetForm();
      await load();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Không lưu được key.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const onDraftTest = async () => {
    setDraftTesting(true);
    setDraftResult(null);
    try {
      const result = await testDraftAiKey({
        provider: form.provider,
        baseUrl: form.baseUrl.trim(),
        model: form.model.trim(),
        apiKey: form.apiKey.trim(),
      });
      setDraftResult(result);
      onNotify(result.ok ? 'Key hoạt động tốt.' : result.message, result.ok ? 'success' : 'error');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Kiểm tra thất bại.', 'error');
    } finally {
      setDraftTesting(false);
    }
  };

  const runAction = async (id: string, action: () => Promise<void>, successMessage: string) => {
    setBusyId(id);
    try {
      await action();
      onNotify(successMessage, 'success');
      await load();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Thao tác thất bại.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const onTest = (account: AiKeyAccount) =>
    runAction(
      account.id,
      async () => {
        const result = await testAiKey(account.id);
        if (!result.ok) throw new Error(result.message);
      },
      'Key hoạt động tốt.',
    );

  const onToggle = (account: AiKeyAccount) =>
    runAction(
      account.id,
      async () => {
        await updateAiKey(account.id, {
          provider: account.provider,
          label: account.label,
          baseUrl: account.baseUrl,
          model: account.model,
          enabled: !account.enabled,
          priority: account.priority,
          dailyTokenLimit: account.dailyTokenLimit,
          monthlyTokenLimit: account.monthlyTokenLimit,
        });
      },
      account.enabled ? 'Đã tắt key.' : 'Đã bật key.',
    );

  const onReset = (account: AiKeyAccount) =>
    runAction(account.id, () => resetAiKeyUsage(account.id).then(() => undefined), 'Đã đặt lại dung lượng.');

  const onDelete = (account: AiKeyAccount) => {
    if (!window.confirm(`Xoá vĩnh viễn key "${account.label}"?`)) return;
    void runAction(account.id, () => deleteAiKey(account.id), 'Đã xoá key.');
    if (editingId === account.id) resetForm();
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-16 space-y-3">
        <div className="w-10 h-10 border-4 border-rose-500/20 border-t-rose-500 rounded-full animate-spin" />
        <p className="text-slate-400 text-sm">Đang tải kho API key…</p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-rose-400" /> Kho API Key AI &amp; Dung lượng
          </h2>
          <p className="text-slate-400 text-sm">
            Chỉ super admin. Thêm key của Groq, OpenRouter, Cerebras, Mistral, GitHub… Gateway sẽ tự xoay key còn
            hạn mức khi AI chính hết quota.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-300 hover:text-white hover:border-slate-700"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Làm mới
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          { label: 'Tổng key', value: summary.total, cls: 'text-white' },
          { label: 'Đang bật', value: summary.enabled, cls: 'text-emerald-300' },
          { label: 'Khả dụng', value: summary.available, cls: 'text-sky-300' },
          { label: 'Hết hạn mức', value: summary.exhausted, cls: 'text-rose-300' },
        ].map(item => (
          <div key={item.label} className="rounded-2xl bg-slate-900/50 border border-slate-800 px-4 py-3">
            <p className="text-[11px] uppercase tracking-wide text-slate-500">{item.label}</p>
            <p className={`text-2xl font-bold ${item.cls}`}>{item.value}</p>
          </div>
        ))}
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-4 text-sm text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {error}
        </div>
      )}

      <form
        onSubmit={onSubmit}
        className="bg-slate-900/40 p-5 rounded-2xl border border-slate-800 space-y-4"
      >
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            {editingId ? <Pencil className="w-4 h-4 text-amber-300" /> : <Plus className="w-4 h-4 text-emerald-300" />}
            {editingId ? 'Sửa API key' : 'Thêm API key mới'}
          </h3>
          {editingId && (
            <button
              type="button"
              onClick={resetForm}
              className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-white"
            >
              <X className="w-3.5 h-3.5" /> Huỷ sửa
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <label className="space-y-1.5 text-xs">
            <span className="font-semibold text-slate-300">Nhà cung cấp</span>
            <select
              value={form.provider}
              onChange={e => chooseProvider(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-rose-500"
            >
              {presets.map(p => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
            {activePreset?.note && <span className="block text-[10px] text-slate-500">{activePreset.note}</span>}
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="font-semibold text-slate-300">Tên gợi nhớ</span>
            <input
              value={form.label}
              onChange={e => patchForm({ label: e.target.value })}
              placeholder={activePreset?.label || 'VD: Groq free 1'}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
            />
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="font-semibold text-slate-300">API key {editingId && '(để trống = giữ nguyên)'}</span>
            <input
              type="password"
              autoComplete="off"
              value={form.apiKey}
              onChange={e => patchForm({ apiKey: e.target.value })}
              placeholder={editingId ? '••••••••' : 'Dán key từ nhà cung cấp'}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
            />
          </label>

          <label className="space-y-1.5 text-xs md:col-span-2">
            <span className="font-semibold text-slate-300">Base URL</span>
            <input
              value={form.baseUrl}
              onChange={e => patchForm({ baseUrl: e.target.value })}
              placeholder="https://api.groq.com/openai/v1"
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
            />
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="font-semibold text-slate-300">Model</span>
            {(activePreset?.models.length || 0) > 0 ? (
              <>
                <select
                  value={activePreset!.models.includes(form.model) ? form.model : '__custom'}
                  onChange={e =>
                    patchForm({ model: e.target.value === '__custom' ? '' : e.target.value })
                  }
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-rose-500"
                >
                  {activePreset!.models.map(m => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                  <option value="__custom">Khác (tự nhập)…</option>
                </select>
                {!activePreset!.models.includes(form.model) && (
                  <input
                    value={form.model}
                    onChange={e => patchForm({ model: e.target.value })}
                    placeholder="Nhập model ID của nhà cung cấp"
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
                  />
                )}
              </>
            ) : (
              <input
                value={form.model}
                onChange={e => patchForm({ model: e.target.value })}
                placeholder="Model ID"
                className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
              />
            )}
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="font-semibold text-slate-300">Hạn mức token / ngày</span>
            <input
              type="number"
              min={0}
              value={form.dailyTokenLimit}
              onChange={e => patchForm({ dailyTokenLimit: e.target.value })}
              placeholder="Trống = không giới hạn"
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
            />
          </label>

          <label className="space-y-1.5 text-xs">
            <span className="font-semibold text-slate-300">Hạn mức token / tháng</span>
            <input
              type="number"
              min={0}
              value={form.monthlyTokenLimit}
              onChange={e => patchForm({ monthlyTokenLimit: e.target.value })}
              placeholder="Trống = không giới hạn"
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
            />
          </label>

          <div className="flex items-end gap-4">
            <label className="space-y-1.5 text-xs flex-1">
              <span className="font-semibold text-slate-300">Ưu tiên (số nhỏ trước)</span>
              <input
                type="number"
                min={1}
                value={form.priority}
                onChange={e => patchForm({ priority: e.target.value })}
                className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-rose-500"
              />
            </label>
            <label className="flex items-center gap-2 pb-2.5 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={e => patchForm({ enabled: e.target.checked })}
                className="accent-rose-500"
              />
              Bật
            </label>
          </div>
        </div>

        {draftResult && (
          <div
            className={`rounded-xl border px-3 py-2 text-xs flex items-start gap-2 ${
              draftResult.ok
                ? 'border-emerald-500/30 bg-emerald-950/20 text-emerald-200'
                : 'border-rose-500/30 bg-rose-950/20 text-rose-200'
            }`}
          >
            {draftResult.ok ? (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            ) : (
              <XCircle className="w-4 h-4 shrink-0" />
            )}
            <span>
              {draftResult.message} · {draftResult.latencyMs}ms
              {draftResult.sample ? ` · "${draftResult.sample}"` : ''}
            </span>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 disabled:opacity-60 text-xs font-semibold text-white"
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
            {editingId ? 'Lưu thay đổi' : 'Thêm vào kho'}
          </button>
          <button
            type="button"
            onClick={() => void onDraftTest()}
            disabled={draftTesting || !form.baseUrl.trim() || !form.model.trim() || !form.apiKey.trim()}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-xs font-semibold text-slate-100"
          >
            {draftTesting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
            Kiểm tra key
          </button>
        </div>
      </form>

      <div className="space-y-3">
        {accounts.length === 0 && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
            Chưa có key nào. Thêm key đầu tiên ở biểu mẫu phía trên.
          </div>
        )}

        {accounts.map(account => (
          <div
            key={account.id}
            className={`rounded-2xl border p-4 space-y-3 ${
              account.enabled ? 'border-slate-800 bg-slate-900/50' : 'border-slate-800/60 bg-slate-950/40 opacity-80'
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <ShieldCheck className="w-4 h-4 text-rose-400" />
                  <span className="text-sm font-semibold text-white">{account.label}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                    {account.providerLabel}
                  </span>
                  {account.quotaExhausted ? (
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-rose-950 text-rose-300">
                      Hết hạn mức
                    </span>
                  ) : account.enabled ? (
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300">
                      Sẵn sàng
                    </span>
                  ) : (
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-400">Đã tắt</span>
                  )}
                  <span className="text-[10px] text-slate-500">ưu tiên {account.priority}</span>
                </div>
                <p className="text-[11px] text-slate-400 mt-1 truncate">
                  {account.model} · {account.baseUrl}
                </p>
                <p className="text-[11px] text-slate-500 font-mono">{account.apiKeyMasked || 'chưa có key'}</p>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => onTest(account)}
                  disabled={busyId === account.id}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-100 disabled:opacity-50"
                >
                  {busyId === account.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <Zap className="w-3 h-3" />}
                  Kiểm tra
                </button>
                <button
                  type="button"
                  onClick={() => onToggle(account)}
                  disabled={busyId === account.id}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-100 disabled:opacity-50"
                >
                  {account.enabled ? 'Tắt' : 'Bật'}
                </button>
                <button
                  type="button"
                  onClick={() => onReset(account)}
                  disabled={busyId === account.id}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-100 disabled:opacity-50"
                >
                  Reset
                </button>
                <button
                  type="button"
                  onClick={() => startEdit(account)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-100"
                >
                  <Pencil className="w-3 h-3" /> Sửa
                </button>
                <button
                  type="button"
                  onClick={() => onDelete(account)}
                  disabled={busyId === account.id}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-950/60 hover:bg-rose-900/60 text-[11px] text-rose-200 disabled:opacity-50"
                >
                  <Trash2 className="w-3 h-3" /> Xoá
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <QuotaBar
                label="Hôm nay"
                used={account.usedTokensToday}
                limit={account.dailyTokenLimit}
                percent={account.todayPercent}
              />
              <QuotaBar
                label="Tháng này"
                used={account.usedTokensMonth}
                limit={account.monthlyTokenLimit}
                percent={account.monthPercent}
              />
            </div>

            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-slate-500">
              <span>Dùng gần nhất: {formatDate(account.lastUsedAt)}</span>
              <span>Kiểm tra: {formatDate(account.lastTestedAt)}</span>
              {account.lastTestOk != null && (
                <span className={account.lastTestOk ? 'text-emerald-400' : 'text-rose-400'}>
                  {account.lastTestOk ? 'Lần kiểm tra gần nhất: OK' : 'Lần kiểm tra gần nhất: lỗi'}
                </span>
              )}
            </div>

            {account.lastError && (
              <p className="text-[11px] text-rose-300/90 bg-rose-950/30 border border-rose-500/20 rounded-lg px-2.5 py-1.5 line-clamp-2">
                {account.lastError}
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
