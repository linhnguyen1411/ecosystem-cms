import React, { useEffect, useState } from 'react';
import { Check, Copy, Megaphone, Sparkles, X, XCircle } from 'lucide-react';
import {
  generatePropertyShareTemplates,
  getPropertyShareTemplates,
  reviewPropertyShareTemplate,
  type PropertyShareTemplate,
} from '../../../services/api';

const TEMPLATE_STATUS: Record<string, { label: string; className: string }> = {
  pending_approval: {
    label: 'Chờ người duyệt',
    className: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  },
  approved: {
    label: 'Đã duyệt',
    className: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  },
  rejected: {
    label: 'Bị từ chối',
    className: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  },
};

type Props = {
  propertyId: string | null;
  propertyTitle?: string;
  canReview: boolean;
  onClose: () => void;
  onNotify: (message: string, type?: 'success' | 'error' | 'info') => void;
};

export default function ShareTemplatesModal({
  propertyId,
  propertyTitle,
  canReview,
  onClose,
  onNotify,
}: Props) {
  const [templates, setTemplates] = useState<PropertyShareTemplate[]>([]);
  const [requiresHuman, setRequiresHuman] = useState(true);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('');

  useEffect(() => {
    if (!propertyId) return;
    let active = true;
    setLoading(true);
    setError('');
    setTemplates([]);
    setRejectingId(null);
    setRejectReason('');
    getPropertyShareTemplates(propertyId)
      .then(data => {
        if (!active) return;
        setTemplates(data.templates || []);
        setRequiresHuman(data.requires_human_approval !== false);
      })
      .catch((err: any) => {
        if (active) setError(err?.message || 'Không tải được mẫu nội dung.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [propertyId]);

  if (!propertyId) return null;

  const handleGenerate = async () => {
    setBusy('generate');
    setError('');
    try {
      const data = await generatePropertyShareTemplates(propertyId);
      setTemplates(data.templates || []);
      setRequiresHuman(data.requires_human_approval !== false);
      setRejectingId(null);
      onNotify('Đã tạo mẫu Fanpage/Group. Cần người có quyền duyệt trước khi đăng.', 'success');
    } catch (err: any) {
      onNotify(err?.message || 'Không tạo được mẫu nội dung.', 'error');
    } finally {
      setBusy(null);
    }
  };

  const handleCopy = async (template: PropertyShareTemplate) => {
    try {
      await navigator.clipboard.writeText(template.content);
      onNotify(`Đã sao chép mẫu ${template.label}.`, 'success');
    } catch {
      onNotify('Không sao chép được nội dung.', 'error');
    }
  };

  const handleReview = async (template: PropertyShareTemplate, action: 'approve' | 'reject') => {
    if (action === 'reject' && !rejectReason.trim()) {
      onNotify('Vui lòng nhập lý do từ chối mẫu nội dung.', 'error');
      return;
    }
    setBusy(`${action}-${template.id}`);
    try {
      const data = await reviewPropertyShareTemplate(
        propertyId,
        template.id,
        action,
        action === 'reject' ? rejectReason.trim() : undefined,
      );
      setTemplates(data.templates || []);
      setRejectingId(null);
      setRejectReason('');
      onNotify(
        action === 'approve'
          ? `Đã duyệt mẫu ${template.label}. Bạn có thể sao chép để tự đăng.`
          : `Đã từ chối mẫu ${template.label}.`,
        'success',
      );
    } catch (err: any) {
      onNotify(err?.message || 'Không cập nhật được trạng thái mẫu.', 'error');
    } finally {
      setBusy(null);
    }
  };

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
            <Megaphone className="h-4 w-4 shrink-0 text-rose-400" />
            <div className="min-w-0">
              <p className="text-sm font-bold text-white">Mẫu nội dung Fanpage / Group</p>
              <p className="truncate text-[11px] text-slate-500">
                {propertyTitle || 'Bất động sản'}
                {requiresHuman ? ' · Bắt buộc người duyệt trước khi đăng' : ''}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:border-slate-700 hover:text-white"
            aria-label="Đóng mẫu nội dung"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[75vh] space-y-3 overflow-y-auto p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-[11px] text-slate-400">
            <span>Hệ thống không tự đăng lên Fanpage/Group. Mọi nội dung cần người duyệt và tự sao chép đăng.</span>
            <button
              type="button"
              disabled={busy === 'generate'}
              onClick={() => void handleGenerate()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy === 'generate' ? 'Đang tạo…' : templates.length ? 'Tạo lại mẫu' : 'Tạo mẫu'}
            </button>
          </div>

          {loading && (
            <p className="py-8 text-center text-xs text-slate-400">Đang tải mẫu nội dung…</p>
          )}
          {error && !loading && (
            <p className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {error}
            </p>
          )}
          {!loading && !error && templates.length === 0 && (
            <p className="py-6 text-center text-xs text-slate-500">
              Chưa có mẫu nội dung. Bấm “Tạo mẫu” để sinh mẫu từ tin đăng.
            </p>
          )}

          {templates.map(template => {
            const status = TEMPLATE_STATUS[template.status] || {
              label: template.status,
              className: 'border-slate-700 bg-slate-950 text-slate-300',
            };
            const isPending = template.status === 'pending_approval';
            return (
              <div
                key={template.id}
                className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-white">{template.label}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${status.className}`}>
                      {status.label}
                    </span>
                    <span className="rounded-full border border-slate-800 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-500">
                      Không tự đăng
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleCopy(template)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 hover:border-rose-500/40 hover:text-white"
                  >
                    <Copy className="h-3 w-3" />
                    Sao chép
                  </button>
                </div>

                <pre className="max-h-44 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-900 bg-slate-950 p-2.5 font-sans text-[11px] leading-relaxed text-slate-300">
                  {template.content}
                </pre>

                {template.rejection_reason && (
                  <p className="rounded-lg border border-rose-500/25 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
                    Lý do từ chối: {template.rejection_reason}
                  </p>
                )}

                {canReview && isPending && (
                  <div className="space-y-2">
                    {rejectingId === template.id ? (
                      <div className="flex flex-wrap gap-1.5">
                        <input
                          value={rejectReason}
                          onChange={event => setRejectReason(event.target.value)}
                          placeholder="Nhập lý do từ chối…"
                          className="min-w-[180px] flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-[11px] text-slate-100 focus:border-rose-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={Boolean(busy)}
                          onClick={() => void handleReview(template, 'reject')}
                          className="rounded-lg bg-rose-600 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                        >
                          Xác nhận từ chối
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setRejectingId(null);
                            setRejectReason('');
                          }}
                          className="rounded-lg border border-slate-700 px-3 py-1.5 text-[11px] font-semibold text-slate-300 hover:text-white"
                        >
                          Hủy
                        </button>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          disabled={Boolean(busy)}
                          onClick={() => void handleReview(template, 'approve')}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
                        >
                          <Check className="h-3.5 w-3.5" />
                          {busy === `approve-${template.id}` ? 'Đang duyệt…' : 'Duyệt mẫu'}
                        </button>
                        <button
                          type="button"
                          disabled={Boolean(busy)}
                          onClick={() => {
                            setRejectingId(template.id);
                            setRejectReason('');
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-[11px] font-semibold text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Từ chối
                        </button>
                      </div>
                    )}
                  </div>
                )}
                {!canReview && isPending && (
                  <p className="text-[11px] text-slate-500">
                    Cần người có quyền duyệt để duyệt mẫu trước khi đăng.
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
