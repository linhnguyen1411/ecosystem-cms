import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, ExternalLink, Globe, RefreshCw } from 'lucide-react';
import { getSatelliteReport, type SatelliteReport } from '../services/serviceCmsApi';
import { KpiCard, serviceLabel } from '../components/ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

function text(value: unknown): string {
  if (value === null || value === undefined) return '';
  return String(value);
}

export default function SatelliteArticlesPage({ onNotify }: { onNotify: Notify }) {
  const [report, setReport] = useState<SatelliteReport | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getSatelliteReport();
        setReport(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được báo cáo bài vệ tinh.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [onNotify],
  );

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Globe className="h-5 w-5 text-rose-400" /> Bài vệ tinh & liên kết ngữ cảnh về BĐS
          </h2>
          <p className="text-xs text-slate-400">
            Mỗi bài có 1–3 liên kết biên tập về BĐS kèm UTM đo lường; liên kết affiliate tách riêng; không link sitewide/spam.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load(true)}
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Kiểm tra lại
        </button>
      </div>

      {loading && !report ? (
        <p className="py-12 text-center text-sm text-slate-400">Đang kiểm tra bài vệ tinh…</p>
      ) : report ? (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <KpiCard label="Tổng bài" value={report.total} />
            <KpiCard label="Hợp lệ" value={report.valid} accent="text-emerald-300" hint="Qua kiểm tra liên kết/UTM/nội dung" />
            <KpiCard
              label="Lỗi"
              value={report.errors.length}
              accent={report.errors.length > 0 ? 'text-rose-300' : 'text-slate-300'}
            />
            <KpiCard label="Dịch vụ có bài" value={new Set(report.articles.map(item => item.service_key)).size} />
          </div>

          {report.errors.length > 0 && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-3">
              <p className="mb-1 flex items-center gap-1.5 text-xs font-bold text-rose-300">
                <AlertTriangle className="h-3.5 w-3.5" /> Lỗi cần sửa
              </p>
              <ul className="list-disc space-y-0.5 pl-5 text-[11px] text-rose-200/90">
                {report.errors.map((error, index) => (
                  <li key={index}>{JSON.stringify(error)}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="space-y-3">
            {report.articles.map(article => (
              <div
                key={`${article.service_key}-${article.slug}`}
                className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] font-semibold text-slate-300">
                        {serviceLabel(article.service_key)}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                        <CheckCircle2 className="h-3 w-3" /> Hợp lệ
                      </span>
                      <span
                        className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                          article.approval_status === 'approved'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : 'bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        {article.approval_status === 'approved' ? 'Đã duyệt (công khai)' : 'Nháp chờ duyệt'}
                      </span>
                      <span className="rounded-md border border-slate-700 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                        {article.robots}
                      </span>
                      <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                        sitemap: {article.sitemap ? 'có' : 'không'}
                      </span>
                    </div>
                    <h3 className="mt-1 text-sm font-bold text-white">{article.title}</h3>
                    <p className="text-[11px] text-slate-500">
                      Tác giả: {article.author} · Ngày dự kiến {article.published_at} · Cập nhật {article.updated_at} · Canonical:{' '}
                      <span className="font-mono">{article.canonical_path}</span>
                    </p>
                  </div>
                </div>

                {article.approval_note && (
                  <p className="rounded-md border border-amber-500/20 bg-amber-500/5 px-2 py-1 text-[11px] text-amber-200/90">
                    {article.approval_note}
                  </p>
                )}

                <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
                    <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Liên kết nội bộ ({article.internal_links.length})
                    </p>
                    <ul className="space-y-1 text-[11px]">
                      {article.internal_links.map((link, index) => (
                        <li key={index} className="break-all text-slate-300">
                          <span className="font-medium text-white">{link.anchor}</span>{' '}
                          <span className="font-mono text-slate-500">→ {link.href}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
                    <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Liên kết biên tập về BĐS ({article.bds_links.length}) + UTM
                    </p>
                    <ul className="space-y-1 text-[11px]">
                      {article.bds_links.map((link, index) => (
                        <li key={index} className="break-all text-slate-300">
                          <span className="inline-flex items-center gap-1 font-medium text-white">
                            {link.anchor} <ExternalLink className="h-3 w-3 text-slate-500" />
                          </span>
                          <div className="font-mono text-[10px] text-slate-500">{link.href}</div>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                {article.affiliate_links.length > 0 && (
                  <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-2.5">
                    <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-amber-300/90">
                      Liên kết affiliate riêng ({article.affiliate_links.length})
                    </p>
                    <ul className="space-y-1 text-[11px] text-slate-300">
                      {article.affiliate_links.map((link, index) => (
                        <li key={index} className="break-all">
                          <span className="font-medium text-white">{link.anchor}</span> ·{' '}
                          <span className="font-mono">{link.href}</span> · rel:{' '}
                          <span className="font-mono">{link.rel || '—'}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {article.sources.length > 0 && (
                  <p className="text-[11px] text-slate-400">
                    <span className="font-semibold text-slate-300">Nguồn:</span> {article.sources.map(text).join(' · ')}
                  </p>
                )}
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
          Không tải được báo cáo bài vệ tinh.
        </div>
      )}
    </div>
  );
}
