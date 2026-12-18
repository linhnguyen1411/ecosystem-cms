import type { ReactNode } from 'react';

export const inputClass =
  'w-full min-w-0 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-rose-500/60';

export const smallInputClass =
  'w-full min-w-0 rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1.5 text-xs text-white outline-none focus:border-rose-500/60';

export function dataStatusMeta(status?: string | null): {
  label: string;
  className: string;
  description: string;
} {
  if (status === 'real') {
    return {
      label: 'Dữ liệu thật',
      className: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
      description: 'Sự kiện đo lường thật đã ghi nhận.',
    };
  }
  if (status === 'partial') {
    return {
      label: 'Dữ liệu một phần',
      className: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
      description: 'Một phần nguồn số đã nối; phần còn lại chưa đủ dữ liệu thật.',
    };
  }
  if (status === 'sample') {
    return {
      label: 'Dữ liệu mẫu',
      className: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
      description: 'Chỉ có dữ liệu mẫu, chưa nối dữ liệu thật.',
    };
  }
  return {
    label: 'Chưa nối dữ liệu',
    className: 'border-slate-700 bg-slate-900/70 text-slate-400',
    description: 'Chưa có sự kiện đo lường thật trong kỳ.',
  };
}

export function healthMeta(status?: string | null): { label: string; className: string } {
  if (status === 'online') return { label: 'Hoạt động', className: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' };
  if (status === 'offline') return { label: 'Không phản hồi', className: 'border-rose-500/40 bg-rose-500/10 text-rose-300' };
  if (status === 'degraded') return { label: 'Suy giảm', className: 'border-amber-500/40 bg-amber-500/10 text-amber-300' };
  if (status === 'not_connected') return { label: 'Chưa cấu hình', className: 'border-slate-700 bg-slate-900/70 text-slate-400' };
  return { label: 'Chưa kiểm tra', className: 'border-slate-700 bg-slate-900/70 text-slate-400' };
}

export function StatusBadge({ status }: { status?: string | null }) {
  const meta = dataStatusMeta(status);
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${meta.className}`}>
      {meta.label}
    </span>
  );
}

export function HealthBadge({ status }: { status?: string | null }) {
  const meta = healthMeta(status);
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${meta.className}`}>
      {meta.label}
    </span>
  );
}

export function serviceLabel(key: string): string {
  if (key === 'houseandlife') return 'House & Life';
  if (key === 'bds') return 'BĐS';
  if (key === 'varena') return 'V-Arena';
  if (key === 'nongsan') return 'Nông Sản Xanh';
  if (key === 'iqkids') return 'IQ Kids';
  if (key === 'giaitri') return 'Giải trí';
  return key;
}

export const SERVICE_ORDER = ['houseandlife', 'bds', 'varena', 'iqkids', 'nongsan', 'giaitri'] as const;

export function KpiCard({
  label,
  value,
  hint,
  accent = 'text-white',
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  accent?: string;
}) {
  return (
    <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
      <p className="text-[11px] font-medium text-slate-400">{label}</p>
      <p className={`mt-1 text-xl font-bold leading-tight break-words ${accent}`}>{value}</p>
      {hint && <p className="mt-0.5 text-[11px] text-slate-500">{hint}</p>}
    </div>
  );
}

export function DataNoteBanner({ status, note }: { status?: string | null; note?: string }) {
  const meta = dataStatusMeta(status);
  return (
    <div className="flex min-w-0 flex-col gap-1 rounded-xl border border-slate-800 bg-slate-900/40 px-3 py-2 sm:flex-row sm:items-center sm:gap-3">
      <StatusBadge status={status} />
      <p className="break-words text-xs text-slate-400">{note || meta.description}</p>
    </div>
  );
}
