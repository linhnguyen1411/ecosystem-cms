import { useEffect, useState } from 'react';
import { Save, X } from 'lucide-react';
import {
  updateService,
  type ServiceConfig,
  type ServiceConfigPayload,
} from '../services/serviceCmsApi';
import { inputClass } from './ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  service: ServiceConfig;
  onNotify: Notify;
  onSaved: (service: ServiceConfig) => void;
  onClose?: () => void;
};

export default function ServiceConfigForm({ service, onNotify, onSaved, onClose }: Props) {
  const [name, setName] = useState(service.name);
  const [domain, setDomain] = useState(service.domain || '');
  const [kind, setKind] = useState(service.kind || 'satellite');
  const [status, setStatus] = useState(service.status || 'planned');
  const [hotline, setHotline] = useState(service.hotline || '');
  const [publicUrl, setPublicUrl] = useState(service.public_url || '');
  const [adminUrl, setAdminUrl] = useState(service.admin_url || '');
  const [adminEnabled, setAdminEnabled] = useState(Boolean(service.admin_enabled));
  const [notes, setNotes] = useState(service.notes || '');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setName(service.name);
    setDomain(service.domain || '');
    setKind(service.kind || 'satellite');
    setStatus(service.status || 'planned');
    setHotline(service.hotline || '');
    setPublicUrl(service.public_url || '');
    setAdminUrl(service.admin_url || '');
    setAdminEnabled(Boolean(service.admin_enabled));
    setNotes(service.notes || '');
  }, [service.key, service.updated_at]);

  const save = async () => {
    if (!name.trim()) {
      onNotify('Vui lòng nhập tên dịch vụ.', 'error');
      return;
    }
    if (adminEnabled && !adminUrl.trim()) {
      onNotify('Cần nhập URL quản trị riêng trước khi bật nút điều hướng.', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload: ServiceConfigPayload = {
        name: name.trim(),
        domain: domain.trim(),
        kind,
        status,
        hotline: hotline.trim(),
        public_url: publicUrl.trim(),
        admin_url: adminUrl.trim(),
        admin_enabled: adminEnabled,
        notes: notes.trim(),
      };
      const updated = await updateService(service.key, payload);
      onSaved(updated);
      onNotify(`Đã lưu cấu hình ${updated.name}.`, 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được cấu hình dịch vụ.', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/50 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-white">Cấu hình dịch vụ {service.name}</h3>
        {onClose && (
          <button type="button" onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:text-white" aria-label="Đóng cấu hình">
            <X className="h-4 w-4" />
          </button>
        )}
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          Tên dịch vụ
          <input value={name} onChange={e => setName(e.target.value)} className={inputClass} />
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          Tên miền (chỉ lưu cấu hình, không đổi DNS/nginx)
          <input value={domain} onChange={e => setDomain(e.target.value)} placeholder="vidu.com" className={inputClass} />
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          Loại
          <select value={kind} onChange={e => setKind(e.target.value)} className={inputClass}>
            <option value="brand">Thương hiệu mẹ</option>
            <option value="flagship">Mũi nhọn</option>
            <option value="satellite">Vệ tinh</option>
            <option value="internal">Nội bộ</option>
          </select>
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          Trạng thái
          <select value={status} onChange={e => setStatus(e.target.value)} className={inputClass}>
            <option value="active">Đang hoạt động</option>
            <option value="planned">Đang lên kế hoạch</option>
            <option value="inactive">Tạm tắt</option>
          </select>
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          Hotline
          <input value={hotline} onChange={e => setHotline(e.target.value)} placeholder="Số hotline công khai" className={inputClass} />
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400 sm:col-span-1">
          URL công khai của dịch vụ
          <input
            value={publicUrl}
            onChange={e => setPublicUrl(e.target.value)}
            placeholder="https://vidu.com"
            className={inputClass}
          />
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          URL quản trị riêng của dịch vụ
          <input
            value={adminUrl}
            onChange={e => setAdminUrl(e.target.value)}
            placeholder="https://admin.vidu.com"
            className={inputClass}
          />
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400">
          Bật nút sang quản trị riêng
          <select
            value={adminEnabled ? 'on' : 'off'}
            onChange={e => setAdminEnabled(e.target.value === 'on')}
            className={inputClass}
          >
            <option value="off">Tắt</option>
            <option value="on">Bật</option>
          </select>
        </label>
        <label className="min-w-0 space-y-1 text-[11px] font-semibold text-slate-400 sm:col-span-2 lg:col-span-4">
          Ghi chú
          <input value={notes} onChange={e => setNotes(e.target.value)} className={inputClass} />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-[11px] text-slate-500">
          Thay đổi chỉ lưu cấu hình trong CMS. Không tự động sửa DNS, TLS hay nginx.
        </p>
        <button
          type="button"
          onClick={() => void save()}
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white hover:bg-rose-600 disabled:opacity-60"
        >
          <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu…' : 'Lưu cấu hình'}
        </button>
      </div>
    </div>
  );
}
