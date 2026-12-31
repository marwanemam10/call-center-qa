import React, { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  TrendingUp,
  TrendingDown,
  Minus,
  Search,
  ArrowUpDown,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  BarChart,
  Bar,
  Cell,
} from 'recharts';
import { format, parseISO, subDays, isAfter } from 'date-fns';
import { useAppData } from '../../context/AppDataContext';
import { mockEmployees } from '../../data/mockEmployees';
import { AnalysisStatusBadge } from '../../components/common/StatusBadge';
import { formatCallDate, getScoreBadgeClasses } from '../../utils/formatters';
import { useTheme } from '../../context/ThemeContext';
import { getChartColors } from '../../utils/chartColors';

type PeriodDays = 7 | 30 | 90;

export const OverviewPage: React.FC = () => {
  const { theme } = useTheme();
  const chart = getChartColors(theme);
  const { calls } = useAppData();
  const navigate = useNavigate();

  const [period, setPeriod] = useState<PeriodDays>(30);
  const [empSearch, setEmpSearch] = useState('');
  const [showAllEmployees, setShowAllEmployees] = useState(false);
  const [sortDesc, setSortDesc] = useState(true);

  const referenceNow = useMemo(() => new Date(Date.UTC(2026, 11, 13, 23, 59, 59)), []);

  const periodCalls = useMemo(() => {
    const cutoff = subDays(referenceNow, period);
    return calls.filter((c) => isAfter(parseISO(c.date), cutoff));
  }, [calls, period, referenceNow]);

  // KPI Metrics (consistent with dataset)
  const kpis = useMemo(() => {
    const total = periodCalls.length;
    const completed = periodCalls.filter((c) => c.status === 'Completed' && c.score !== null);
    const pending = periodCalls.filter((c) => c.status === 'Pending').length;
    const processing = periodCalls.filter((c) => c.status === 'Processing').length;
    const avgScore =
      completed.length > 0
        ? Math.round(
            (completed.reduce((acc, c) => acc + (c.score ?? 0), 0) / completed.length) * 10
          ) / 10
        : 0;
    const lowScoreCount = completed.filter((c) => (c.score ?? 100) < 50).length;

    return {
      total,
      analyzed: completed.length,
      pending,
      processing,
      avgScore,
      lowScoreCount,
    };
  }, [periodCalls]);

  // Call Analysis Overview time series
  const timeSeriesData = useMemo(() => {
    const buckets: { key: string; label: string; analyzed: number; pending: number; total: number }[] =
      [];

    if (period === 7) {
      for (let i = 6; i >= 0; i--) {
        const day = subDays(referenceNow, i);
        const key = format(day, 'yyyy-MM-dd');
        const label = format(day, 'MMM dd');
        const dayCalls = periodCalls.filter((c) => c.date.startsWith(key));
        buckets.push({
          key,
          label,
          analyzed: dayCalls.filter((c) => c.status === 'Completed').length,
          pending: dayCalls.filter((c) => c.status === 'Pending' || c.status === 'Processing')
            .length,
          total: dayCalls.length,
        });
      }
    } else {
      const step = period === 30 ? 5 : 15;
      const count = period / step;
      for (let i = count - 1; i >= 0; i--) {
        const end = subDays(referenceNow, i * step);
        const start = subDays(end, step);
        const label = `${format(start, 'MMM dd')}–${format(end, 'dd')}`;
        const windowCalls = periodCalls.filter((c) => {
          const d = parseISO(c.date);
          return isAfter(d, start) && !isAfter(d, end);
        });
        buckets.push({
          key: label,
          label,
          analyzed: windowCalls.filter((c) => c.status === 'Completed').length,
          pending: windowCalls.filter((c) => c.status === 'Pending' || c.status === 'Processing')
            .length,
          total: windowCalls.length,
        });
      }
    }
    return buckets;
  }, [periodCalls, period, referenceNow]);

  // Quality Score Distribution
  const distributionData = useMemo(() => {
    const completed = calls.filter((c) => c.status === 'Completed' && c.score !== null);
    const ranges = [
      { name: '90–100%', min: 90, max: 100, color: 'url(#qdGrad0)' },
      { name: '80–89%', min: 80, max: 89, color: 'url(#qdGrad1)' },
      { name: '70–79%', min: 70, max: 79, color: 'url(#qdGrad2)' },
      { name: '50–69%', min: 50, max: 69, color: 'url(#qdGrad3)' },
      { name: 'Below 50%', min: 0, max: 49, color: 'url(#qdGrad4)' },
    ];
    return ranges.map((r) => ({
      name: r.name,
      count: completed.filter((c) => (c.score ?? 0) >= r.min && (c.score ?? 0) <= r.max).length,
      color: r.color,
    }));
  }, [calls]);

  // Employee Performance Ranking (across all completed calls for meaningful sample size)
  const employeeRankings = useMemo(() => {
    const completed = calls.filter((c) => c.status === 'Completed' && c.score !== null);
    const list = mockEmployees.map((emp) => {
      const empCalls = completed
        .filter((c) => c.employeeId === emp.id)
        .sort((a, b) => (a.date < b.date ? 1 : -1));
      const avg =
        empCalls.length > 0
          ? Math.round(
              (empCalls.reduce((s, c) => s + (c.score ?? 0), 0) / empCalls.length) * 10
            ) / 10
          : 0;
      const latest = empCalls[0]?.score ?? avg;
      const trend: 'up' | 'down' | 'stable' =
        latest > avg + 1.5 ? 'up' : latest < avg - 1.5 ? 'down' : 'stable';

      return {
        id: emp.id,
        name: emp.name,
        department: emp.department,
        evaluatedCalls: empCalls.length,
        avgScore: avg,
        trend,
      };
    });

    const sorted = [...list].sort((a, b) =>
      sortDesc ? b.avgScore - a.avgScore : a.avgScore - b.avgScore
    );

    const withRank = sorted.map((item, idx) => ({ ...item, rank: idx + 1 }));
    const filtered = withRank.filter(
      (e) =>
        e.name.toLowerCase().includes(empSearch.toLowerCase()) ||
        e.id.toLowerCase().includes(empSearch.toLowerCase())
    );

    return showAllEmployees ? filtered : filtered.slice(0, 5);
  }, [calls, empSearch, showAllEmployees, sortDesc]);

  // Recent Activity
  const recentCalls = useMemo(() => {
    return [...calls].sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 7);
  }, [calls]);

  const kpiCards = [
    {
      title: 'Total calls',
      value: kpis.total,
      sub: `Last ${period} days`,
      onClick: () => navigate('/calls-management'),
    },
    {
      title: 'Analyzed',
      value: kpis.analyzed,
      sub: `${kpis.total > 0 ? Math.round((kpis.analyzed / kpis.total) * 100) : 0}% of the sample`,
    },
    {
      title: 'Pending',
      value: kpis.pending,
      sub: 'Waiting in the queue',
      onClick: () => navigate('/agents-monitoring'),
    },
    {
      title: 'Processing',
      value: kpis.processing,
      sub: 'In the pipeline now',
      onClick: () => navigate('/agents-monitoring'),
    },
  ];

  return (
    <div className="space-y-6">
      {/* A. Summary sheet: the score leads, the counts support it, low scores are the call to action */}
      <section className="grid grid-cols-2 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-2 lg:grid-cols-[1.5fr_repeat(4,1fr)_1.3fr]">
        <div className="rounded-xl bg-[var(--surface-card)] p-4 max-lg:col-span-2">
          <p className="text-sm font-medium text-[var(--text-700)]">Average quality score</p>
          <p className="mt-2 text-3xl font-bold leading-none text-[var(--text-950)] sm:text-5xl">{kpis.avgScore}%</p>
          <p className="mt-3 text-xs text-[var(--text-500)]">Across {kpis.analyzed} evaluated calls</p>
        </div>
        {kpiCards.map((card) => {
          const Cell = card.onClick ? 'button' : 'div';
          return (
            <Cell
              key={card.title}
              onClick={card.onClick}
              className="relative flex flex-col justify-start rounded-xl bg-[var(--surface-card)] p-4 text-left before:absolute before:inset-y-3 before:left-0 before:w-px before:bg-[var(--border-subtle)] max-lg:before:hidden"
            >
              <span className="block text-sm text-[var(--text-600)]">{card.title}</span>
              <span className="mt-2 block text-2xl font-bold text-[var(--text-950)]">{card.value}</span>
              <span className="mt-1.5 block text-xs text-[var(--text-500)]">{card.sub}</span>
            </Cell>
          );
        })}
        <button
          onClick={() => navigate('/low-score-calls')}
          className="flex flex-col justify-start rounded-xl bg-[var(--primary-500)] p-4 text-left text-[#f2f2f2] max-lg:col-span-2"
        >
          <span className="block text-sm">Below 50%</span>
          <span className="mt-2 block text-2xl font-bold">{kpis.lowScoreCount}</span>
          <span className="mt-1.5 block text-xs underline underline-offset-4">Open the review queue</span>
        </button>
      </section>

      {/* B. Call Analysis Overview + D. Quality Distribution */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 lg:col-span-8"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[var(--text-950)]">
                Call Analysis Overview
              </h2>
              <p className="text-xs text-[var(--text-500)]">
                Successful AI evaluations vs. pending queue volume
              </p>
            </div>
            <div className="flex items-center gap-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-1">
              {([7, 30, 90] as PeriodDays[]).map((d) => (
                <button
                  key={d}
                  onClick={() => setPeriod(d)}
                  className={`rounded-lg px-3 py-1 text-xs font-medium transition-colors ${
                    period === d
                      ? 'bg-[var(--primary-500)] text-white'
                      : 'text-[var(--text-600)] hover:text-[var(--text-900)]'
                  }`}
                >
                  Last {d}d
                </button>
              ))}
            </div>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={timeSeriesData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                <defs>
                  <linearGradient id="colorAnalyzed" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={chart.primary} stopOpacity={0.12} />
                    <stop offset="95%" stopColor={chart.primary} stopOpacity={0.12} />
                  </linearGradient>
                  <linearGradient id="colorPending" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={chart.secondary} stopOpacity={0.12} />
                    <stop offset="95%" stopColor={chart.secondary} stopOpacity={0.12} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: 'var(--text-500)' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  allowDecimals={false}
                  tick={{ fontSize: 11, fill: 'var(--text-500)' }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'var(--surface-elevated)',
                    borderColor: 'var(--border-default)',
                    borderRadius: '12px',
                    fontSize: '12px',
                    color: 'var(--text-900)',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="analyzed"
                  name="Analyzed Calls"
                  stroke={chart.primary}
                  strokeWidth={2.2}
                  fillOpacity={1}
                  fill="url(#colorAnalyzed)"
                />
                <Area
                  type="monotone"
                  dataKey="pending"
                  name="Pending / Processing"
                  stroke={chart.secondary}
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#colorPending)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Quality Distribution */}
        <div
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 lg:col-span-4"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="mb-4">
            <h2 className="text-base font-semibold text-[var(--text-950)]">
              Quality Distribution
            </h2>
            <p className="text-xs text-[var(--text-500)]">
              Score breakdown across all evaluated calls
            </p>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={distributionData}
                layout="vertical"
                margin={{ top: 5, right: 16, left: 10, bottom: 5 }}
              >
                <defs>
                  <linearGradient id="qdGrad0" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0%" stopColor={chart.tiers.excellent[0]} />
                    <stop offset="100%" stopColor={chart.tiers.excellent[1]} />
                  </linearGradient>
                  <linearGradient id="qdGrad1" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0%" stopColor={chart.tiers.good[0]} />
                    <stop offset="100%" stopColor={chart.tiers.good[1]} />
                  </linearGradient>
                  <linearGradient id="qdGrad2" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0%" stopColor={chart.tiers.fair[0]} />
                    <stop offset="100%" stopColor={chart.tiers.fair[1]} />
                  </linearGradient>
                  <linearGradient id="qdGrad3" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0%" stopColor={chart.tiers.attention[0]} />
                    <stop offset="100%" stopColor={chart.tiers.attention[1]} />
                  </linearGradient>
                  <linearGradient id="qdGrad4" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0%" stopColor={chart.tiers.low[0]} />
                    <stop offset="100%" stopColor={chart.tiers.low[1]} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" horizontal={false} />
                <XAxis
                  type="number"
                  allowDecimals={false}
                  tick={{ fontSize: 11, fill: 'var(--text-500)' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  dataKey="name"
                  type="category"
                  width={72}
                  tick={{ fontSize: 11, fill: 'var(--text-700)' }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'var(--surface-elevated)',
                    borderColor: 'var(--border-default)',
                    borderRadius: '12px',
                    fontSize: '12px',
                    color: 'var(--text-900)',
                  }}
                />
                <Bar dataKey="count" name="Calls" radius={[0, 6, 6, 0]} barSize={22}>
                  {distributionData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* C. Employee Performance Ranking + E. Recent Activity */}
      <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Employee Performance Ranking */}
        <div
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 xl:col-span-7"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[var(--text-950)]">
                Employee Performance Ranking
              </h2>
              <p className="text-xs text-[var(--text-500)]">
                Ranked by average score across multiple evaluated calls
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-400)]" />
                <input
                  type="text"
                  value={empSearch}
                  onChange={(e) => setEmpSearch(e.target.value)}
                  placeholder="Search employee..."
                  className="w-44 rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] py-1.5 pl-8 pr-3 text-xs text-[var(--text-900)] placeholder:text-[var(--text-400)] focus:border-[var(--primary-500)] focus:outline-none"
                />
              </div>
              <button
                onClick={() => setSortDesc((s) => !s)}
                className="inline-flex items-center gap-1 rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-700)] hover:bg-[var(--surface-muted)]"
                title="Sort by average score"
              >
                <ArrowUpDown className="h-3.5 w-3.5" />
                {sortDesc ? 'Highest' : 'Lowest'}
              </button>
              <button
                onClick={() => setShowAllEmployees((v) => !v)}
                className="rounded-xl bg-[var(--primary-50)] px-3 py-1.5 text-xs font-semibold text-[var(--primary-700)] hover:bg-[var(--primary-100)]"
              >
                {showAllEmployees ? 'Show Top 5' : 'View All'}
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-500)]">
                  <th className="pb-2.5 font-semibold">Rank</th>
                  <th className="pb-2.5 font-semibold">Employee</th>
                  <th className="pb-2.5 font-semibold">ID</th>
                  <th className="pb-2.5 font-semibold text-right">Evaluated Calls</th>
                  <th className="pb-2.5 font-semibold text-right">Avg Score</th>
                  <th className="pb-2.5 font-semibold text-right">Trend</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {employeeRankings.map((emp) => (
                  <tr key={emp.id} className="hover:bg-[var(--surface-muted)]/50">
                    <td className="py-3 font-semibold text-[var(--text-700)]">#{emp.rank}</td>
                    <td className="py-3">
                      <div className="font-semibold text-[var(--text-900)]">{emp.name}</div>
                      <div className="text-[11px] text-[var(--text-500)]">{emp.department}</div>
                    </td>
                    <td className="py-3 font-mono text-[11px] text-[var(--text-600)]">{emp.id}</td>
                    <td className="py-3 text-right font-medium text-[var(--text-800)]">
                      {emp.evaluatedCalls}
                    </td>
                    <td className="py-3 text-right">
                      <span
                        className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-semibold ${getScoreBadgeClasses(
                          emp.avgScore
                        )}`}
                      >
                        {emp.avgScore}%
                      </span>
                    </td>
                    <td className="py-3 text-right">
                      {emp.trend === 'up' && (
                        <span className="inline-flex items-center gap-1 text-[var(--success-fg)]">
                          <TrendingUp className="h-3.5 w-3.5" /> Up
                        </span>
                      )}
                      {emp.trend === 'down' && (
                        <span className="inline-flex items-center gap-1 text-[var(--danger-fg)]">
                          <TrendingDown className="h-3.5 w-3.5" /> Down
                        </span>
                      )}
                      {emp.trend === 'stable' && (
                        <span className="inline-flex items-center gap-1 text-[var(--text-500)]">
                          <Minus className="h-3.5 w-3.5" /> Stable
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Recent Activity */}
        <div
          className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 xl:col-span-5"
          style={{ boxShadow: 'var(--shadow-card)' }}
        >
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[var(--text-950)]">Recent Activity</h2>
              <p className="text-xs text-[var(--text-500)]">Latest call analysis pipeline events</p>
            </div>
            <button
              onClick={() => navigate('/agents-monitoring')}
              className="text-xs font-semibold text-[var(--primary-600)] hover:underline"
            >
              Live monitor
            </button>
          </div>

          <div className="divide-y divide-[var(--border-subtle)]">
            {recentCalls.map((call) => (
              <div key={call.id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-[var(--text-900)]">
                      {call.id}
                    </span>
                    <AnalysisStatusBadge status={call.status} />
                  </div>
                  <p className="mt-1 truncate text-xs text-[var(--text-600)]">
                    {call.employeeName} • {call.category}
                  </p>
                  <p className="text-[11px] text-[var(--text-400)]">{formatCallDate(call.date)}</p>
                </div>

                <div className="shrink-0 text-right">
                  {call.score !== null ? (
                    <span
                      className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold ${getScoreBadgeClasses(
                        call.score
                      )}`}
                    >
                      {call.score}%
                    </span>
                  ) : (
                    <span className="text-xs text-[var(--text-400)]">—</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
};
