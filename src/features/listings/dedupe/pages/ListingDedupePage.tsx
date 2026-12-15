import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  GitMerge,
  Loader2,
  MapPin,
  RefreshCw,
  Settings2,
  ShieldCheck,
  Unlink,
  User,
} from 'lucide-react';
import type { AuthUser, Property } from '../../../../types';
import {
  approveDedupeRedirect,
  getDedupeCandidates,
  getDedupePair,
  getDedupeWeeklyReport,
  mergeDedupeListings,
  unmergeDedupeListing,
  updateDedupeSettings,
  type DedupeCandidatesResponse,
  type DedupeCluster,
  type DedupeMemberSummary,
  type DedupeSettingsView,
  type DedupeWeeklyReportView,
} from '../../../../services/api';
import { formatArea, formatPrice } from '../../../../utils/propertyDisplay';
import { getPropertyThumbnailUrl } from '../../../../utils/propertyImage';
import { isUserSuperAdmin } from '../../../../app/navigation/sidebarConfig';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  currentUser: AuthUser;
  onNotify: Notify;
};

type TabKey = 'clusters' | 'merged' | 'report' | 'settings';

type ClusterSelection = {
  canonicalId: string;
  duplicateIds: string[];
  reason: string;
  approveRedirect: boolean;
  supplyNotes: Record<string, string>;
};

function formatDate(iso?: string): string {
  if (!iso) return '--';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '--';
  return `${String(date.getDate()).padStart(2, '0')}/${String(date.getMonth() + 1).padStart(2, '0')}/${date.getFullYear()}`;
}

function confidenceBadge(confidence: 'confident' | 'suspected') {
  return confidence === 'confident'
    ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
    : 'border-amber-500/30 bg-amber-500/10 text-amber-300';
}

function memberImage(member: DedupeMemberSummary): string {
  return getPropertyThumbnailUrl(member as unknown as Property, 0, { width: 320, format: 'webp' });
}

function emptySelection(cluster: DedupeCluster): ClusterSelection {
  return {
    canonicalId: cluster.recommendedCanonicalId,
    duplicateIds: cluster.members
      .map(member => member.id)
      .filter(id => id !== cluster.recommendedCanonicalId),
    reason: '',
    approveRedirect: false,
    supplyNotes: {},
  };
}

function StatTile({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
      <p className="text-[10px] uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-lg font-bold text-white">{value}</p>
      {hint && <p className="text-[10px] text-slate-500">{hint}</p>}
    </div>
  );
}

function MemberCard({
  member,
  role,
  onMakeCanonical,
  onToggleDuplicate,
}: {
  member: DedupeMemberSummary;
  role: 'canonical' | 'duplicate' | 'unselected';
  onMakeCanonical: () => void;
  onToggleDuplicate: () => void;
}) {
  const lastPrice = member.price_history?.[member.price_history.length - 1];
  return (
    <div
      className={`flex w-64 shrink-0 flex-col overflow-hidden rounded-xl border ${
        role === 'canonical'
          ? 'border-emerald-500/50 bg-emerald-500/5'
          : role === 'duplicate'
            ? 'border-rose-500/40 bg-rose-500/5'
            : 'border-slate-800 bg-slate-950/50'
      }`}
    >
      <div className="relative h-28 w-full bg-slate-900">
        <img src={memberImage(member)} alt={member.title} className="h-full w-full object-cover" loading="lazy" />
        <div className="absolute left-2 top-2 flex items-center gap-1">
          <label className="flex cursor-pointer items-center gap-1 rounded bg-slate-950/80 px-1.5 py-0.5 text-[10px] text-slate-200">
            <input
              type="radio"
              checked={role === 'canonical'}
              onChange={onMakeCanonical}
              className="accent-emerald-500"
            />
            Tin chính
          </label>
          <label className="flex cursor-pointer items-center gap-1 rounded bg-slate-950/80 px-1.5 py-0.5 text-[10px] text-slate-200">
            <input
              type="checkbox"
              checked={role === 'duplicate'}
              onChange={onToggleDuplicate}
              disabled={role === 'canonical'}
              className="accent-rose-500"
            />
            Trùng
          </label>
        </div>
        <span className="absolute right-2 top-2 rounded bg-slate-950/80 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
          {member.completeness}% đủ
        </span>
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-2.5 text-[11px] text-slate-300">
        <p className="line-clamp-2 font-semibold text-white" title={member.title}>{member.title}</p>
        <p className="text-sm font-bold text-rose-300">{formatPrice(member.price || 0, member.transaction_type)}</p>
        <p>{member.area ? `${member.area} m²` : '--'} · {member.type || '--'}</p>
        <p className="flex items-center gap-1 text-slate-400">
          <MapPin className="h-3 w-3 shrink-0" />
          <span className="line-clamp-1">{member.location || member.project_name || '--'}</span>
        </p>
        {(member.block || member.lot) && (
          <p className="text-slate-400">Block {member.block || '--'} · Lô {member.lot || '--'}</p>
        )}
        <p className="text-slate-400">Pháp lý: {member.legal_status || '--'}</p>
        <p className="flex items-center gap-1 text-slate-400">
          <User className="h-3 w-3" /> {member.seller_name}
        </p>
        <p className="text-slate-500">Đăng: {formatDate(member.created_at)} · Sửa: {formatDate(member.updated_at)}</p>
        {lastPrice && (
          <p className="text-slate-500">
            Giá cũ: {formatPrice(lastPrice.previous_price || lastPrice.price, member.transaction_type)} → {formatPrice(lastPrice.price, member.transaction_type)}
          </p>
        )}
        <p className="text-slate-500">Trạng thái: {member.sale_status}</p>
      </div>
    </div>
  );
}

function ClusterCard({
  cluster,
  selection,
  onChange,
  onMerge,
  busy,
  onCompare,
}: {
  cluster: DedupeCluster;
  selection: ClusterSelection;
  onChange: (next: ClusterSelection) => void;
  onMerge: () => void;
  busy: boolean;
  onCompare: () => void;
}) {
  const [open, setOpen] = useState(false);
  const pairRows = useMemo(() => {
    const byId = new Map(cluster.members.map(member => [member.id, member]));
    return cluster.pairs
      .slice()
      .sort((a, b) => b.score - a.score)
      .slice(0, 4)
      .map(pair => ({
        ...pair,
        firstTitle: byId.get(pair.firstId)?.title || pair.firstId,
        secondTitle: byId.get(pair.secondId)?.title || pair.secondId,
      }));
  }, [cluster]);

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60">
      <button
        type="button"
        onClick={() => setOpen(prev => !prev)}
        className="flex w-full items-center gap-2 px-3 py-2.5 text-left"
      >
        {open ? <ChevronDown className="h-4 w-4 text-slate-400" /> : <ChevronRight className="h-4 w-4 text-slate-400" />}
        <span className="text-sm font-semibold text-white">{cluster.members.length} tin cùng tài sản</span>
        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${confidenceBadge(cluster.confidence)}`}>
          {cluster.confidence === 'confident' ? 'Trùng chắc chắn' : 'Nghi trùng'} · {cluster.maxScore}/100
        </span>
        <span className="ml-auto text-[11px] text-slate-500">{cluster.pairs.length} cặp so khớp</span>
      </button>

      {open && (
        <div className="space-y-3 border-t border-slate-800 p-3">
          <div className="flex gap-2 overflow-x-auto pb-1">
            {cluster.members.map(member => {
              const role = selection.canonicalId === member.id
                ? 'canonical'
                : selection.duplicateIds.includes(member.id)
                  ? 'duplicate'
                  : 'unselected';
              return (
                <MemberCard
                  key={member.id}
                  member={member}
                  role={role}
                  onMakeCanonical={() => onChange({
                    ...selection,
                    canonicalId: member.id,
                    duplicateIds: selection.duplicateIds.filter(id => id !== member.id),
                  })}
                  onToggleDuplicate={() => {
                    if (selection.canonicalId === member.id) return;
                    onChange({
                      ...selection,
                      duplicateIds: selection.duplicateIds.includes(member.id)
                        ? selection.duplicateIds.filter(id => id !== member.id)
                        : [...selection.duplicateIds, member.id],
                    });
                  }}
                />
              );
            })}
          </div>

          <div className="grid gap-2 rounded-lg border border-slate-800 bg-slate-950/50 p-2.5 text-[11px] sm:grid-cols-2">
            <div>
              <p className="mb-1 font-semibold text-slate-300">Cặp khớp mạnh nhất</p>
              {pairRows.map(pair => (
                <p key={`${pair.firstId}-${pair.secondId}`} className="truncate text-slate-400">
                  {pair.score}/100 · {pair.firstTitle} ↔ {pair.secondTitle}
                </p>
              ))}
            </div>
            <div className="sm:text-right">
              <button
                type="button"
                onClick={onCompare}
                className="rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
              >
                So sánh song song
              </button>
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-[1fr_auto]">
            <textarea
              value={selection.reason}
              onChange={event => onChange({ ...selection, reason: event.target.value })}
              placeholder="Lý do gộp (bắt buộc): cùng lô, cùng chủ, trùng ảnh..."
              rows={2}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-slate-200 outline-none focus:border-rose-500"
            />
            <div className="flex flex-col justify-center gap-1.5 text-[11px] text-slate-300">
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={selection.approveRedirect}
                  onChange={event => onChange({ ...selection, approveRedirect: event.target.checked })}
                  className="accent-emerald-500"
                />
                301 tin trùng về tin chính
              </label>
              <button
                type="button"
                disabled={busy || selection.duplicateIds.length === 0 || selection.reason.trim().length < 5}
                onClick={onMerge}
                className="flex items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-40"
              >
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitMerge className="h-3.5 w-3.5" />}
                Gộp {selection.duplicateIds.length} tin
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function PairCompare({
  data,
  onClose,
}: {
  data: { first: DedupeMemberSummary; second: DedupeMemberSummary; score: number; breakdown: { evidence: string[]; conflicts: string[]; points: Record<string, number> } };
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4" onClick={onClose}>
      <div
        className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-slate-700 bg-slate-900 p-4"
        onClick={event => event.stopPropagation()}
      >
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">So sánh cặp · {data.score}/100</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-white">Đóng</button>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          {[data.first, data.second].map(member => (
            <div key={member.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2 text-[11px] text-slate-300">
              <img src={memberImage(member)} alt={member.title} className="mb-2 h-32 w-full rounded object-cover" />
              <p className="font-semibold text-white">{member.title}</p>
              <p>{formatPrice(member.price || 0, member.transaction_type)} · {formatArea(member.area) || '--'} · {member.type}</p>
              <p>{member.location}</p>
              <p>Sale: {member.seller_name} · Đăng {formatDate(member.created_at)}</p>
              <p>Đủ dữ liệu: {member.completeness}%</p>
              {(member.price_history || []).slice(-3).map(entry => (
                <p key={`${entry.changed_at}-${entry.price}`} className="text-slate-500">
                  {formatDate(entry.changed_at)}: {formatPrice(entry.previous_price || entry.price)} → {formatPrice(entry.price)}
                </p>
              ))}
            </div>
          ))}
        </div>
        <div className="mt-3 grid gap-2 text-[11px] sm:grid-cols-2">
          <div>
            <p className="font-semibold text-emerald-300">Bằng chứng trùng</p>
            {data.breakdown.evidence.map(item => <p key={item} className="text-slate-300">• {item}</p>)}
            {!data.breakdown.evidence.length && <p className="text-slate-500">Không có</p>}
          </div>
          <div>
            <p className="font-semibold text-amber-300">Khác biệt / xung đột</p>
            {data.breakdown.conflicts.map(item => <p key={item} className="text-slate-300">• {item}</p>)}
            {!data.breakdown.conflicts.length && <p className="text-slate-500">Không có</p>}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function ListingDedupePage({ currentUser, onNotify }: Props) {
  const [tab, setTab] = useState<TabKey>('clusters');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<DedupeCandidatesResponse | null>(null);
  const [report, setReport] = useState<DedupeWeeklyReportView | null>(null);
  const [settingsDraft, setSettingsDraft] = useState<DedupeSettingsView | null>(null);
  const [selections, setSelections] = useState<Record<string, ClusterSelection>>({});
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [pairCompare, setPairCompare] = useState<Parameters<typeof PairCompare>[0]['data'] | null>(null);

  const isSuper = isUserSuperAdmin(currentUser);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [candidates, weekly] = await Promise.all([
        getDedupeCandidates(),
        getDedupeWeeklyReport().catch(() => null),
      ]);
      setData(candidates);
      setSettingsDraft(candidates.settings);
      setReport(weekly);
      setSelections(prev => {
        const next: Record<string, ClusterSelection> = {};
        for (const cluster of candidates.clusters) {
          next[cluster.id] = prev[cluster.id] || emptySelection(cluster);
        }
        return next;
      });
    } catch (err: any) {
      setError(err?.message || 'Không tải được dữ liệu chống trùng.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleMerge = async (cluster: DedupeCluster) => {
    const selection = selections[cluster.id] || emptySelection(cluster);
    setBusyKey(`merge-${cluster.id}`);
    try {
      await mergeDedupeListings({
        canonicalId: selection.canonicalId,
        duplicateIds: selection.duplicateIds,
        reason: selection.reason.trim(),
        approveRedirect: selection.approveRedirect,
        supplyNotes: selection.supplyNotes,
      });
      onNotify(`Đã gộp ${selection.duplicateIds.length} tin vào tin chính.`, 'success');
      await load();
    } catch (err: any) {
      onNotify(err?.message || 'Không thể gộp tin.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  const handleUnmerge = async (duplicateId: string) => {
    setBusyKey(`unmerge-${duplicateId}`);
    try {
      await unmergeDedupeListing(duplicateId, 'Admin tách gộp');
      onNotify('Đã tách tin khỏi nhóm gộp.', 'success');
      await load();
    } catch (err: any) {
      onNotify(err?.message || 'Không thể tách gộp.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  const handleApprove = async (duplicate: DedupeMemberSummary, approved: boolean) => {
    setBusyKey(`approve-${duplicate.id}`);
    try {
      await approveDedupeRedirect(duplicate.id, approved);
      onNotify(approved ? 'Đã duyệt 301 về tin chính.' : 'Đã bỏ duyệt 301.', 'success');
      await load();
    } catch (err: any) {
      onNotify(err?.message || 'Không thể cập nhật 301.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  const handleCompare = async (cluster: DedupeCluster) => {
    const selection = selections[cluster.id] || emptySelection(cluster);
    const firstId = selection.canonicalId;
    const secondId = selection.duplicateIds[0];
    if (!firstId || !secondId) {
      onNotify('Chọn tin chính và ít nhất một tin trùng để so sánh.', 'info');
      return;
    }
    setBusyKey(`pair-${cluster.id}`);
    try {
      const pair = await getDedupePair(firstId, secondId);
      setPairCompare({ first: pair.first, second: pair.second, score: pair.score, breakdown: pair.breakdown });
    } catch (err: any) {
      onNotify(err?.message || 'Không tải được cặp so sánh.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveSettings = async () => {
    if (!settingsDraft) return;
    setBusyKey('settings');
    try {
      const saved = await updateDedupeSettings(settingsDraft);
      setSettingsDraft(saved);
      onNotify('Đã lưu cấu hình chống trùng.', 'success');
      await load();
    } catch (err: any) {
      onNotify(err?.message || 'Không thể lưu cấu hình.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Đang quét tin trùng…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
        <p className="flex items-center gap-2 font-semibold"><AlertTriangle className="h-4 w-4" /> {error}</p>
        <button type="button" onClick={() => void load()} className="mt-2 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white">
          Thử lại
        </button>
      </div>
    );
  }

  const summary = data?.summary;
  const tabs: Array<{ key: TabKey; label: string }> = [
    { key: 'clusters', label: `Cụm nghi trùng${summary ? ` (${summary.open_clusters})` : ''}` },
    { key: 'merged', label: `Đã gộp${summary ? ` (${summary.merged_duplicates})` : ''}` },
    { key: 'report', label: 'Báo cáo tuần' },
    ...(isSuper ? [{ key: 'settings' as TabKey, label: 'Cấu hình' }] : []),
  ];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <ShieldCheck className="h-5 w-5 text-emerald-400" /> Chống tin trùng & nguồn hàng
          </h2>
          <p className="text-sm text-slate-400">
            Chỉ so trùng tin trong cùng một tài khoản đăng tin (A trùng A mới tính; A trùng B là bình thường). Tin trùng nội bộ được gộp về tin chính và 301 sau khi duyệt.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Quét lại
        </button>
      </div>

      {summary && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <StatTile label="Cụm nghi trùng" value={summary.open_clusters} hint={`${summary.confident_clusters} trùng chắc chắn`} />
          <StatTile label="Tin đã gộp" value={summary.merged_duplicates} />
          <StatTile label="Chờ duyệt 301" value={summary.pending_redirect} />
          <StatTile
            label="Tỷ lệ trùng"
            value={report ? `${Math.round(report.duplicate_rate * 100)}%` : '--'}
            hint={report ? `${report.duplicate_listings}/${report.total_listings} tin` : undefined}
          />
        </div>
      )}

      {data?.disabled && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Chống trùng đang tắt trong cấu hình. Bật lại để quét tự động.
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-slate-800 pb-1">
        {tabs.map(item => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
              tab === item.key ? 'bg-rose-600 text-white' : 'text-slate-400 hover:bg-slate-800'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'clusters' && (
        <div className="space-y-2">
          {!data?.clusters.length && (
            <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-6 text-center text-sm text-emerald-200">
              <CheckCircle2 className="mx-auto mb-2 h-6 w-6" />
              Không còn cụm tin nghi trùng cần duyệt.
            </div>
          )}
          {data?.clusters.map(cluster => (
            <ClusterCard
              key={cluster.id}
              cluster={cluster}
              selection={selections[cluster.id] || emptySelection(cluster)}
              onChange={next => setSelections(prev => ({ ...prev, [cluster.id]: next }))}
              onMerge={() => void handleMerge(cluster)}
              onCompare={() => void handleCompare(cluster)}
              busy={busyKey === `merge-${cluster.id}` || busyKey === `pair-${cluster.id}`}
            />
          ))}
        </div>
      )}

      {tab === 'merged' && (
        <div className="space-y-2">
          {!data?.mergedGroups.length && (
            <p className="rounded-xl border border-slate-800 bg-slate-950/40 p-6 text-center text-sm text-slate-400">
              Chưa gộp tin nào.
            </p>
          )}
          {data?.mergedGroups.map(group => (
            <div key={group.group_id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
              <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded bg-slate-800 px-2 py-0.5 font-semibold text-slate-200">Nhóm {group.group_id}</span>
                <span className="text-slate-400">{group.duplicates.length} tin trùng</span>
                {group.pending_redirect > 0 && (
                  <span className="rounded bg-amber-500/10 px-2 py-0.5 text-amber-300">{group.pending_redirect} chờ 301</span>
                )}
              </div>
              {group.canonical ? (
                <div className="flex items-center gap-3 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-2">
                  <img src={memberImage(group.canonical)} alt="" className="h-14 w-20 rounded object-cover" />
                  <div className="min-w-0 flex-1 text-[11px] text-slate-300">
                    <p className="truncate font-semibold text-white">{group.canonical.title}</p>
                    <p>{formatPrice(group.canonical.price || 0, group.canonical.transaction_type)} · {formatArea(group.canonical.area) || '--'} · {group.canonical.seller_name}</p>
                    <p className="text-emerald-300">Tin chính · index</p>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-rose-300">Thiếu tin chính (dữ liệu cũ) — hãy gộp lại cụm.</p>
              )}
              <div className="mt-2 space-y-1.5">
                {group.duplicates.map(duplicate => (
                  <div key={duplicate.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/50 p-2 text-[11px] text-slate-300">
                    <img src={memberImage(duplicate)} alt="" className="h-10 w-14 rounded object-cover" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium text-white">{duplicate.title}</p>
                      <p>{formatPrice(duplicate.price || 0, duplicate.transaction_type)} · Sale nguồn: {duplicate.seller_name} · điểm {duplicate.dedupe?.score ?? '--'}</p>
                    </div>
                    <span className={`rounded px-1.5 py-0.5 text-[10px] ${duplicate.dedupe?.redirect_approved ? 'bg-emerald-500/10 text-emerald-300' : 'bg-slate-800 text-slate-400'}`}>
                      {duplicate.dedupe?.redirect_approved ? '301 đã duyệt' : 'noindex'}
                    </span>
                    <button
                      type="button"
                      disabled={busyKey === `approve-${duplicate.id}`}
                      onClick={() => void handleApprove(duplicate, !duplicate.dedupe?.redirect_approved)}
                      className="rounded border border-slate-700 px-2 py-1 text-[10px] hover:bg-slate-800"
                    >
                      {duplicate.dedupe?.redirect_approved ? 'Bỏ 301' : 'Duyệt 301'}
                    </button>
                    <button
                      type="button"
                      disabled={busyKey === `unmerge-${duplicate.id}`}
                      onClick={() => void handleUnmerge(duplicate.id)}
                      className="flex items-center gap-1 rounded border border-rose-500/40 px-2 py-1 text-[10px] text-rose-300 hover:bg-rose-500/10"
                    >
                      <Unlink className="h-3 w-3" /> Tách
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'report' && (
        <div className="space-y-3">
          {!report ? (
            <p className="text-sm text-slate-400">Chưa có dữ liệu báo cáo.</p>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <StatTile label="Tổng tin hoạt động" value={report.total_listings} />
                <StatTile label="Tin trùng" value={report.duplicate_listings} hint={`${Math.round(report.duplicate_rate * 100)}%`} />
                <StatTile label="Thiếu dữ liệu (<60%)" value={report.missing_data} />
                <StatTile label="Quá hạn chưa cập nhật" value={report.stale_listings} />
              </div>
              <div className="grid gap-2 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <p className="mb-1.5 text-xs font-semibold text-slate-200">Trùng theo sale</p>
                  <table className="w-full text-[11px]">
                    <thead className="text-slate-500">
                      <tr><th className="text-left font-normal">Sale</th><th className="text-right font-normal">Tổng</th><th className="text-right font-normal">Trùng</th></tr>
                    </thead>
                    <tbody>
                      {report.by_seller.slice(0, 10).map(row => (
                        <tr key={row.seller} className="border-t border-slate-800/60">
                          <td className="py-1 text-slate-300">{row.seller}</td>
                          <td className="text-right text-slate-400">{row.total}</td>
                          <td className="text-right text-rose-300">{row.duplicates}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <p className="mb-1.5 text-xs font-semibold text-slate-200">Trùng theo khu vực</p>
                  <table className="w-full text-[11px]">
                    <thead className="text-slate-500">
                      <tr><th className="text-left font-normal">Khu vực</th><th className="text-right font-normal">Tổng</th><th className="text-right font-normal">Trùng</th></tr>
                    </thead>
                    <tbody>
                      {report.by_area.slice(0, 10).map(row => (
                        <tr key={row.area} className="border-t border-slate-800/60">
                          <td className="py-1 text-slate-300">{row.area}</td>
                          <td className="text-right text-slate-400">{row.total}</td>
                          <td className="text-right text-rose-300">{row.duplicates}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              {!!report.missing_data_listings.length && (
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-[11px]">
                  <p className="mb-1 font-semibold text-slate-200">Tin thiếu dữ liệu</p>
                  <div className="flex flex-wrap gap-1.5">
                    {report.missing_data_listings.slice(0, 20).map(item => (
                      <span key={item.id} className="rounded border border-amber-500/30 bg-amber-500/5 px-1.5 py-0.5 text-amber-200">
                        {item.title} · {item.completeness}%
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <p className="text-[10px] text-slate-500">Tạo lúc {new Date(report.generated_at).toLocaleString('vi-VN')}</p>
            </>
          )}
        </div>
      )}

      {tab === 'settings' && settingsDraft && (
        <div className="max-w-2xl space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-white"><Settings2 className="h-4 w-4" /> Cấu hình chống trùng</p>
          <label className="flex items-center gap-2 text-slate-300">
            <input type="checkbox" checked={settingsDraft.enabled} onChange={event => setSettingsDraft({ ...settingsDraft, enabled: event.target.checked })} className="accent-rose-500" />
            Bật phát hiện trùng
          </label>
          <label className="flex items-center gap-2 text-slate-300">
            <input type="checkbox" checked={settingsDraft.warnOnCreate} onChange={event => setSettingsDraft({ ...settingsDraft, warnOnCreate: event.target.checked })} className="accent-rose-500" />
            Cảnh báo trước khi đăng tin mới
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1 text-slate-400">
              Ngưỡng trùng chắc chắn (0-100)
              <input
                type="number" min={60} max={100}
                value={settingsDraft.confidentThreshold}
                onChange={event => setSettingsDraft({ ...settingsDraft, confidentThreshold: Number(event.target.value) })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-slate-200"
              />
            </label>
            <label className="space-y-1 text-slate-400">
              Ngưỡng nghi trùng (0-100)
              <input
                type="number" min={30} max={99}
                value={settingsDraft.suspectedThreshold}
                onChange={event => setSettingsDraft({ ...settingsDraft, suspectedThreshold: Number(event.target.value) })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-slate-200"
              />
            </label>
            <label className="space-y-1 text-slate-400">
              Ghi nhận lead cho
              <select
                value={settingsDraft.leadAttribution}
                onChange={event => setSettingsDraft({ ...settingsDraft, leadAttribution: event.target.value as DedupeSettingsView['leadAttribution'] })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-slate-200"
              >
                <option value="both">Cả sale nguồn và chủ tin chính</option>
                <option value="origin_sale">Sale nguồn hàng</option>
                <option value="canonical_owner">Chủ tin chính</option>
              </select>
            </label>
            <label className="space-y-1 text-slate-400">
              Số ngày quá hạn cập nhật
              <input
                type="number" min={7} max={365}
                value={settingsDraft.expiryDays}
                onChange={event => setSettingsDraft({ ...settingsDraft, expiryDays: Number(event.target.value) })}
                className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-slate-200"
              />
            </label>
          </div>
          <button
            type="button"
            onClick={() => void handleSaveSettings()}
            disabled={busyKey === 'settings'}
            className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-40"
          >
            {busyKey === 'settings' ? 'Đang lưu…' : 'Lưu cấu hình'}
          </button>
        </div>
      )}

      {pairCompare && <PairCompare data={pairCompare} onClose={() => setPairCompare(null)} />}
    </div>
  );
}
