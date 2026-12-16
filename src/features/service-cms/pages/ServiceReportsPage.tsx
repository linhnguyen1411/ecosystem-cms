import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, TrendingUp } from 'lucide-react';
import { getServiceReports, type ServiceReports } from '../services/serviceCmsApi';
import { DataNoteBanner, KpiCard, StatusBadge, inputClass, serviceLabel } from '../components/ui';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

const SERVICES = [
  { value: 'all', label: 'Tất cả dịch vụ' },
  { value: 'bds', label: 'BĐS' },
  { value: 'varena', label: 'V-Arena' },
  { value: 'iqkids', label: 'IQ Kids' },
  { value: 'farm', label: 'Nông Sản Xanh' },
];

const GROUPS = [
  { value: 'service', label: 'Theo dịch vụ' },
  { value: 'day', label: 'Theo ngày' },
  { value: 'week', label: 'Theo tuần' },
  { value: 'channel', label: 'Theo kênh' },
  { value: 'source', label: 'Theo nguồn' },
  { value: 'device', label: 'Theo thiết bị' },
  { value: 'content', label: 'Theo nội dung' },
  { value: 'utility', label: 'Theo tiện ích' },
  { value: 'page', label: 'Theo trang đích' },
  { value: 'affiliate_link', label: 'Theo link affiliate' },
];

const CHANNELS = [
  { value: '', label: 'Mọi kênh' },
  { value: 'google', label: 'Google' },
  { value: 'facebook', label: 'Facebook' },
  { value: 'zalo', label: 'Zalo' },
  { value: 'tiktok', label: 'TikTok' },
  { value: 'direct', label: 'Direct' },
  { value: 'referral', label: 'Referral' },
];

function num(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function text(value: unknown): string {
  if (value === null || value === undefined) return '';
  return String(value);
}

export default function ServiceReportsPage({ onNotify }: { onNotify: Notify }) {
  const [days, setDays] = useState(14);
  const [serviceKey, setServiceKey] = useState('all');
  const [groupBy, setGroupBy] = useState('service');
  const [channel, setChannel] = useState('');
  const [loading, setLoading] = useState(true);
  const [report, setReport] = useState<ServiceReports | null>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await getServiceReports({
          days,
          service_key: serviceKey,
          group_by: groupBy,
          channel: channel || undefined,
        });
        setReport(data);
      } catch (error: any) {
        onNotify(error.message || 'Không tải được báo cáo dịch vụ.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [channel, days, groupBy, onNotify, serviceKey],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const rowKey = report?.group_by === 'affiliate_link' ? 'affiliate_link' : report?.group_by || 'service';
  const rows = report?.rows || [];

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <TrendingUp className="h-5 w-5 text-rose-400" /> Báo cáo dịch vụ
          </h2>
          <p className="text-xs text-slate-400">
            Báo cáo theo ngày/tuần, dịch vụ, kênh, nội dung, tiện ích và link affiliate; tách riêng dữ liệu thật, mẫu,
            chưa nối.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load(true)}
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Tải lại
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
        <select value={days} onChange={e => setDays(Number(e.target.value))} className={inputClass}>
          <option value={7}>7 ngày</option>
          <option value={14}>14 ngày</option>
          <option value={30}>30 ngày</option>
          <option value={90}>90 ngày</option>
        </select>
        <select value={serviceKey} onChange={e => setServiceKey(e.target.value)} className={inputClass}>
          {SERVICES.map(item => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select value={groupBy} onChange={e => setGroupBy(e.target.value)} className={inputClass}>
          {GROUPS.map(item => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select value={channel} onChange={e => setChannel(e.target.value)} className={inputClass}>
          {CHANNELS.map(item => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <div className="flex items-center rounded-xl border border-slate-800 bg-slate-950/60 px-3 text-xs text-slate-400">
          Dữ liệu thật/mẫu/chưa nối
        </div>
      </div>

      {loading && !report ? (
        <p className="py-12 text-center text-sm text-slate-400">Đang tải báo cáo dịch vụ…</p>
      ) : report ? (
        <>
          <DataNoteBanner status={report.data_status} note={report.data_note} />
          <div className="rounded-xl border border-slate-800 bg-slate-900/30 px-3 py-2 text-[11px] text-slate-400">
            Kỳ: {text(report.period.from)} → {text(report.period.to)} · Dịch vụ:{' '}
            {report.service_key === 'all' ? 'Tất cả' : serviceLabel(report.service_key)} · Nhóm:{' '}
            {GROUPS.find(item => item.value === report.group_by)?.label || report.group_by}
            {report.channel ? ` · Kênh: ${report.channel}` : ''}
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
            <KpiCard label="Lượt xem" value={num(report.totals.views)} accent="text-rose-300" />
            <KpiCard label="Tương tác" value={num(report.totals.actions)} />
            <KpiCard label="Click CTA" value={num(report.totals.cta_clicks)} />
            <KpiCard label="Dùng tiện ích" value={num(report.totals.utility_uses)} />
            <KpiCard label="Affiliate click" value={num(report.totals.affiliate_clicks)} />
            <KpiCard label="Lead" value={num(report.totals.leads)} />
            <KpiCard label="Liên hệ" value={num(report.totals.contacts)} />
            <KpiCard label="Sự kiện thật" value={num(report.totals.real_events)} hint={`${num(report.totals.sample_events)} mẫu`} />
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
            <h3 className="mb-2 text-sm font-bold text-white">Chi tiết theo {rowKey}</h3>
            {rows.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có dữ liệu trong kỳ / bộ lọc này.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-left text-xs">
                  <thead className="text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="whitespace-nowrap px-2 py-1.5">{rowKey}</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Lượt xem</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Tương tác</th>
                      <th className="whitespace-nowrap px-2 py-1.5">CTA</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Tiện ích</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Affiliate</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Lead</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Sự kiện thật</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Mẫu</th>
                      <th className="whitespace-nowrap px-2 py-1.5">Loại dữ liệu</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 text-slate-300">
                    {rows.map((row, index) => (
                      <tr key={`${text(row[rowKey])}-${index}`}>
                        <td className="max-w-[280px] truncate px-2 py-1.5 font-medium text-white">
                          {rowKey === 'service'
                            ? serviceLabel(text(row[rowKey]))
                            : text(row[rowKey]) || '—'}
                        </td>
                        <td className="px-2 py-1.5">{num(row.views)}</td>
                        <td className="px-2 py-1.5">{num(row.actions)}</td>
                        <td className="px-2 py-1.5">{num(row.cta_clicks)}</td>
                        <td className="px-2 py-1.5">{num(row.utility_uses)}</td>
                        <td className="px-2 py-1.5">{num(row.affiliate_clicks)}</td>
                        <td className="px-2 py-1.5">{num(row.leads)}</td>
                        <td className="px-2 py-1.5">{num(row.real_events)}</td>
                        <td className="px-2 py-1.5">{num(row.sample_events)}</td>
                        <td className="px-2 py-1.5">
                          <StatusBadge status={text(row.data_status)} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
          Không tải được báo cáo dịch vụ.
        </div>
      )}
    </div>
  );
}
