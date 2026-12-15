import React, { useState } from 'react';
import { AlertTriangle, Loader2, X } from 'lucide-react';
import type { DedupeWarningItem } from '../../../services/api';
import type { Property } from '../../../types';
import { formatPrice } from '../../../utils/propertyDisplay';
import { getPropertyThumbnailUrl } from '../../../utils/propertyImage';

type Props = {
  warnings: DedupeWarningItem[];
  busy?: boolean;
  onCancel: () => void;
  onConfirmDistinct: (reason: string) => void;
  onSkip: () => void;
};

function confidenceLabel(warning: DedupeWarningItem): string {
  return warning.confidence === 'confident' ? 'Trùng chắc chắn' : 'Nghi trùng';
}

export default function DuplicateWarningModal({ warnings, busy, onCancel, onConfirmDistinct, onSkip }: Props) {
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  const submitDistinct = () => {
    if (reason.trim().length < 10) {
      setError('Mô tả điểm khác biệt ít nhất 10 ký tự.');
      return;
    }
    setError('');
    onConfirmDistinct(reason.trim());
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-amber-500/30 bg-slate-900 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 bg-amber-500/10 px-4 py-3">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
            <div>
              <h3 className="text-sm font-bold text-white">Cảnh báo tin có thể trùng tài sản</h3>
              <p className="mt-0.5 text-xs text-amber-200/80">
                Hệ thống tìm thấy {warnings.length} tin khớp trong cùng tài khoản. Kiểm tra trước khi xuất bản để tránh nhiều URL cho cùng một tài sản.
              </p>
            </div>
          </div>
          <button type="button" onClick={onCancel} className="text-slate-400 hover:text-white" aria-label="Đóng">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-2 overflow-y-auto p-3">
          {warnings.map(warning => {
            const property = warning.property as unknown as Property;
            return (
              <div key={warning.property.id} className="flex gap-2.5 rounded-xl border border-slate-800 bg-slate-950/60 p-2">
                <img
                  src={getPropertyThumbnailUrl(property, 0, { width: 320, format: 'webp' })}
                  alt=""
                  className="h-16 w-24 shrink-0 rounded object-cover"
                  loading="lazy"
                />
                <div className="min-w-0 flex-1 text-[11px] text-slate-300">
                  <p className="truncate font-semibold text-white">{warning.property.title}</p>
                  <p>
                    {formatPrice(warning.property.price || 0, warning.property.transaction_type)} · {warning.property.area || '--'} m² ·{' '}
                    {warning.property.type || '--'} · {warning.property.location || '--'}
                  </p>
                  <p>Sale: {warning.property.seller_name} · Đăng {warning.property.created_at?.slice(0, 10) || '--'}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-1">
                    <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${warning.confidence === 'confident' ? 'bg-rose-500/15 text-rose-300' : 'bg-amber-500/15 text-amber-300'}`}>
                      {confidenceLabel(warning)} · {warning.score}/100
                    </span>
                    {warning.evidence.slice(0, 3).map(item => (
                      <span key={item} className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">{item}</span>
                    ))}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div className="space-y-2 border-t border-slate-800 p-3">
          <label className="block text-[11px] text-slate-400">
            Nếu là tài sản khác, mô tả điểm khác biệt (bắt buộc, từ 10 ký tự):
            <textarea
              value={reason}
              onChange={event => setReason(event.target.value)}
              rows={2}
              placeholder="VD: lô liền kề khác vị trí, cùng dự án nhưng hướng Tây, giá chủ đổi..."
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-200 outline-none focus:border-rose-500"
            />
          </label>
          {error && <p className="text-[11px] text-rose-300">{error}</p>}
          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={onCancel}
              disabled={busy}
              className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
            >
              Quay lại kiểm tra
            </button>
            <button
              type="button"
              onClick={onSkip}
              disabled={busy}
              className="rounded-lg border border-amber-500/40 px-3 py-2 text-xs text-amber-200 hover:bg-amber-500/10"
            >
              Vẫn đăng, bỏ qua cảnh báo
            </button>
            <button
              type="button"
              onClick={submitDistinct}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-40"
            >
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Xác nhận tài sản khác
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
