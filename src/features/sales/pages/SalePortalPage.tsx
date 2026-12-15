import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  IdCard,
  RefreshCw,
  Send,
  ShieldCheck,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSaleProfile,
  sendSalePhoneCode,
  submitSaleProfile,
  updateSaleProfile,
  verifySalePhoneCode,
  type PhoneCodeResult,
  type SaleProfile,
  type SaleProfileStatus,
} from '../services/salesApi';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  onNotify: Notify;
};

const AREA_OPTIONS = [
  'Nam Hòa Xuân',
  'Hòa Quý',
  'Hòa Hải',
  'Hòa Xuân',
  'Khuê Trung',
  'Hòa Cường',
  'Hải Châu',
  'Sơn Trà',
  'Ngũ Hành Sơn',
  'Liên Chiểu',
  'Thanh Khê',
  'Cẩm Lệ',
  'Hòa Vang',
  'Toàn Đà Nẵng',
];

const PROPERTY_TYPE_OPTIONS = [
  'Nhà phố',
  'Đất nền',
  'Căn hộ',
  'Shophouse',
  'Biệt thự',
  'Nhà vườn',
  'Kho xưởng',
  'Mặt bằng',
  'Dự án',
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

function mergeOptions(base: string[], selected: string[]): string[] {
  const result = [...base];
  selected.forEach(item => {
    if (item && !result.includes(item)) result.push(item);
  });
  return result;
}

function StatTile({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
      <p className="text-[10px] uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-base font-bold text-white">{value}</p>
      {hint && <p className="text-[10px] text-slate-500">{hint}</p>}
    </div>
  );
}

function MultiSelectField({
  label,
  options,
  values,
  draft,
  onDraftChange,
  onChange,
}: {
  label: string;
  options: string[];
  values: string[];
  draft: string;
  onDraftChange: (value: string) => void;
  onChange: (values: string[]) => void;
}) {
  const merged = mergeOptions(options, values);
  return (
    <div className="space-y-1.5">
      <label className="block text-xs font-semibold text-slate-400">{label}</label>
      <div className="flex gap-2">
        <select
          value={draft}
          onChange={event => onDraftChange(event.target.value)}
          className="flex-1 min-w-0 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-rose-500 focus:outline-none"
        >
          <option value="">-- Chọn --</option>
          {merged.map(option => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={!draft || values.includes(draft)}
          onClick={() => {
            if (!draft || values.includes(draft)) return;
            onChange([...values, draft]);
            onDraftChange('');
          }}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:border-rose-500/50 hover:text-white disabled:opacity-40"
        >
          <Send className="h-3.5 w-3.5" />
          Thêm
        </button>
      </div>
      {values.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {values.map(value => (
            <span
              key={value}
              className="inline-flex items-center gap-1 rounded-full border border-rose-500/25 bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium text-rose-200"
            >
              {value}
              <button
                type="button"
                onClick={() => onChange(values.filter(item => item !== value))}
                className="text-rose-300 hover:text-white"
                aria-label={`Bỏ ${value}`}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export default function SalePortalPage({ onNotify }: Props) {
  const [profile, setProfile] = useState<SaleProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [sendingCode, setSendingCode] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [code, setCode] = useState('');
  const [phoneInfo, setPhoneInfo] = useState<PhoneCodeResult | null>(null);

  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [bio, setBio] = useState('');
  const [exchangeName, setExchangeName] = useState('');
  const [experienceYears, setExperienceYears] = useState('0');
  const [licenseNo, setLicenseNo] = useState('');
  const [areas, setAreas] = useState<string[]>([]);
  const [propertyTypes, setPropertyTypes] = useState<string[]>([]);
  const [areaDraft, setAreaDraft] = useState('');
  const [typeDraft, setTypeDraft] = useState('');

  const applyProfile = (next: SaleProfile) => {
    setProfile(next);
    setName(next.name || '');
    setPhone(next.phone || '');
    setBio(next.bio || '');
    setExchangeName(next.exchange_name || '');
    setExperienceYears(String(next.experience_years ?? 0));
    setLicenseNo(next.license_no || '');
    setAreas(Array.isArray(next.areas) ? next.areas : []);
    setPropertyTypes(Array.isArray(next.property_types) ? next.property_types : []);
  };

  const loadProfile = async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await getSaleProfile();
      applyProfile(data);
    } catch (error: any) {
      onNotify(error.message || 'Không tải được hồ sơ sale.', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadProfile();
  }, []);

  const status = (profile?.status || 'unverified') as SaleProfileStatus;
  const statusMeta = STATUS_META[status] || STATUS_META.unverified;

  const limits = profile?.limits;
  const usage = profile?.usage;
  const remaining = profile?.remaining;
  const quality = profile?.quality || {
    score: 0,
    grade: 'D',
  };

  const checklist = useMemo(
    () => [
      { label: 'Cập nhật số điện thoại hợp lệ', done: Boolean(profile?.phone) },
      { label: 'Xác minh số điện thoại bằng OTP', done: Boolean(profile?.phone_verified) },
      { label: 'Chọn khu vực phụ trách', done: (profile?.areas?.length || 0) > 0 },
      { label: 'Hồ sơ được quản trị viên duyệt', done: status === 'approved' },
    ],
    [profile, status],
  );

  const handleSave = async () => {
    setSaving(true);
    try {
      const updated = await updateSaleProfile({
        name: name.trim(),
        phone: phone.trim(),
        bio: bio.trim(),
        exchange_name: exchangeName.trim(),
        experience_years: Number(experienceYears) || 0,
        license_no: licenseNo.trim(),
        areas,
        property_types: propertyTypes,
      });
      applyProfile(updated);
      setPhoneInfo(null);
      setCode('');
      onNotify('Đã lưu hồ sơ sale.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không lưu được hồ sơ sale.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleSubmitProfile = async () => {
    setSubmitting(true);
    try {
      const updated = await submitSaleProfile();
      applyProfile(updated);
      onNotify('Đã gửi hồ sơ sale để chờ duyệt.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không gửi được hồ sơ sale.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSendCode = async () => {
    setSendingCode(true);
    try {
      const result = await sendSalePhoneCode();
      setPhoneInfo(result);
      setCode('');
      onNotify(`Đã gửi mã xác minh tới ${result.phone}.`, 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không gửi được mã xác minh.', 'error');
    } finally {
      setSendingCode(false);
    }
  };

  const handleVerifyCode = async () => {
    if (!/^\d{6}$/.test(code.trim())) {
      onNotify('Mã xác minh phải gồm 6 chữ số.', 'error');
      return;
    }
    setVerifying(true);
    try {
      const updated = await verifySalePhoneCode(code.trim());
      applyProfile(updated);
      setPhoneInfo(null);
      setCode('');
      onNotify('Đã xác minh số điện thoại.', 'success');
    } catch (error: any) {
      onNotify(error.message || 'Không xác minh được số điện thoại.', 'error');
    } finally {
      setVerifying(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-16 space-y-3">
        <div className="h-10 w-10 animate-spin rounded-full border-4 border-rose-500/20 border-t-rose-500" />
        <p className="text-sm text-slate-400">Đang tải hồ sơ sale…</p>
      </div>
    );
  }

  const phoneDirty = (phone.trim() || '') !== (profile?.phone || '');

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-400">
              <IdCard className="h-5 w-5" />
            </div>
            <div>
              <h2 className="flex items-center gap-2 text-lg font-bold text-white">
                Hồ sơ Sale
                <span className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${statusMeta.className}`}>
                  {statusMeta.label}
                </span>
              </h2>
              <p className="text-xs text-slate-400">
                {profile?.email} · Vai trò: {profile?.role || '--'}
                {profile?.reviewed_at ? ` · Duyệt lúc ${formatDateTime(profile.reviewed_at)}` : ''}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => loadProfile(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-slate-700 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Tải lại
          </button>
        </div>

        {status === 'rejected' && profile?.rejection_reason && (
          <div className="mt-3 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Hồ sơ bị từ chối</p>
              <p className="text-rose-200/90">{profile.rejection_reason}</p>
            </div>
          </div>
        )}

        {profile?.teams?.length ? (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {profile.teams.map(team => (
              <span
                key={team.id}
                className="rounded-full border border-slate-800 bg-slate-950 px-2.5 py-0.5 text-[11px] text-slate-300"
              >
                Team: {team.name}
                {team.membership_status ? ` · ${team.membership_status}` : ''}
              </span>
            ))}
          </div>
        ) : null}

        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
          <StatTile
            label="Điểm chất lượng"
            value={
              <span className="flex items-center gap-1.5">
                {quality.score}
                <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[11px] font-bold text-rose-300">
                  Hạng {quality.grade}
                </span>
              </span>
            }
          />
          <StatTile
            label="Tin đang hoạt động"
            value={`${usage?.active ?? 0}/${limits?.max_active ?? 0}`}
            hint={`Còn ${remaining?.max_active ?? 0} slot`}
          />
          <StatTile
            label="Tin tạo 24h"
            value={`${usage?.created_24h ?? 0}/${limits?.max_daily ?? 0}`}
            hint={`Còn ${remaining?.max_daily ?? 0} lượt`}
          />
          <StatTile
            label="Gia hạn 24h"
            value={`${usage?.renewals_24h ?? 0}/${limits?.renews_per_day ?? 0}`}
            hint={`Còn ${remaining?.renews_per_day ?? 0} lượt`}
          />
          <StatTile
            label="Sửa tin 24h"
            value={`${usage?.edits_24h ?? 0}/${limits?.edits_per_listing_per_day ?? 0}`}
            hint="Trên mỗi tin"
          />
          <StatTile
            label="Đổi giá 24h"
            value={`${usage?.price_edits_24h ?? 0}/${limits?.price_edits_per_day ?? 0}`}
            hint="Trên mỗi tin"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Thông tin hồ sơ</h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-400">Họ tên</label>
                <input
                  value={name}
                  onChange={event => setName(event.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                  placeholder="Nguyễn Văn A"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-400">Số điện thoại</label>
                <input
                  value={phone}
                  onChange={event => setPhone(event.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                  placeholder="09xxxxxxxx"
                  inputMode="tel"
                />
                {phoneDirty && (
                  <p className="mt-1 text-[11px] text-amber-400">
                    Lưu hồ sơ sau khi đổi số điện thoại để xác minh lại.
                  </p>
                )}
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-400">Tên sàn / công ty</label>
                <input
                  value={exchangeName}
                  onChange={event => setExchangeName(event.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                  placeholder="Sàn BĐS Đà Nẵng"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-400">Số năm kinh nghiệm</label>
                <input
                  type="number"
                  min={0}
                  max={60}
                  value={experienceYears}
                  onChange={event => setExperienceYears(event.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-400">Số chứng chỉ hành nghề</label>
                <input
                  value={licenseNo}
                  onChange={event => setLicenseNo(event.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                  placeholder="Không bắt buộc"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-semibold text-slate-400">Giới thiệu ngắn</label>
                <textarea
                  value={bio}
                  onChange={event => setBio(event.target.value)}
                  rows={3}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
                  placeholder="Kinh nghiệm, khu vực chuyên môn…"
                />
              </div>
              <MultiSelectField
                label="Khu vực phụ trách"
                options={AREA_OPTIONS}
                values={areas}
                draft={areaDraft}
                onDraftChange={setAreaDraft}
                onChange={setAreas}
              />
              <MultiSelectField
                label="Loại hình bất động sản"
                options={PROPERTY_TYPE_OPTIONS}
                values={propertyTypes}
                draft={typeDraft}
                onDraftChange={setTypeDraft}
                onChange={setPropertyTypes}
              />
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                disabled={saving}
                onClick={handleSave}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
              >
                {saving ? 'Đang lưu…' : 'Lưu hồ sơ'}
              </button>
              <button
                type="button"
                disabled={submitting || status === 'approved' || status === 'pending'}
                onClick={handleSubmitProfile}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2 text-xs font-bold text-slate-200 hover:border-rose-500/50 hover:text-white disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" />
                {status === 'approved'
                  ? 'Hồ sơ đã được duyệt'
                  : status === 'pending'
                    ? 'Đang chờ duyệt'
                    : submitting
                      ? 'Đang gửi…'
                      : 'Gửi hồ sơ chờ duyệt'}
              </button>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-sm font-bold text-white">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                Xác minh số điện thoại
              </h3>
              {profile?.phone_verified ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Đã xác minh
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
                  <AlertCircle className="h-3.5 w-3.5" />
                  Chưa xác minh
                </span>
              )}
            </div>

            {profile?.phone_verified ? (
              <p className="text-xs text-slate-400">
                Số {profile.phone || '--'} đã được xác minh lúc {formatDateTime(profile.phone_verified_at)}.
              </p>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-slate-400">
                  Bấm gửi mã tới số điện thoại đã lưu trong hồ sơ (hãy lưu hồ sơ nếu vừa đổi số), sau đó nhập mã 6 chữ số.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={sendingCode || !profile?.phone}
                    onClick={handleSendCode}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-200 hover:border-rose-500/50 hover:text-white disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" />
                    {sendingCode ? 'Đang gửi mã…' : 'Gửi mã OTP'}
                  </button>
                  {phoneInfo && (
                    <span className="flex items-center gap-1 text-[11px] text-slate-400">
                      <Clock className="h-3.5 w-3.5" />
                      Đã gửi tới {phoneInfo.phone}, hết hạn sau {Math.round(phoneInfo.expires_in_seconds / 60)} phút
                    </span>
                  )}
                </div>
                {phoneInfo?.dev_code && (
                  <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                    Môi trường thử nghiệm — mã OTP: <strong className="font-mono">{phoneInfo.dev_code}</strong>
                  </p>
                )}
                {phoneInfo && (
                  <div className="flex flex-wrap gap-2">
                    <input
                      value={code}
                      onChange={event => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))}
                      inputMode="numeric"
                      placeholder="Nhập mã 6 số"
                      className="w-40 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-mono tracking-widest text-slate-100 focus:border-rose-500 focus:outline-none"
                    />
                    <button
                      type="button"
                      disabled={verifying || code.length !== 6}
                      onClick={handleVerifyCode}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-40"
                    >
                      {verifying ? 'Đang xác minh…' : 'Xác minh'}
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Điều kiện gửi duyệt</h3>
            <ul className="space-y-2">
              {checklist.map(item => (
                <li key={item.label} className="flex items-center gap-2 text-xs">
                  {item.done ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  ) : (
                    <XCircle className="h-4 w-4 shrink-0 text-slate-600" />
                  )}
                  <span className={item.done ? 'text-slate-200' : 'text-slate-500'}>{item.label}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
              Hồ sơ được duyệt và số điện thoại xác minh là điều kiện bắt buộc để gửi duyệt tin đăng.
            </p>
          </div>

          <div className="rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
            <h3 className="mb-2 text-sm font-bold text-white">Hạn mức theo hạng</h3>
            <div className="space-y-1.5 text-xs text-slate-300">
              <div className="flex justify-between">
                <span className="text-slate-500">Hạng chất lượng</span>
                <span className="font-bold text-rose-300">{quality.grade} · {quality.score} điểm</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Tin tối đa</span>
                <span>{limits?.max_active ?? 0} tin</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Tin mới/ngày</span>
                <span>{limits?.max_daily ?? 0} tin</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Gia hạn/ngày</span>
                <span>{limits?.renews_per_day ?? 0} lượt</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Đổi giá/tin/ngày</span>
                <span>{limits?.price_edits_per_day ?? 0} lượt</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
