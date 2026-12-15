import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation } from 'react-router-dom';
import {
  CheckCircle2,
  RefreshCw,
  Search,
  ShieldCheck,
  UserCheck,
  XCircle,
} from 'lucide-react';
import {
  approveSaleProfile,
  listSalesProfiles,
  rejectSaleProfile,
  verifySalePhone,
  type SaleProfile,
  type SaleProfileStatus,
} from '../services/salesApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
  onChanged?: () => void;
};

const STATUS_TABS: Array<{ value: string; label: string }> = [
  { value: 'all', label: 'Tất cả' },
  { value: 'pending', label: 'Chờ duyệt' },
  { value: 'approved', label: 'Đã duyệt' },
  { value: 'rejected', label: 'Bị từ chối' },
  { value: 'unverified', label: 'Chưa xác minh' },
];

const STATUS_META: Record<SaleProfileStatus, { label: string; className: string }> = {
  unverified: { label: 'Chưa xác minh', className: 'border-amber-500/30 bg-amber-500/10 text-amber-300' },
  pending: { label: 'Chờ duyệt', className: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300' },
  approved: { label: 'Đã duyệt', className: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' },
  rejected: { label: 'Bị từ chối', className: 'border-rose-500/30 bg-rose-500/10 text-rose-300' },
};

function formatDateTime(iso?: string | null): string {
  if (!iso) return '--';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '--';
  return date.toLocaleString('vi-VN', { hour12: false });
}

export default function SalesAdminPage({ onNotify, onChanged }: Props) {
  const location = useLocation();
  const highlightId = useMemo(() => {
    try {
      return new URLSearchParams(location.search).get('userId') || '';
    } catch {
      return '';
    }
  }, [location.search]);

  const [profiles, setProfiles] = useState<SaleProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [actionKey, setActionKey] = useState<string | null>(null);
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [highlight, setHighlight] = useState(highlightId);

  useEffect(() => {
    setHighlight(highlightId);
  }, [highlightId]);

  const loadProfiles = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await listSalesProfiles({ search });
        setProfiles(Array.isArray(data) ? data : []);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được danh sách hồ sơ sale.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [search, onNotify],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadProfiles(profiles.length > 0);
    }, profiles.length > 0 ? 300 : 0);
    return () => window.clearTimeout(timer);
  }, [search]);

  const counts = useMemo(() => {
    const base: Record<string, number> = { all: profiles.length };
    STATUS_TABS.forEach(tab => {
      if (tab.value !== 'all') base[tab.value] = profiles.filter(p => p.status === tab.value).length;
    });
    return base;
  }, [profiles]);

  const visible = useMemo(
    () => (statusFilter === 'all' ? profiles : profiles.filter(p => p.status === statusFilter)),
    [profiles, statusFilter],
  );

  const replaceProfile = (updated: SaleProfile) => {
    setProfiles(prev => prev.map(item => (item.user_id === updated.user_id ? updated : item)));
  };

  const handleApprove = async (profile: SaleProfile) => {
    setActionKey(`${profile.user_id}:approve`);
    try {
      const updated = await approveSaleProfile(profile.user_id);
      replaceProfile(updated);
      onNotify(`Đã duyệt hồ sơ của ${profile.name}.`, 'success');
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không duyệt được hồ sơ sale.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const handleReject = async (profile: SaleProfile) => {
    const reason = rejectReason.trim();
    if (!reason) {
      onNotify('Vui lòng nhập lý do từ chối.', 'error');
      return;
    }
    setActionKey(`${profile.user_id}:reject`);
    try {
      const updated = await rejectSaleProfile(profile.user_id, reason);
      replaceProfile(updated);
      setRejectingId(null);
      setRejectReason('');
      onNotify(`Đã từ chối hồ sơ của ${profile.name}.`, 'success');
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không từ chối được hồ sơ sale.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  const handleVerifyPhone = async (profile: SaleProfile) => {
    setActionKey(`${profile.user_id}:verify`);
    try {
      const updated = await verifySalePhone(profile.user_id);
      replaceProfile(updated);
      onNotify(`Đã xác minh số điện thoại của ${profile.name}.`, 'success');
      onChanged?.();
    } catch (error: any) {
      onNotify(error.message || 'Không xác minh được số điện thoại.', 'error');
    } finally {
      setActionKey(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold text-white">
              <UserCheck className="h-5 w-5 text-rose-400" />
              Duyệt hồ sơ Sale
            </h2>
            <p className="text-xs text-slate-400">
              Duyệt hồ sơ, xác minh số điện thoại và theo dõi điểm chất lượng sale theo phạm vi quản lý.
            </p>
          </div>
          <button
            type="button"
            onClick={() => loadProfiles()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Tải lại
          </button>
        </div>

        <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              value={search}
              onChange={event => setSearch(event.target.value)}
              placeholder="Tìm theo tên, email hoặc số điện thoại…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none"
            />
          </div>
          <select
            value={statusFilter}
            onChange={event => setStatusFilter(event.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
          >
            {STATUS_TABS.map(tab => (
              <option key={tab.value} value={tab.value}>
                {tab.label} ({counts[tab.value] ?? 0})
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && profiles.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-16 space-y-3">
          <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
          <p className="text-sm text-slate-400">Đang tải hồ sơ sale…</p>
        </div>
      ) : visible.length === 0 ? (
        <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-8 text-center text-xs text-slate-500">
          Không có hồ sơ sale phù hợp.
        </div>
      ) : (
        <div className="space-y-2.5">
          {visible.map(profile => {
            const status = (profile.status || 'unverified') as SaleProfileStatus;
            const meta = STATUS_META[status] || STATUS_META.unverified;
            const busyApprove = actionKey === `${profile.user_id}:approve`;
            const busyReject = actionKey === `${profile.user_id}:reject`;
            const busyVerify = actionKey === `${profile.user_id}:verify`;
            const isHighlighted = highlight && highlight === profile.user_id;
            return (
              <div
                key={profile.user_id}
                className={`rounded-2xl border bg-slate-900/40 p-4 ${
                  isHighlighted ? 'border-rose-500/50 ring-1 ring-rose-500/30' : 'border-slate-900'
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex min-w-0 items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-slate-800 bg-slate-950 text-sm font-bold text-rose-300">
                      {(profile.name || '?').slice(0, 1).toUpperCase()}
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-bold text-white">{profile.name}</h3>
                        <span className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${meta.className}`}>
                          {meta.label}
                        </span>
                        {profile.phone_verified ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
                            <ShieldCheck className="h-3 w-3" />
                            SĐT đã xác minh
                          </span>
                        ) : (
                          <span className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-400">
                            SĐT chưa xác minh
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-xs text-slate-400">
                        {profile.email} · {profile.phone || 'Chưa có SĐT'} · {profile.role || '--'}
                      </p>
                      {profile.rejection_reason && status === 'rejected' && (
                        <p className="mt-1 text-[11px] text-rose-300">Lý do từ chối: {profile.rejection_reason}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <div className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-center">
                      <p className="text-[10px] uppercase text-slate-500">Hạng</p>
                      <p className="text-sm font-bold text-rose-300">
                        {profile.quality?.grade || 'D'} · {profile.quality?.score ?? 0}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-4">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-1.5">
                    <p className="text-slate-500">Sàn / công ty</p>
                    <p className="font-medium text-slate-200">{profile.exchange_name || '--'}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-1.5">
                    <p className="text-slate-500">Kinh nghiệm</p>
                    <p className="font-medium text-slate-200">{profile.experience_years || 0} năm</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-1.5">
                    <p className="text-slate-500">Gửi duyệt lúc</p>
                    <p className="font-medium text-slate-200">{formatDateTime(profile.submitted_at)}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-1.5">
                    <p className="text-slate-500">Duyệt lúc</p>
                    <p className="font-medium text-slate-200">{formatDateTime(profile.reviewed_at)}</p>
                  </div>
                </div>

                {(profile.areas?.length > 0 || profile.property_types?.length > 0 || profile.teams?.length > 0) && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {(profile.areas || []).map(area => (
                      <span key={`area-${area}`} className="rounded-full border border-slate-800 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300">
                        KV: {area}
                      </span>
                    ))}
                    {(profile.property_types || []).map(type => (
                      <span key={`type-${type}`} className="rounded-full border border-slate-800 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300">
                        {type}
                      </span>
                    ))}
                    {(profile.teams || []).map(team => (
                      <span key={`team-${team.id}`} className="rounded-full border border-slate-800 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-400">
                        Team: {team.name}
                      </span>
                    ))}
                  </div>
                )}

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  {status !== 'approved' && (
                    <button
                      type="button"
                      disabled={busyApprove}
                      onClick={() => handleApprove(profile)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {busyApprove ? 'Đang duyệt…' : 'Duyệt hồ sơ'}
                    </button>
                  )}
                  {!profile.phone_verified && (
                    <button
                      type="button"
                      disabled={busyVerify}
                      onClick={() => handleVerifyPhone(profile)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-emerald-500/50 hover:text-emerald-300 disabled:opacity-50"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" />
                      {busyVerify ? 'Đang xác minh…' : 'Xác minh SĐT thủ công'}
                    </button>
                  )}
                  {status !== 'rejected' && (
                    <button
                      type="button"
                      onClick={() => {
                        setRejectingId(rejectingId === profile.user_id ? null : profile.user_id);
                        setRejectReason('');
                      }}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:border-rose-500/50 hover:text-rose-300"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Từ chối
                    </button>
                  )}
                </div>

                {rejectingId === profile.user_id && (
                  <div className="mt-2.5 flex flex-col gap-2 rounded-xl border border-rose-500/25 bg-rose-500/5 p-3 sm:flex-row">
                    <input
                      value={rejectReason}
                      onChange={event => setRejectReason(event.target.value)}
                      placeholder="Nhập lý do từ chối hồ sơ…"
                      className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busyReject}
                        onClick={() => handleReject(profile)}
                        className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                      >
                        {busyReject ? 'Đang gửi…' : 'Xác nhận từ chối'}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setRejectingId(null);
                          setRejectReason('');
                        }}
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
                      >
                        Huỷ
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
