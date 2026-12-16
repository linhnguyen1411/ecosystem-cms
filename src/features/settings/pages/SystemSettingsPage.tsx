import { useCallback, useEffect, useState } from 'react';
import { Bot, RefreshCw, Save, Settings } from 'lucide-react';
import { apiRequest, getAIStatus } from '../../../services/api';
import { cacheInvalidate } from '../../../services/queryCache';
import type { AppSettings } from '../../../types';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type AIProviderStatus = {
  provider: 'ollama' | 'openai' | 'gemini';
  ok: boolean;
  model?: string;
  endpoint?: string;
  message?: string;
};

const inputClass =
  'w-full min-w-0 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white outline-none focus:border-rose-500/60';

const AI_MODES = [
  { value: 'auto', label: 'Tự động (ưu tiên nhà cung cấp khả dụng)' },
  { value: 'openai', label: 'OpenAI / Kira' },
  { value: 'gemini', label: 'Gemini' },
  { value: 'ollama', label: 'Ollama nội bộ' },
];

const PROVIDER_NAMES: Record<string, string> = {
  gemini: 'Gemini',
  openai: 'OpenAI / Kira',
  ollama: 'Ollama nội bộ',
};

type FormState = {
  site_name: string;
  site_url: string;
  hotline: string;
  ai_mode: string;
  ollama_endpoint: string;
  ollama_model: string;
  openai_model: string;
  gemini_api_key: string;
  openai_api_key: string;
};

const EMPTY_FORM: FormState = {
  site_name: '',
  site_url: '',
  hotline: '',
  ai_mode: 'auto',
  ollama_endpoint: 'http://localhost:11434',
  ollama_model: 'qwen3:8b',
  openai_model: 'gpt-5-mini',
  gemini_api_key: '',
  openai_api_key: '',
};

function hasStoredSecret(value?: string): boolean {
  return Boolean(String(value || '').trim());
}

function aiProviderMessage(provider: AIProviderStatus): string {
  if (provider.provider === 'ollama') {
    return provider.model
      ? `Model ${provider.model}${provider.endpoint ? ` · ${provider.endpoint}` : ''}`
      : 'Ollama nội bộ';
  }
  if (provider.ok) {
    return provider.model ? `Đã cấu hình · model ${provider.model}` : 'Đã cấu hình khóa truy cập';
  }
  return 'Chưa cấu hình khóa truy cập';
}

export default function SystemSettingsPage({ onNotify }: { onNotify: Notify }) {
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [hasGeminiKey, setHasGeminiKey] = useState(false);
  const [hasOpenaiKey, setHasOpenaiKey] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [aiStatus, setAiStatus] = useState<AIProviderStatus[]>([]);
  const [aiStatusLoading, setAiStatusLoading] = useState(true);
  const [aiStatusError, setAiStatusError] = useState('');

  const loadAIStatus = useCallback(async () => {
    setAiStatusLoading(true);
    setAiStatusError('');
    try {
      const rows = await getAIStatus();
      setAiStatus(Array.isArray(rows) ? rows : []);
    } catch (error: any) {
      setAiStatus([]);
      setAiStatusError(error.message || 'Không tải được trạng thái AI.');
    } finally {
      setAiStatusLoading(false);
    }
  }, []);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      cacheInvalidate('settings');
      const settings = await apiRequest<AppSettings>('/api/settings');
      setForm({
        site_name: settings.site_name || '',
        site_url: settings.site_url || '',
        hotline: settings.hotline_display || settings.hotline || '',
        ai_mode: settings.ai_mode || 'auto',
        ollama_endpoint: settings.ollama_endpoint || 'http://localhost:11434',
        ollama_model: settings.ollama_model || 'qwen3:8b',
        openai_model: settings.openai_model || 'gpt-5-mini',
        gemini_api_key: '',
        openai_api_key: '',
      });
      setHasGeminiKey(hasStoredSecret(settings.gemini_api_key));
      setHasOpenaiKey(hasStoredSecret(settings.openai_api_key));
    } catch (error: any) {
      setLoadError(error.message || 'Không tải được cấu hình hệ thống.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
    void loadAIStatus();
  }, [loadAIStatus, loadSettings]);

  const save = async () => {
    if (!form.site_name.trim()) {
      onNotify('Vui lòng nhập tên website.', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        site_name: form.site_name.trim(),
        site_url: form.site_url.trim(),
        hotline: form.hotline.trim(),
        hotline_display: form.hotline.trim(),
        ai_mode: form.ai_mode,
        ollama_endpoint: form.ollama_endpoint.trim(),
        ollama_model: form.ollama_model.trim(),
        openai_model: form.openai_model.trim(),
      };
      if (form.gemini_api_key.trim()) payload.gemini_api_key = form.gemini_api_key.trim();
      if (form.openai_api_key.trim()) payload.openai_api_key = form.openai_api_key.trim();
      await apiRequest<AppSettings>('/api/settings', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      cacheInvalidate('settings');
      onNotify('Đã lưu cấu hình hệ thống.', 'success');
      await Promise.all([loadSettings(), loadAIStatus()]);
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được cấu hình hệ thống.', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <p className="py-12 text-center text-sm text-slate-400">Đang tải cấu hình…</p>;
  }

  if (loadError) {
    return (
      <div className="space-y-2 rounded-2xl border border-rose-500/30 bg-rose-950/20 p-4 text-sm text-rose-200">
        <p>{loadError}</p>
        <button
          type="button"
          onClick={() => void loadSettings()}
          className="rounded-xl border border-rose-500/40 px-3 py-1.5 text-xs font-semibold text-rose-200"
        >
          Thử lại
        </button>
      </div>
    );
  }

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Settings className="h-5 w-5 shrink-0 text-rose-400" /> Cấu hình hệ thống
          </h2>
          <p className="text-xs text-slate-400">
            Cấu hình dùng chung và cấu hình AI một nơi duy nhất. Khóa bí mật được che, không hiển thị lại.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => {
              void loadSettings();
              void loadAIStatus();
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Tải lại
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => void save()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white hover:bg-rose-600 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu…' : 'Lưu cấu hình'}
          </button>
        </div>
      </div>

      <section className="min-w-0 space-y-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
        <h3 className="text-sm font-bold text-white">1. Thông tin chung</h3>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <label className={labelClass}>
            Tên website
            <input
              className={inputClass}
              value={form.site_name}
              onChange={e => setForm({ ...form, site_name: e.target.value })}
            />
          </label>
          <label className={labelClass}>
            URL công khai (chỉ lưu cấu hình, không đổi DNS/nginx)
            <input
              className={inputClass}
              value={form.site_url}
              placeholder="https://ten-mien-that.vn"
              onChange={e => setForm({ ...form, site_url: e.target.value })}
            />
          </label>
          <label className={labelClass}>
            Hotline hiển thị
            <input
              className={inputClass}
              value={form.hotline}
              onChange={e => setForm({ ...form, hotline: e.target.value })}
            />
          </label>
        </div>
        <p className="text-[11px] text-slate-500">
          Thay đổi chỉ lưu trong CMS; không tự sửa DNS, TLS, nginx hay dữ liệu production.
        </p>
      </section>

      <section className="min-w-0 space-y-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-white">
            <Bot className="h-4 w-4 text-rose-400" /> 2. Trạng thái AI
          </h3>
          <button
            type="button"
            onClick={() => void loadAIStatus()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-2.5 py-1.5 text-[11px] font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className={`h-3 w-3 ${aiStatusLoading ? 'animate-spin' : ''}`} /> Kiểm tra lại
          </button>
        </div>
        <p className="text-[11px] text-slate-400">
          Trạng thái lấy từ một nguồn duy nhất của hệ thống AI; không hiển thị khóa bí mật.
        </p>
        {aiStatusError ? (
          <p className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-2.5 py-2 text-[11px] text-amber-200">
            {aiStatusError}
          </p>
        ) : aiStatusLoading && aiStatus.length === 0 ? (
          <p className="text-[11px] text-slate-500">Đang tải trạng thái AI…</p>
        ) : (
          <div className="grid gap-2 sm:grid-cols-3">
            {aiStatus.map(provider => (
              <div key={provider.provider} className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="text-xs font-bold text-slate-200">
                    {PROVIDER_NAMES[provider.provider] || provider.provider}
                  </span>
                  <span
                    className={`rounded-full border px-1.5 py-0.5 text-[10px] font-semibold ${
                      provider.ok
                        ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                        : 'border-slate-700 bg-slate-800/60 text-slate-400'
                    }`}
                  >
                    {provider.ok ? 'Sẵn sàng' : 'Chưa cấu hình'}
                  </span>
                </div>
                <p className="mt-1 break-words text-[11px] text-slate-400">{aiProviderMessage(provider)}</p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="min-w-0 space-y-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
        <h3 className="text-sm font-bold text-white">3. Cấu hình AI</h3>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <label className={labelClass}>
            Chế độ ưu tiên
            <select
              className={inputClass}
              value={form.ai_mode}
              onChange={e => setForm({ ...form, ai_mode: e.target.value })}
            >
              {AI_MODES.map(option => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <label className={labelClass}>
            Model OpenAI / Kira
            <input
              className={inputClass}
              value={form.openai_model}
              onChange={e => setForm({ ...form, openai_model: e.target.value })}
            />
          </label>
          <label className={labelClass}>
            Model Ollama nội bộ
            <input
              className={inputClass}
              value={form.ollama_model}
              onChange={e => setForm({ ...form, ollama_model: e.target.value })}
            />
          </label>
          <label className={`${labelClass} sm:col-span-2 lg:col-span-3`}>
            Địa chỉ Ollama nội bộ
            <input
              className={inputClass}
              value={form.ollama_endpoint}
              onChange={e => setForm({ ...form, ollama_endpoint: e.target.value })}
            />
          </label>
          <label className={labelClass}>
            Khóa Gemini
            <input
              className={inputClass}
              type="password"
              autoComplete="off"
              value={form.gemini_api_key}
              placeholder={hasGeminiKey ? 'Đã cấu hình — nhập mới để thay' : 'Chưa cấu hình'}
              onChange={e => setForm({ ...form, gemini_api_key: e.target.value })}
            />
          </label>
          <label className={labelClass}>
            Khóa OpenAI / Kira
            <input
              className={inputClass}
              type="password"
              autoComplete="off"
              value={form.openai_api_key}
              placeholder={hasOpenaiKey ? 'Đã cấu hình — nhập mới để thay' : 'Chưa cấu hình'}
              onChange={e => setForm({ ...form, openai_api_key: e.target.value })}
            />
          </label>
        </div>
        <p className="text-[11px] text-slate-500">
          Để trống ô khóa để giữ nguyên khóa đang lưu. Khóa mới chỉ được gửi khi bạn nhập và sẽ không hiển thị lại sau khi lưu.
        </p>
      </section>
    </div>
  );
}

const labelClass = 'space-y-1 text-[11px] font-semibold text-slate-400';
