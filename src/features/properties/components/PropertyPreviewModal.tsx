import React, { useEffect, useState } from 'react';
import { AlertCircle, ExternalLink, Eye, MapPin, Phone, X } from 'lucide-react';
import { getPropertyPreview, type PropertyPreviewData } from '../../../services/api';
import { formatArea, formatPrice } from '../../../utils/propertyDisplay';

const STATUS_LABELS: Record<string, string> = {
  draft: 'Bản nháp',
  pending: 'Chờ duyệt',
  available: 'Đang đăng',
  deposited: 'Đã đặt cọc',
  sold: 'Đã bán',
  expired: 'Hết hạn',
  rejected: 'Bị từ chối',
  hidden: 'Đã ẩn',
};

type Props = {
  propertyId: string | null;
  onClose: () => void;
};

export default function PropertyPreviewModal({ propertyId, onClose }: Props) {
  const [data, setData] = useState<PropertyPreviewData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!propertyId) return;
    let active = true;
    setLoading(true);
    setError('');
    setData(null);
    getPropertyPreview(propertyId)
      .then(result => {
        if (active) setData(result);
      })
      .catch((err: any) => {
        if (active) setError(err?.message || 'Không tải được bản xem trước.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [propertyId]);

  if (!propertyId) return null;

  const preview = data?.preview;
  const gallery = (preview?.gallery_images || []).filter(Boolean);
  const cover = gallery[0] || preview?.images || '';
  const statusLabel = data ? STATUS_LABELS[data.status] || data.status : '';

  return (
    <div
      className="fixed inset-0 z-[70] flex items-start justify-center overflow-y-auto bg-black/80 p-3 backdrop-blur-sm sm:items-center sm:p-4"
      onClick={event => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-2xl overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between gap-2 border-b border-slate-800 bg-slate-950/70 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <Eye className="h-4 w-4 shrink-0 text-rose-400" />
            <div className="min-w-0">
              <p className="text-sm font-bold text-white">Xem trước như khách</p>
              <p className="truncate text-[11px] text-slate-500">
                Giao diện công khai · không gồm ghi chú nội bộ
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:border-slate-700 hover:text-white"
            aria-label="Đóng xem trước"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {loading && (
          <div className="px-4 py-10 text-center text-sm text-slate-400">Đang tải bản xem trước…</div>
        )}
        {error && !loading && (
          <div className="m-4 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {data && preview && !loading && (
          <div className="max-h-[75vh] space-y-3 overflow-y-auto p-4">
            <div
              className={`flex flex-wrap items-center gap-2 rounded-xl border px-3 py-2 text-xs ${
                data.is_public
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
                  : 'border-amber-500/30 bg-amber-500/10 text-amber-200'
              }`}
            >
              <span className="font-bold">{statusLabel || data.status}</span>
              <span className="text-current/80">
                {data.is_public
                  ? 'Tin đang hiển thị công khai trên website.'
                  : 'Tin chưa công khai — chỉ người xem trước mới thấy.'}
              </span>
              {data.has_pending_edits && (
                <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-bold">
                  Có chỉnh sửa chờ duyệt
                </span>
              )}
            </div>

            {data.rejection_reason && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                <p className="font-semibold">Lý do từ chối gần nhất</p>
                <p>{data.rejection_reason}</p>
              </div>
            )}

            <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950">
              {cover ? (
                <img src={cover} alt={preview.title || ''} className="aspect-[16/9] w-full object-cover" />
              ) : (
                <div className="flex aspect-[16/9] items-center justify-center text-xs text-slate-600">
                  Chưa có ảnh
                </div>
              )}
              {gallery.length > 1 && (
                <div className="flex gap-1.5 overflow-x-auto p-2">
                  {gallery.map((src, index) => (
                    <img
                      key={`${src}-${index}`}
                      src={src}
                      alt=""
                      className="h-12 w-16 shrink-0 rounded-md border border-slate-800 object-cover"
                    />
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-start justify-between gap-3">
                <h3 className="text-base font-bold leading-snug text-white">{preview.title}</h3>
                <span className="shrink-0 whitespace-nowrap rounded-lg bg-rose-600 px-2 py-1 text-xs font-extrabold text-white">
                  {formatPrice(Number(preview.price) || 0, preview.transaction_type)}
                </span>
              </div>
              <p className="flex items-center gap-1 text-xs text-slate-400">
                <MapPin className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                <span>{preview.location || 'Chưa cập nhật vị trí'}</span>
              </p>
              <div className="flex flex-wrap gap-1.5 text-[11px] text-slate-300">
                <span className="rounded border border-slate-800 bg-slate-950 px-2 py-0.5">
                  {preview.transaction_type || 'Bán'} · {preview.type || '—'}
                </span>
                {formatArea(preview.area) && (
                  <span className="rounded border border-slate-800 bg-slate-950 px-2 py-0.5">
                    {formatArea(preview.area)}
                  </span>
                )}
                {preview.legal_status && (
                  <span className="rounded border border-slate-800 bg-slate-950 px-2 py-0.5">
                    {preview.legal_status}
                  </span>
                )}
                {preview.direction && (
                  <span className="rounded border border-slate-800 bg-slate-950 px-2 py-0.5">
                    {preview.direction}
                  </span>
                )}
              </div>
              {(preview.selling_points || []).length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {(preview.selling_points || []).slice(0, 8).map((point, index) => (
                    <span
                      key={`${point}-${index}`}
                      className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300"
                    >
                      ✓ {point}
                    </span>
                  ))}
                </div>
              )}
              <p className="whitespace-pre-line pt-1 text-xs leading-relaxed text-slate-300">
                {preview.rich_description || preview.description || 'Chưa có mô tả.'}
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs">
              <span className="flex items-center gap-1.5 font-semibold text-slate-200">
                <Phone className="h-3.5 w-3.5 text-rose-400" />
                Hotline hiển thị: {data.hotline}
              </span>
              {data.public_url && (
                <a
                  href={data.public_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-rose-300 hover:text-rose-200"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Link công khai
                </a>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
