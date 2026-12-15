import { useEffect, useMemo, useState } from 'react';
import { ExternalLink, RefreshCw, Save, Trash2 } from 'lucide-react';
import type { AppSettings, Property } from '../../../types';
import { getSettings, saveSettings } from '../../../services/api';
import {
  PILLAR_PAGES,
  evaluatePillarIndexability,
  listPillarPages,
  type PillarContentOverride,
  type PillarPageDef,
} from '../../../seo/pillarClusters';

const KIND_LABELS: Record<PillarPageDef['kind'], string> = {
  pillar: 'Pillar',
  cluster: 'Cluster',
  price: 'Giá',
  area: 'Khu vực',
  'area-hub': 'Khu vực – hub',
  project: 'Dự án',
  comparison: 'So sánh',
  rental: 'Cho thuê',
  knowledge: 'Kiến thức',
  tool: 'Công cụ',
};

type Draft = {
  metaTitle: string;
  metaDescription: string;
  h1: string;
  intro: string;
  priceNote: string;
  ctaLabel: string;
  faqs: Array<{ question: string; answer: string }>;
};

function toDraft(def: PillarPageDef, override?: PillarContentOverride): Draft {
  return {
    metaTitle: override?.metaTitle || '',
    metaDescription: override?.metaDescription || '',
    h1: override?.h1 || '',
    intro: override?.intro || '',
    priceNote: override?.priceNote || '',
    ctaLabel: override?.ctaLabel || '',
    faqs: override?.faqs?.length ? override.faqs : def.faqs,
  };
}

export default function PillarContentAdmin() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [properties, setProperties] = useState<Property[]>([]);
  const [selectedPath, setSelectedPath] = useState<string>(PILLAR_PAGES[0]?.path || '/nam-hoa-xuan');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');

  const pages = useMemo(() => listPillarPages(), []);
  const overrides = settings?.pillar_content_overrides || {};
  const selected = useMemo(
    () => pages.find(page => page.path === selectedPath),
    [pages, selectedPath],
  );

  const load = async () => {
    setLoading(true);
    setMessage('');
    try {
      const [settingsData, propertyResponse] = await Promise.all([
        getSettings(),
        fetch('/api/public/properties').then(response => response.json()).catch(() => ({ data: [] })),
      ]);
      setSettings(settingsData);
      setProperties(Array.isArray(propertyResponse?.data) ? propertyResponse.data : []);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Không tải được cấu hình');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (selected) setDraft(toDraft(selected, overrides[selected.path]));
  }, [selectedPath, settings]);

  const indexability = useMemo(
    () => (selected ? evaluatePillarIndexability(selected.path, properties) : null),
    [selected, properties],
  );

  const save = async () => {
    if (!selected || !draft || !settings) return;
    setSaving(true);
    setMessage('');
    try {
      const nextOverride: PillarContentOverride = {
        metaTitle: draft.metaTitle.trim() || undefined,
        metaDescription: draft.metaDescription.trim() || undefined,
        h1: draft.h1.trim() || undefined,
        intro: draft.intro.trim() || undefined,
        priceNote: draft.priceNote.trim() || undefined,
        ctaLabel: draft.ctaLabel.trim() || undefined,
        faqs: draft.faqs.filter(faq => faq.question.trim() && faq.answer.trim()),
        updatedAt: new Date().toISOString(),
      };
      const nextSettings: AppSettings = {
        ...settings,
        pillar_content_overrides: {
          ...overrides,
          [selected.path]: nextOverride,
        },
      };
      const saved = await saveSettings(nextSettings);
      setSettings(saved);
      setMessage(`Đã lưu nội dung cho ${selected.path}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Lưu thất bại');
    } finally {
      setSaving(false);
    }
  };

  const removeOverride = async () => {
    if (!selected || !settings) return;
    setSaving(true);
    setMessage('');
    try {
      const next = { ...overrides };
      delete next[selected.path];
      const saved = await saveSettings({ ...settings, pillar_content_overrides: next });
      setSettings(saved);
      setMessage(`Đã xóa ghi đè — ${selected.path} dùng nội dung gốc.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Xóa thất bại');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <p className="text-sm text-slate-400">Đang tải nội dung pillar…</p>;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Pillar &amp; Cluster</h2>
          <p className="text-xs text-slate-500">
            Nội dung độc nhất theo trang · FAQ · CTA · ghi đè lưu trong settings (chỉ owner)
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {message && (
        <div className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-3 text-sm text-slate-200">{message}</div>
      )}

      <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="max-h-[70vh] space-y-1 overflow-y-auto rounded-xl border border-slate-800 bg-slate-900/60 p-2">
          {pages.map(page => {
            const active = page.path === selectedPath;
            return (
              <button
                key={page.path}
                type="button"
                onClick={() => {
                  setSelectedPath(page.path);
                  setMessage('');
                }}
                className={`w-full rounded-lg px-3 py-2 text-left text-xs ${
                  active ? 'bg-invest-blue text-white' : 'text-slate-300 hover:bg-slate-800'
                }`}
              >
                <span className="block truncate font-semibold">{page.title}</span>
                <span className={`block truncate ${active ? 'text-white/70' : 'text-slate-500'}`}>
                  {page.path} · {KIND_LABELS[page.kind]}
                  {overrides[page.path] ? ' · đã sửa' : ''}
                </span>
              </button>
            );
          })}
        </div>

        {selected && draft ? (
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-sm font-bold text-white">{selected.title}</p>
                <p className="text-xs text-slate-500">{selected.path}</p>
              </div>
              <div className="flex items-center gap-2">
                {indexability ? (
                  <span
                    className={`rounded-full px-2.5 py-1 text-2xs font-bold ${
                      indexability.indexable
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : 'bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {indexability.indexable
                      ? `Index · ${indexability.availableCount} tin`
                      : `Noindex · ${indexability.availableCount}/${indexability.minListings} tin`}
                  </span>
                ) : null}
                <a
                  href={selected.path}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300"
                >
                  Mở trang <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>

            <label className="block text-xs font-semibold text-slate-400">
              Meta title
              <input
                value={draft.metaTitle}
                onChange={event => setDraft({ ...draft, metaTitle: event.target.value })}
                placeholder={selected.metaTitle}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </label>

            <label className="block text-xs font-semibold text-slate-400">
              Meta description
              <textarea
                value={draft.metaDescription}
                onChange={event => setDraft({ ...draft, metaDescription: event.target.value })}
                placeholder={selected.metaDescription}
                rows={2}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </label>

            <label className="block text-xs font-semibold text-slate-400">
              H1 (để trống dùng mặc định)
              <input
                value={draft.h1}
                onChange={event => setDraft({ ...draft, h1: event.target.value })}
                placeholder={selected.title}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </label>

            <label className="block text-xs font-semibold text-slate-400">
              Đoạn mở đầu
              <textarea
                value={draft.intro}
                onChange={event => setDraft({ ...draft, intro: event.target.value })}
                placeholder={selected.intro}
                rows={3}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </label>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-xs font-semibold text-slate-400">
                Ghi chú giá (hiển thị dưới bảng giá)
                <input
                  value={draft.priceNote}
                  onChange={event => setDraft({ ...draft, priceNote: event.target.value })}
                  placeholder={selected.priceBlock?.note || ''}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                />
              </label>
              <label className="block text-xs font-semibold text-slate-400">
                Nhãn CTA đầu tiên
                <input
                  value={draft.ctaLabel}
                  onChange={event => setDraft({ ...draft, ctaLabel: event.target.value })}
                  placeholder={selected.ctas[0]?.label || ''}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                />
              </label>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-semibold text-slate-400">FAQ (hiển thị + JSON-LD)</p>
              {draft.faqs.map((faq, index) => (
                <div key={index} className="space-y-1 rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                  <input
                    value={faq.question}
                    onChange={event => {
                      const faqs = [...draft.faqs];
                      faqs[index] = { ...faq, question: event.target.value };
                      setDraft({ ...draft, faqs });
                    }}
                    placeholder="Câu hỏi"
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                  />
                  <textarea
                    value={faq.answer}
                    onChange={event => {
                      const faqs = [...draft.faqs];
                      faqs[index] = { ...faq, answer: event.target.value };
                      setDraft({ ...draft, faqs });
                    }}
                    placeholder="Trả lời"
                    rows={2}
                    className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100"
                  />
                </div>
              ))}
              <button
                type="button"
                onClick={() => setDraft({ ...draft, faqs: [...draft.faqs, { question: '', answer: '' }] })}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
              >
                + Thêm FAQ
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                type="button"
                onClick={save}
                disabled={saving}
                className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-invest-blue px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              >
                <Save className="h-4 w-4" /> {saving ? 'Đang lưu…' : 'Lưu ghi đè'}
              </button>
              <button
                type="button"
                onClick={removeOverride}
                disabled={saving || !overrides[selected.path]}
                className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-rose-500/40 px-4 py-2 text-sm font-semibold text-rose-300 disabled:opacity-40"
              >
                <Trash2 className="h-4 w-4" /> Xóa ghi đè
              </button>
              {overrides[selected.path]?.updatedAt ? (
                <span className="text-2xs text-slate-500">
                  Cập nhật {new Date(overrides[selected.path].updatedAt).toLocaleString('vi-VN')}
                </span>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
