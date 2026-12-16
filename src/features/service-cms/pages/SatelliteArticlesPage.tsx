import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, ExternalLink, Eye, Globe, RefreshCw, X } from 'lucide-react';
import { getSatelliteReport, type SatelliteArticle, type SatelliteReport } from '../services/serviceCmsApi';
import { KpiCard, serviceLabel } from '../components/ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

function text(value: unknown): string {
  if (value === null || value === undefined) return '';
  return String(value);
}

function formatDate(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('vi-VN', {
    timeZone: 'Asia/Saigon',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function approvalLabel(status?: string): string {
  if (status === 'approved') return 'Đã duyệt (được phép công khai)';
  if (status === 'rejected') return 'Từ chối';
  return 'Nháp chờ duyệt';
}

export default function SatelliteArticlesPage({ onNotify }: { onNotify: Notify }) {
  const [report, setReport] = useState<SatelliteReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [previewKey, setPreviewKey] = useState<string | null>(null);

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

  const togglePreview = (article: SatelliteArticle) => {
    const key = `${article.service_key}-${article.slug}`;
    setPreviewKey(current => (current === key ? null : key));
  };

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Globe className="h-5 w-5 shrink-0 text-rose-400" /> Bài vệ tinh & liên kết ngữ cảnh
          </h2>
          <p className="text-xs text-slate-400">
            Bài mới ở trạng thái nháp/chờ duyệt chính xác từng chữ; chỉ bài đã duyệt mới được lập chỉ mục và công khai.
            Mỗi bài có 0–3 liên kết ngữ cảnh về BĐS chỉ khi thực sự liên quan; liên kết affiliate tách riêng.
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
            <KpiCard label="Tổng tệp bài" value={report.report?.length ?? report.total} />
            <KpiCard label="Hợp lệ" value={report.valid} accent="text-emerald-300" hint="Qua kiểm tra liên kết/UTM/nội dung" />
            <KpiCard
              label="Lỗi cần sửa"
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
              <div className="space-y-2">
                {report.errors.map((entry, index) => (
                  <div key={`${entry.file || 'error'}-${index}`} className="rounded-lg border border-rose-500/20 bg-slate-950/40 p-2">
                    <p className="break-all text-[11px] font-semibold text-rose-200">
                      {entry.file || entry.slug || 'Bài vệ tinh'}
                      {entry.service_key ? ` · ${serviceLabel(entry.service_key)}` : ''}
                      {entry.title ? ` · ${entry.title}` : ''}
                    </p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[11px] text-rose-200/90">
                      {(entry.errors || []).map((message, errorIndex) => (
                        <li key={errorIndex} className="break-words">
                          {text(message)}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-3">
            {report.articles.map(article => {
              const key = `${article.service_key}-${article.slug}`;
              const isPreview = previewKey === key;
              const approved = article.approval_status === 'approved';
              return (
                <div key={key} className="min-w-0 space-y-2 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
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
                            approved
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : article.approval_status === 'rejected'
                                ? 'bg-rose-500/15 text-rose-300'
                                : 'bg-amber-500/15 text-amber-300'
                          }`}
                        >
                          {approvalLabel(article.approval_status)}
                        </span>
                        <span className="rounded-md border border-slate-700 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                          {article.robots}
                        </span>
                        <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                          sitemap: {article.sitemap ? 'có' : 'không'}
                        </span>
                        <span className="rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {article.public_visible ? 'Công khai' : 'Chưa công khai'}
                        </span>
                      </div>
                      <h3 className="mt-1 break-words text-sm font-bold text-white">{article.title}</h3>
                      <p className="mt-0.5 break-words text-[11px] text-slate-500">
                        Tác giả: {article.author || '—'} · Ngày dự kiến {formatDate(article.published_at)} · Cập nhật{' '}
                        {formatDate(article.updated_at)}
                      </p>
                      <div className="mt-1 space-y-0.5 text-[11px] text-slate-400">
                        <p className="break-all">
                          Canonical:{' '}
                          <span className="font-mono text-slate-300">
                            {article.domain_configured ? article.canonical_url : article.canonical_path}
                          </span>
                          {!article.domain_configured && (
                            <span className="ml-1 text-amber-300/90">
                              (chưa cấu hình tên miền, đang dùng đường dẫn tương đối)
                            </span>
                          )}
                        </p>
                        {article.public_url && (
                          <p className="break-all">
                            Trang công khai của dịch vụ: <span className="font-mono text-slate-300">{article.public_url}</span>
                          </p>
                        )}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => togglePreview(article)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:border-rose-500/50 hover:text-white"
                    >
                      {isPreview ? <X className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                      {isPreview ? 'Đóng xem trước' : 'Xem trước nội dung'}
                    </button>
                  </div>

                  {article.approval_note && (
                    <p className="break-words rounded-md border border-amber-500/20 bg-amber-500/5 px-2 py-1 text-[11px] text-amber-200/90">
                      {article.approval_note}
                    </p>
                  )}

                  {article.meta_title || article.meta_description ? (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-2.5 text-[11px]">
                      {article.meta_title && (
                        <p className="break-words text-slate-300">
                          <span className="text-slate-500">Tiêu đề SEO:</span> {article.meta_title}
                        </p>
                      )}
                      {article.meta_description && (
                        <p className="mt-0.5 break-words text-slate-400">
                          <span className="text-slate-500">Mô tả SEO:</span> {article.meta_description}
                        </p>
                      )}
                    </div>
                  ) : null}

                  {isPreview && (
                    <div className="space-y-1">
                      <p className="text-[11px] font-semibold text-slate-400">Xem trước nội dung bài</p>
                      <iframe
                        title={`Xem trước ${article.slug}`}
                        sandbox=""
                        srcDoc={`<!doctype html><html><head><meta charset="utf-8"><style>body{font-family:system-ui,sans-serif;line-height:1.6;padding:16px;color:#0f172a;background:#fff}img{max-width:100%;height:auto}a{color:#be123c}</style></head><body>${article.body_html || ''}</body></html>`}
                        className="h-80 w-full rounded-lg border border-slate-800 bg-white"
                      />
                    </div>
                  )}

                  <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                    <div className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
                      <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                        Liên kết nội bộ ({article.internal_links.length})
                      </p>
                      {article.internal_links.length === 0 ? (
                        <p className="text-[11px] text-slate-500">Không có liên kết nội bộ.</p>
                      ) : (
                        <ul className="space-y-1 text-[11px]">
                          {article.internal_links.map((link, index) => (
                            <li key={index} className="break-all text-slate-300">
                              <span className="font-medium text-white">{link.anchor}</span>{' '}
                              <span className="font-mono text-slate-500">→ {link.href}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                    <div className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/40 p-2.5">
                      <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                        Liên kết ngữ cảnh về BĐS ({article.bds_links.length}/3)
                      </p>
                      {article.bds_links.length === 0 ? (
                        <p className="text-[11px] text-slate-500">Không gắn liên kết BĐS (bài không cần cầu nối).</p>
                      ) : (
                        <ul className="space-y-1 text-[11px]">
                          {article.bds_links.map((link, index) => (
                            <li key={index} className="break-all text-slate-300">
                              <span className="inline-flex items-center gap-1 font-medium text-white">
                                {link.anchor} <ExternalLink className="h-3 w-3 text-slate-500" />
                              </span>
                              <div className="break-all font-mono text-[10px] text-slate-500">{link.href}</div>
                              {link.context && <div className="text-[10px] text-slate-500">{link.context}</div>}
                            </li>
                          ))}
                        </ul>
                      )}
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
                            <span className="break-all font-mono">{link.href}</span> · rel:{' '}
                            <span className="font-mono">{link.rel || '—'}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {article.sources.length > 0 && (
                    <div className="text-[11px] text-slate-400">
                      <span className="font-semibold text-slate-300">Nguồn tham khảo:</span>
                      <ul className="mt-0.5 list-disc space-y-0.5 pl-5">
                        {article.sources.map((source, index) => (
                          <li key={index} className="break-all">
                            {text(source)}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              );
            })}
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
