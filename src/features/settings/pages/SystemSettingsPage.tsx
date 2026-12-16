import React, { FormEvent } from 'react';
import type { AppSettings } from '../../../types';
import { useSystemSettings, type SettingsNotify } from '../hooks/useSystemSettings';

type Props = {
  onNotify: SettingsNotify;
  onSettingsSaved?: (settings: AppSettings) => void;
};

const inputClass =
  'w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500';

function SectionHeading({
  index,
  title,
  description,
}: {
  index: number;
  title: string;
  description: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-rose-600 text-xs font-bold text-white">
        {index}
      </span>
      <div>
        <h3 className="text-base font-bold text-white">{title}</h3>
        <p className="mt-0.5 text-xs text-slate-400">{description}</p>
      </div>
    </div>
  );
}

export default function SystemSettingsPage({ onNotify, onSettingsSaved }: Props) {
  const {
    settings,
    setSettings,
    loading,
    error,
    actionLoading,
    save,
    testTelegram,
    testAgentSync,
    syncNow,
    showOutboxStatus,
  } = useSystemSettings(onSettingsSaved);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await save(onNotify);
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-16 space-y-3">
        <div className="w-10 h-10 border-4 border-rose-500/20 border-t-rose-500 rounded-full animate-spin" />
        <p className="text-slate-400 text-sm">Đang tải cấu hình…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-5 text-sm text-rose-200">
        {error}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">Cấu hình hệ thống</h2>
        <p className="text-slate-400 text-sm">
          Tách riêng cấu hình dùng chung toàn hệ thống và cấu hình dành cho tài khoản admin / team admin.
        </p>
      </div>

      <form onSubmit={onSubmit} className="space-y-5 max-w-4xl">
        <section className="bg-slate-900/40 p-5 rounded-2xl border border-slate-900 space-y-5">
          <SectionHeading
            index={1}
            title="Cấu hình toàn hệ thống"
            description="Áp dụng cho toàn bộ tài khoản, tin đăng và trang công khai của website."
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Tên website</label>
              <input
                type="text"
                value={settings.site_name || ''}
                onChange={e => setSettings({ ...settings, site_name: e.target.value })}
                placeholder="House & Life"
                className={inputClass}
              />
            </div>
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">URL website</label>
              <input
                type="text"
                value={settings.site_url || ''}
                onChange={e => setSettings({ ...settings, site_url: e.target.value })}
                placeholder="https://ten-mien-cua-ban.vn"
                className={inputClass}
              />
            </div>
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Hotline (số liên hệ)</label>
              <input
                type="text"
                value={settings.hotline || ''}
                onChange={e => setSettings({ ...settings, hotline: e.target.value })}
                placeholder="0947 92 43 43"
                className={inputClass}
              />
            </div>
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Hotline hiển thị trên website</label>
              <input
                type="text"
                value={settings.hotline_display || ''}
                onChange={e => setSettings({ ...settings, hotline_display: e.target.value })}
                placeholder="0947 92 43 43"
                className={inputClass}
              />
            </div>
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Hạn hiển thị tin (ngày)</label>
              <input
                type="number"
                min={1}
                max={365}
                value={settings.listing_expiry_days ?? 30}
                onChange={e =>
                  setSettings({
                    ...settings,
                    listing_expiry_days: Math.max(1, Math.min(365, Number(e.target.value) || 1)),
                  })
                }
                className={inputClass}
              />
            </div>
          </div>

          <div className="border-t border-slate-800 pt-4 space-y-3">
            <h4 className="text-xs font-bold uppercase tracking-wide text-slate-300">
              Duyệt tin &amp; xác minh tài khoản
            </h4>
            <div className="flex flex-wrap gap-4 text-xs text-slate-300">
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.require_sale_approval !== false}
                  onChange={e =>
                    setSettings({ ...settings, require_sale_approval: e.target.checked })
                  }
                  className="rounded border-slate-700 bg-slate-950"
                />
                Bắt buộc hồ sơ Sale được duyệt mới được gửi tin
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.require_phone_verified_to_publish !== false}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      require_phone_verified_to_publish: e.target.checked,
                    })
                  }
                  className="rounded border-slate-700 bg-slate-950"
                />
                Bắt buộc xác minh số điện thoại trước khi đăng tin
              </label>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">OTP hết hạn sau (phút)</label>
                <input
                  type="number"
                  min={1}
                  value={settings.phone_otp_ttl_minutes ?? 10}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      phone_otp_ttl_minutes: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Chờ gửi lại OTP (giây)</label>
                <input
                  type="number"
                  min={1}
                  value={settings.phone_otp_resend_seconds ?? 60}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      phone_otp_resend_seconds: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Số lần nhập OTP tối đa</label>
                <input
                  type="number"
                  min={1}
                  value={settings.phone_otp_max_attempts ?? 5}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      phone_otp_max_attempts: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className={inputClass}
                />
              </div>
            </div>
            <p className="text-[11px] text-slate-500">
              Chính sách duyệt theo vai trò / cấp bậc tài khoản: cấu hình tại trang Kiểm duyệt tin → tab
              Chính sách duyệt.
            </p>
          </div>

          <div className="border-t border-slate-800 pt-4 space-y-3">
            <h4 className="text-xs font-bold uppercase tracking-wide text-slate-300">
              Chống trùng tin đăng (trong cùng tài khoản)
            </h4>
            <p className="text-[11px] text-slate-500">
              Chỉ phát hiện tin trùng do cùng một tài khoản đăng; tin giống nhau giữa các tài khoản khác nhau là bình thường.
            </p>
            <div className="flex flex-wrap gap-4 text-xs text-slate-300">
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.dedupe_enabled !== false}
                  onChange={e => setSettings({ ...settings, dedupe_enabled: e.target.checked })}
                  className="rounded border-slate-700 bg-slate-950"
                />
                Bật phát hiện tin trùng
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.dedupe_warn_on_create !== false}
                  onChange={e => setSettings({ ...settings, dedupe_warn_on_create: e.target.checked })}
                  className="rounded border-slate-700 bg-slate-950"
                />
                Cảnh báo khi tạo tin mới
              </label>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">
                  Ngưỡng chắc chắn trùng (%)
                </label>
                <input
                  type="number"
                  min={60}
                  max={100}
                  value={settings.dedupe_confident_threshold ?? 85}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      dedupe_confident_threshold: Math.max(60, Math.min(100, Number(e.target.value) || 85)),
                    })
                  }
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Ngưỡng nghi trùng (%)</label>
                <input
                  type="number"
                  min={30}
                  max={99}
                  value={settings.dedupe_suspected_threshold ?? 55}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      dedupe_suspected_threshold: Math.max(30, Math.min(99, Number(e.target.value) || 55)),
                    })
                  }
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Ghi nhận lead trùng</label>
                <select
                  value={settings.dedupe_lead_attribution || 'both'}
                  onChange={e =>
                    setSettings({
                      ...settings,
                      dedupe_lead_attribution: e.target.value as AppSettings['dedupe_lead_attribution'],
                    })
                  }
                  className={inputClass}
                >
                  <option value="both">Cả người đăng gốc và chủ tin chính</option>
                  <option value="origin_sale">Người đăng gốc</option>
                  <option value="canonical_owner">Chủ tin chính</option>
                </select>
              </div>
            </div>
          </div>
        </section>

        <section className="bg-slate-900/40 p-5 rounded-2xl border border-slate-900 space-y-5">
          <SectionHeading
            index={2}
            title="Cấu hình chỉ dùng cho tài khoản admin và team admin"
            description="AI Agent, khóa API, Telegram và đồng bộ VPS — chỉ phục vụ vận hành nội bộ của admin / team admin."
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Chế độ vận hành AI chính</label>
              <select
                value={settings.ai_mode}
                onChange={e => setSettings({ ...settings, ai_mode: e.target.value as AppSettings['ai_mode'] })}
                className={inputClass}
              >
                <option value="auto">Auto: Ollama local, fallback ChatGPT</option>
                <option value="ollama">Ollama Local API Client</option>
                <option value="openai">OpenAI / ChatGPT API</option>
                <option value="gemini">Google Gemini API</option>
              </select>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Giọng văn Agent định chuẩn Việt Nam</label>
              <input
                type="text"
                value={settings.agent_tone}
                onChange={e => setSettings({ ...settings, agent_tone: e.target.value })}
                placeholder="Mặc định: sang trọng và chuyên nghiệp"
                className={inputClass}
              />
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Ollama API Endpoint (Nếu chọn Ollama)</label>
              <input
                type="text"
                value={settings.ollama_endpoint}
                onChange={e => setSettings({ ...settings, ollama_endpoint: e.target.value })}
                placeholder="Mặc định: http://localhost:11434"
                className={inputClass}
              />
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">Default Model Target (Ollama)</label>
              <input
                type="text"
                value={settings.ollama_model}
                onChange={e => setSettings({ ...settings, ollama_model: e.target.value })}
                placeholder="Mặc định: qwen3:8b"
                className={inputClass}
              />
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-300">OpenAI / ChatGPT Model Fallback</label>
              <input
                type="text"
                value={settings.openai_model}
                onChange={e => setSettings({ ...settings, openai_model: e.target.value })}
                placeholder="Mặc định: gpt-5-mini"
                className={inputClass}
              />
            </div>
          </div>

          <div className="border-t border-slate-800 pt-4 space-y-4">
            <h4 className="text-sm font-bold text-white">API keys &amp; Finding AI gate</h4>
            <p className="text-xs text-slate-400">
              Crawl → keyword sàng → AI check → mới tạo lead. Key lưu trong cấu hình hệ thống (mask khi hiển thị).
              Nếu AI lỗi/thiếu key → fallback keyword.
            </p>
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={settings.finding_ai_gate_enabled !== false}
                onChange={e =>
                  setSettings({ ...settings, finding_ai_gate_enabled: e.target.checked })
                }
                className="rounded border-slate-700 bg-slate-950"
              />
              Bật AI gate trước khi tạo Finding (khuyến nghị)
            </label>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Gemini API Key</label>
                <input
                  type="password"
                  autoComplete="off"
                  value={settings.gemini_api_key || ''}
                  onChange={e => setSettings({ ...settings, gemini_api_key: e.target.value })}
                  placeholder="Dán key Gemini (để trống nếu dùng .env)"
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Kira / OpenAI API Key</label>
                <input
                  type="password"
                  autoComplete="off"
                  value={settings.openai_api_key || ''}
                  onChange={e => setSettings({ ...settings, openai_api_key: e.target.value })}
                  placeholder="Bearer key Kira (kiraai.vn) hoặc OpenAI"
                  className={inputClass}
                />
                <p className="text-[11px] text-slate-500">Base: https://kiraai.vn/api/v1 · model gợi ý: kira-mini-1.0 / kira-3.5-flash</p>
              </div>
            </div>
          </div>

          <div className="border-t border-slate-800 pt-4 space-y-4">
            <h4 className="text-sm font-bold text-white">Telegram</h4>
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={Boolean(settings.telegram_enabled)}
                onChange={e => setSettings({ ...settings, telegram_enabled: e.target.checked })}
                className="rounded border-slate-700 bg-slate-950"
              />
              Bật thông báo Telegram
            </label>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Bot token</label>
                <input
                  type="password"
                  autoComplete="off"
                  value={settings.telegram_bot_token || ''}
                  onChange={e => setSettings({ ...settings, telegram_bot_token: e.target.value })}
                  placeholder="•••••••• (không hiện lại sau lưu nếu mask)"
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Chat ID</label>
                <input
                  type="text"
                  value={settings.telegram_chat_id || ''}
                  onChange={e => setSettings({ ...settings, telegram_chat_id: e.target.value })}
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Điểm tối thiểu</label>
                <input
                  type="number"
                  value={settings.telegram_min_score ?? 70}
                  onChange={e => setSettings({ ...settings, telegram_min_score: Number(e.target.value) || 0 })}
                  className={inputClass}
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={settings.telegram_only_with_phone !== false}
                onChange={e => setSettings({ ...settings, telegram_only_with_phone: e.target.checked })}
                className="rounded border-slate-700 bg-slate-950"
              />
              Chỉ gửi khi có số điện thoại
            </label>
            <div className="flex flex-wrap gap-4 text-xs text-slate-300">
              {([
                { key: 'telegram_include_phone' as const, label: 'Gồm SĐT' },
                { key: 'telegram_include_budget' as const, label: 'Gồm ngân sách' },
                { key: 'telegram_include_location' as const, label: 'Gồm vị trí' },
                { key: 'telegram_include_link' as const, label: 'Gồm link bài' },
              ]).map(item => (
                <label key={item.key} className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={settings[item.key] !== false}
                    onChange={e => setSettings({ ...settings, [item.key]: e.target.checked })}
                    className="rounded border-slate-700 bg-slate-950"
                  />
                  {item.label}
                </label>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void testTelegram(onNotify)}
              disabled={actionLoading === 'test-telegram'}
              className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-bold text-slate-200 hover:bg-slate-900 disabled:opacity-50"
            >
              {actionLoading === 'test-telegram' ? 'Đang gửi…' : 'Test Telegram'}
            </button>
          </div>

          <div className="border-t border-slate-800 pt-4 space-y-4">
            <h4 className="text-sm font-bold text-white">AI Agent — Đồng bộ VPS</h4>
            {settings.agent_sync_enabled ? (
              <p className="rounded-lg border border-amber-800/50 bg-amber-950/30 px-3 py-2 text-[11px] text-amber-100">
                Dữ liệu mới (Source + Nội dung quét + Finding) sẽ được lưu local và đồng bộ lên VPS production.
                Máy này là bot quét / cache; CMS production lấy dữ liệu từ VPS.
              </p>
            ) : null}
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={Boolean(settings.agent_sync_enabled)}
                onChange={e => setSettings({ ...settings, agent_sync_enabled: e.target.checked })}
                className="rounded border-slate-700 bg-slate-950"
              />
              Bật đồng bộ VPS
            </label>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2 md:col-span-2">
                <label className="block text-xs font-semibold text-slate-300">VPS URL</label>
                <input
                  type="text"
                  value={settings.agent_sync_vps_url || ''}
                  onChange={e => setSettings({ ...settings, agent_sync_vps_url: e.target.value })}
                  placeholder="https://…"
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Key ID</label>
                <input
                  type="text"
                  value={settings.agent_sync_key_id || ''}
                  onChange={e => setSettings({ ...settings, agent_sync_key_id: e.target.value })}
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Secret</label>
                <input
                  type="password"
                  autoComplete="off"
                  value={settings.agent_sync_secret || ''}
                  onChange={e => setSettings({ ...settings, agent_sync_secret: e.target.value })}
                  placeholder="••••••••"
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Company ID</label>
                <input
                  type="text"
                  value={settings.agent_sync_company_id || ''}
                  onChange={e => setSettings({ ...settings, agent_sync_company_id: e.target.value })}
                  placeholder="comp-da-nang"
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Worker ID</label>
                <input
                  type="text"
                  value={settings.agent_sync_worker_id || ''}
                  onChange={e => setSettings({ ...settings, agent_sync_worker_id: e.target.value })}
                  placeholder="local-worker-1"
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Batch size</label>
                <input
                  type="number"
                  value={settings.agent_sync_batch_size ?? 20}
                  onChange={e => setSettings({ ...settings, agent_sync_batch_size: Number(e.target.value) || 1 })}
                  className={inputClass}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300">Timeout (ms)</label>
                <input
                  type="number"
                  value={settings.agent_sync_timeout_ms ?? 15000}
                  onChange={e => setSettings({ ...settings, agent_sync_timeout_ms: Number(e.target.value) || 1000 })}
                  className={inputClass}
                />
              </div>
            </div>
            <p className="text-[11px] text-slate-500">
              Secret không hiển thị lại sau lưu (mask). Để trống secret nếu không đổi.
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void testAgentSync(onNotify)}
                disabled={actionLoading === 'test-agent-sync'}
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-bold text-slate-200 hover:bg-slate-900 disabled:opacity-50"
              >
                {actionLoading === 'test-agent-sync' ? 'Đang kiểm tra…' : 'Test connection'}
              </button>
              <button
                type="button"
                onClick={() => void syncNow(onNotify)}
                disabled={actionLoading === 'flush-agent-sync'}
                className="rounded-xl border border-emerald-800/60 px-4 py-2 text-xs font-bold text-emerald-200 hover:bg-slate-900 disabled:opacity-50"
              >
                {actionLoading === 'flush-agent-sync' ? 'Đang sync…' : 'Sync now'}
              </button>
              <button
                type="button"
                onClick={() => void showOutboxStatus(onNotify)}
                disabled={actionLoading === 'status-agent-sync'}
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-bold text-slate-300 hover:bg-slate-900 disabled:opacity-50"
              >
                Xem outbox status
              </button>
            </div>
            <p className="text-[11px] text-slate-500">
              Backfill dữ liệu cũ:{' '}
              <code className="text-slate-300">npm run agent:enqueue-unsynced-data -- --apply --limit 20</code>
            </p>
          </div>
        </section>

        <div className="flex justify-end gap-3">
          <button
            type="submit"
            disabled={actionLoading === 'save-settings'}
            className="bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs py-2.5 px-6 rounded-xl shadow-md transition-all disabled:opacity-50"
          >
            {actionLoading === 'save-settings' ? 'Đang lưu thiết lập...' : 'Cập nhật thiết lập'}
          </button>
        </div>
      </form>
    </div>
  );
}
