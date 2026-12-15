import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Lightbulb,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import type { DashboardData, SnapshotMetric } from '../../../services/api';

type Props = {
  data: DashboardData;
  refreshing?: boolean;
};

function trendClass(dir: string | null | undefined) {
  if (dir === 'up') return 'text-emerald-400';
  if (dir === 'down') return 'text-rose-400';
  return 'text-slate-500';
}

function AnimatedValue({ value }: { value: string }) {
  const numeric = Number(String(value).replace(/[^\d.-]/g, ''));
  const isNum = Number.isFinite(numeric) && /^-?\d+(\.\d+)?/.test(String(value).trim());
  const [shown, setShown] = useState(isNum ? 0 : value);

  useEffect(() => {
    if (!isNum) {
      setShown(value);
      return;
    }
    let frame = 0;
    const frames = 14;
    const timer = window.setInterval(() => {
      frame += 1;
      const t = frame / frames;
      const eased = 1 - Math.pow(1 - t, 3);
      const current = numeric * eased;
      const decimals = String(value).includes('.') ? 1 : 0;
      const suffix = String(value).replace(/^-?[\d.]+/, '');
      setShown(`${current.toFixed(decimals)}${suffix}`);
      if (frame >= frames) {
        window.clearInterval(timer);
        setShown(value);
      }
    }, 16);
    return () => window.clearInterval(timer);
  }, [value, isNum, numeric]);

  return <>{shown}</>;
}

function SnapshotCard({ metric }: { metric: SnapshotMetric }) {
  const navigate = useNavigate();
  return (
    <button
      type="button"
      onClick={() => navigate(metric.href)}
      className="group rounded-2xl border border-slate-800 bg-slate-900/50 p-3.5 text-left transition duration-200 hover:-translate-y-0.5 hover:border-rose-500/30 hover:bg-slate-900/80"
    >
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {metric.title}
      </div>
      <div
        className={`mt-1.5 text-2xl font-extrabold tracking-tight ${
          metric.hasData ? 'text-white' : 'text-slate-500'
        }`}
      >
        <AnimatedValue value={metric.value} />
      </div>
      <div className="mt-1.5 min-h-4 space-y-0.5 text-[11px]">
        {metric.trendVsYesterday ? (
          <div className={trendClass(metric.trendDirection)}>
            So với hôm qua: {metric.trendVsYesterday}
          </div>
        ) : null}
        {metric.trendVs7d ? (
          <div className={trendClass(metric.trendDirection)}>7 ngày: {metric.trendVs7d}</div>
        ) : null}
        {!metric.hasData ? <div className="text-slate-600">Chưa có dữ liệu</div> : null}
      </div>
    </button>
  );
}

function SkeletonBlock() {
  return (
    <div className="animate-pulse space-y-4">
      <div className="h-24 rounded-2xl bg-slate-900/80" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-28 rounded-2xl bg-slate-900/70" />
        ))}
      </div>
    </div>
  );
}

export default function ExecutiveKpiGrid({ data, refreshing }: Props) {
  const navigate = useNavigate();
  const ready = data?.version === 'h052_executive_command' && Array.isArray(data.snapshot);
  const hero = data.hero;
  const snapshot = data.snapshot || [];

  if (!ready) return <SkeletonBlock />;

  const sevDot = (s: string) =>
    s === 'critical' ? 'bg-rose-500' : s === 'warning' ? 'bg-amber-400' : 'bg-emerald-400';

  const heroItems: Array<{ label: string; value: string; accent?: string }> = [];
  if (hero.businessHealth != null) {
    heroItems.push({
      label: 'Sức khỏe kinh doanh',
      value: `${hero.businessHealth}%`,
      accent: 'text-emerald-300',
    });
  }
  if (hero.todayGoal) {
    heroItems.push({
      label: 'Mục tiêu hôm nay',
      value: `${hero.todayGoal.label} ${hero.todayGoal.current}/${hero.todayGoal.target}`,
    });
  }
  if (hero.currentCampaign) {
    heroItems.push({ label: 'Chiến dịch đang chạy', value: hero.currentCampaign });
  }
  if (hero.expectedRevenueTy != null) {
    heroItems.push({ label: 'Doanh thu dự kiến', value: `${hero.expectedRevenueTy} tỷ` });
  }
  if (hero.confidence != null) {
    heroItems.push({ label: 'Độ tin cậy', value: `${hero.confidence}%`, accent: 'text-sky-300' });
  }

  const aiOnline = hero.aiStatus === 'Working';

  return (
    <div className="space-y-4 transition-opacity duration-300">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white sm:text-2xl">Tổng quan vận hành</h2>
          <p className="text-sm text-slate-400">
            Theo dõi nhanh tin đăng, CRM, nhu cầu khách và các việc cần xử lý trong phạm vi của bạn.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-300">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            Tự làm mới 30 giây
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-1.5 font-mono text-[11px] text-slate-400">
            <RefreshCw className={`h-3 w-3 ${refreshing ? 'animate-spin' : ''}`} />
            {new Date(data.generatedAt).toLocaleString('vi-VN')}
          </span>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-950 to-slate-900/70 p-4 sm:p-5">
        <div className="flex items-start gap-2.5">
          <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Tóm tắt nhanh
            </div>
            <p className="mt-1 text-sm leading-relaxed text-slate-200">{data.summary}</p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-3.5">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold ${
              aiOnline
                ? 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300'
                : 'border-slate-700 bg-slate-900 text-slate-400'
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${aiOnline ? 'bg-emerald-400' : 'bg-slate-500'}`}
            />
            AI: {hero.aiStatusLabel || 'Chưa cấu hình'}
          </span>
          {heroItems.map(item => (
            <span
              key={item.label}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-[11px] text-slate-300"
            >
              <span className="text-slate-500">{item.label}:</span>
              <span className={`font-semibold ${item.accent || 'text-slate-100'}`}>{item.value}</span>
            </span>
          ))}
          {heroItems.length === 0 && (
            <span className="text-[11px] text-slate-500">
              Chưa có dữ liệu mục tiêu/chiến dịch. Cấu hình AI trong trang Cấu hình hệ thống để bật gợi ý tự động.
            </span>
          )}
        </div>
      </section>

      {(data.quickActions || []).length > 0 && (
        <section className="flex flex-wrap gap-2">
          {(data.quickActions || []).map(a => (
            <button
              key={a.label}
              type="button"
              onClick={() => navigate(a.href)}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/60 px-3 py-2 text-xs font-semibold text-slate-200 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-200"
            >
              {a.label}
              <ArrowRight className="h-3 w-3" />
            </button>
          ))}
        </section>
      )}

      <section>
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Chỉ số chính
        </div>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {snapshot.map(m => (
            <SnapshotCard key={m.id} metric={m} />
          ))}
        </div>
      </section>

      <div className="grid gap-3 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <Lightbulb className="h-3.5 w-3.5 text-sky-400" />
            Nhận định
          </div>
          <ul className="mt-2.5 space-y-2 text-sm text-slate-300">
            {(data.insights || []).map(line => (
              <li key={line} className="flex gap-2">
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-sky-400" />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <Sparkles className="h-3.5 w-3.5 text-rose-400" />
            Việc nên làm
          </div>
          <div className="mt-2.5 space-y-2">
            {(data.recommendations || []).length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có gợi ý nào.</p>
            ) : (
              (data.recommendations || []).map(r => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => navigate(r.href)}
                  className="flex min-h-11 w-full items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/50 px-3 py-2.5 text-left transition hover:border-rose-500/30"
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-white">{r.action}</div>
                    <div className="truncate text-xs text-slate-400">{r.detail}</div>
                  </div>
                  <ArrowRight className="h-3.5 w-3.5 shrink-0 text-rose-300" />
                </button>
              ))
            )}
          </div>
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
            Cần chú ý
          </div>
          <ul className="mt-2.5 space-y-2">
            {(data.attention || []).map((a, i) => (
              <li key={`${a.text}-${i}`}>
                <button
                  type="button"
                  onClick={() => navigate(a.href)}
                  className="flex min-h-10 w-full items-start gap-2 rounded-lg text-left text-sm text-slate-200 transition hover:text-white"
                >
                  {a.severity === 'info' ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                  ) : (
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${sevDot(a.severity)}`} />
                  )}
                  <span>{a.text}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
