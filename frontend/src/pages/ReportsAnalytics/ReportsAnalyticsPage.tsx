import React, { useMemo, useState } from 'react';
import {
  FileDown,
  Building2,
  UserCheck,
  TrendingUp,
  TrendingDown,
  Minus,
  CheckCircle2,
  AlertTriangle,
  Search,
  X,
  Lightbulb,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  LineChart,
  Line,
} from 'recharts';
import {
  availableWeeks,
  mockMonthlyReports,
  mockWeeklyEmployeeReports,
} from '../../data/mockReports';
import { mockEmployees } from '../../data/mockEmployees';
import { exportMonthlyReportPdf, exportWeeklyEmployeePdf } from '../../utils/pdfExport';
import { useToast } from '../../context/ToastContext';
import { formatShortDate, getScoreBadgeClasses } from '../../utils/formatters';
import { useTheme } from '../../context/ThemeContext';
import { getChartColors } from '../../utils/chartColors';

type ReportType = 'monthly' | 'weekly';

export const ReportsAnalyticsPage: React.FC = () => {
  const { theme } = useTheme();
  const chart = getChartColors(theme);
  const { addToast } = useToast();

  const [reportType, setReportType] = useState<ReportType>('monthly');
  const [selectedMonthKey, setSelectedMonthKey] = useState(mockMonthlyReports[0].monthKey);
  const [selectedWeekKey, setSelectedWeekKey] = useState(availableWeeks[0].key);
  const [selectedEmployeeId, setSelectedEmployeeId] = useState(mockEmployees[0].id);
  const [employeeSearch, setEmployeeSearch] = useState('');

  const filteredEmployees = useMemo(() => {
    const q = employeeSearch.trim().toLowerCase();
    if (!q) return mockEmployees;
    return mockEmployees.filter(
      (e) => e.name.toLowerCase().includes(q) || e.id.toLowerCase().includes(q)
    );
  }, [employeeSearch]);

  const activeMonthlyReport = useMemo(
    () => mockMonthlyReports.find((r) => r.monthKey === selectedMonthKey) ?? mockMonthlyReports[0],
    [selectedMonthKey]
  );

  const activeWeeklyReport = useMemo(() => {
    const effectiveEmpId =
      filteredEmployees.some((e) => e.id === selectedEmployeeId)
        ? selectedEmployeeId
        : filteredEmployees[0]?.id ?? mockEmployees[0].id;

    return (
      mockWeeklyEmployeeReports.find(
        (r) => r.employeeId === effectiveEmpId && r.weekStart === selectedWeekKey
      ) ?? mockWeeklyEmployeeReports[0]
    );
  }, [filteredEmployees, selectedEmployeeId, selectedWeekKey]);

  const handleClearFilters = () => {
    setSelectedMonthKey(mockMonthlyReports[0].monthKey);
    setSelectedWeekKey(availableWeeks[0].key);
    setSelectedEmployeeId(mockEmployees[0].id);
    setEmployeeSearch('');
  };

  const handleExportPdf = () => {
    if (reportType === 'monthly') {
      exportMonthlyReportPdf(activeMonthlyReport);
      addToast({
        title: 'Monthly Report Exported',
        description: `Downloaded PDF for ${activeMonthlyReport.monthLabel}.`,
        type: 'success',
      });
    } else {
      exportWeeklyEmployeePdf(activeWeeklyReport);
      addToast({
        title: 'Weekly Employee Report Exported',
        description: `Downloaded PDF for ${activeWeeklyReport.employeeName} (${activeWeeklyReport.weekStart}).`,
        type: 'success',
      });
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Controls & Filters */}
      <section
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
        style={{ boxShadow: 'var(--shadow-card)' }}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          {/* Report Type Switcher */}
          <div className="flex items-center gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-1">
            <button
              onClick={() => setReportType('monthly')}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                reportType === 'monthly'
                  ? 'bg-[var(--primary-500)] text-white shadow-xs'
                  : 'text-[var(--text-700)] hover:text-[var(--text-950)]'
              }`}
            >
              <Building2 className="h-3.5 w-3.5" />
              Monthly Admin Report
            </button>
            <button
              onClick={() => setReportType('weekly')}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                reportType === 'weekly'
                  ? 'bg-[var(--primary-500)] text-white shadow-xs'
                  : 'text-[var(--text-700)] hover:text-[var(--text-950)]'
              }`}
            >
              <UserCheck className="h-3.5 w-3.5" />
              Weekly Employee Reports
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              onClick={handleClearFilters}
              className="inline-flex items-center gap-1 rounded-xl border border-[var(--border-default)] px-3 py-2 text-xs font-medium text-[var(--text-700)] hover:bg-[var(--surface-muted)]"
            >
              <X className="h-3.5 w-3.5" />
              Clear Filters
            </button>
            <button
              onClick={handleExportPdf}
              className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-500)] px-4 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-[var(--accent-600)]"
            >
              <FileDown className="h-4 w-4" />
              Export PDF
            </button>
          </div>
        </div>

        {/* Contextual Filters */}
        <div className="mt-4 grid grid-cols-1 gap-3 border-t border-[var(--border-subtle)] pt-4 sm:grid-cols-3">
          {reportType === 'monthly' ? (
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-[var(--text-600)]">
                Reporting Month
              </label>
              <select
                value={selectedMonthKey}
                onChange={(e) => setSelectedMonthKey(e.target.value)}
                className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
              >
                {mockMonthlyReports.map((m) => (
                  <option key={m.monthKey} value={m.monthKey}>
                    {m.monthLabel}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-[var(--text-600)]">
                  Search Employee
                </label>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-400)]" />
                  <input
                    type="text"
                    value={employeeSearch}
                    onChange={(e) => setEmployeeSearch(e.target.value)}
                    placeholder="Name or ID (e.g. EMP-101)"
                    className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] py-2 pl-8 pr-3 text-xs text-[var(--text-900)] placeholder:text-[var(--text-400)] focus:border-[var(--primary-500)] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-[var(--text-600)]">
                  Select Employee
                </label>
                <select
                  value={activeWeeklyReport.employeeId}
                  onChange={(e) => setSelectedEmployeeId(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
                >
                  {filteredEmployees.map((emp) => (
                    <option key={emp.id} value={emp.id}>
                      {emp.name} ({emp.id})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-[var(--text-600)]">
                  Reporting Week
                </label>
                <select
                  value={selectedWeekKey}
                  onChange={(e) => setSelectedWeekKey(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
                >
                  {availableWeeks.map((w) => (
                    <option key={w.key} value={w.key}>
                      {w.label}
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}
        </div>
      </section>

      {/* MONTHLY ADMIN REPORT */}
      {reportType === 'monthly' && (
        <div className="space-y-6">
          {/* Header & KPIs */}
          <section
            className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-6"
            style={{ boxShadow: 'var(--shadow-card)' }}
          >
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
              <div>
                <span className="text-[11px] font-semibold text-[var(--primary-600)]">
                  Monthly Organization Quality Report
                </span>
                <h2 className="mt-1 text-xl font-bold text-[var(--text-950)]">
                  {activeMonthlyReport.monthLabel} — Executive Summary
                </h2>
              </div>
              <span className="rounded-xl bg-[var(--primary-50)] px-3 py-1.5 text-xs font-semibold text-[var(--primary-700)]">
                Report ID: {activeMonthlyReport.id}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Total Analyzed Calls</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--text-950)]">
                  {activeMonthlyReport.totalAnalyzedCalls}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Employees Evaluated</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--text-950)]">
                  {activeMonthlyReport.totalEmployeesEvaluated}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Organization Average Score</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--primary-600)]">
                  {activeMonthlyReport.organizationAverageScore}%
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Prior Month Comparison</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--success-fg)]">
                  +
                  {(
                    activeMonthlyReport.organizationAverageScore -
                    activeMonthlyReport.previousMonthAverageScore
                  ).toFixed(1)}
                  %
                </p>
              </div>
            </div>
          </section>

          {/* Charts */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-1 text-sm font-semibold text-[var(--text-950)]">
                Score Distribution
              </h3>
              <p className="mb-4 text-xs text-[var(--text-500)]">
                Call counts across quality tiers for {activeMonthlyReport.monthLabel}
              </p>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={activeMonthlyReport.scoreDistribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" vertical={false} />
                    <XAxis
                      dataKey="bucket"
                      tick={{ fontSize: 11, fill: 'var(--text-600)' }}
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
                      cursor={false}
                      contentStyle={{
                        backgroundColor: 'var(--surface-elevated)',
                        borderColor: 'var(--border-default)',
                        borderRadius: '12px',
                        fontSize: '12px',
                      }}
                    />
                    <Bar dataKey="count" name="Calls" fill={chart.primary} radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-1 text-sm font-semibold text-[var(--text-950)]">
                Weekly Performance Trend
              </h3>
              <p className="mb-4 text-xs text-[var(--text-500)]">
                Organization average score progression across reporting weeks
              </p>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={activeMonthlyReport.performanceTrends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" vertical={false} />
                    <XAxis
                      dataKey="week"
                      tick={{ fontSize: 11, fill: 'var(--text-600)' }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      domain={[60, 100]}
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
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="avgScore"
                      name="Avg Score (%)"
                      stroke={chart.primary}
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: chart.secondary }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* Top Performers & Improvement Needed */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--text-950)]">
                <CheckCircle2 className="h-4 w-4 text-[var(--success-fg)]" />
                Best-Performing Employees
              </h3>
              <div className="divide-y divide-[var(--border-subtle)] text-xs">
                {activeMonthlyReport.bestPerformingEmployees.map((emp) => (
                  <div key={emp.employeeId} className="flex items-center justify-between py-2.5">
                    <div>
                      <span className="font-semibold text-[var(--text-900)]">
                        {emp.employeeName}
                      </span>
                      <span className="ml-2 font-mono text-[var(--text-500)]">
                        {emp.employeeId}
                      </span>
                      <p className="text-[11px] text-[var(--text-500)]">
                        {emp.evaluatedCalls} evaluated calls
                      </p>
                    </div>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 font-semibold ${getScoreBadgeClasses(
                        emp.averageScore
                      )}`}
                    >
                      {emp.averageScore}%
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--text-950)]">
                <AlertTriangle className="h-4 w-4 text-[var(--warning-fg)]" />
                Employees Requiring Improvement
              </h3>
              <div className="divide-y divide-[var(--border-subtle)] text-xs">
                {activeMonthlyReport.employeesRequiringImprovement.map((emp) => (
                  <div key={emp.employeeId} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <span className="font-semibold text-[var(--text-900)]">
                        {emp.employeeName}
                      </span>
                      <span className="ml-2 font-mono text-[var(--text-500)]">
                        {emp.employeeId}
                      </span>
                      <p className="truncate text-[11px] text-[var(--text-600)]">
                        Gap: {emp.primaryGap}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 rounded-full border px-2.5 py-0.5 font-semibold ${getScoreBadgeClasses(
                        emp.averageScore
                      )}`}
                    >
                      {emp.averageScore}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* Recurring Issues & Observations */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 text-sm font-semibold text-[var(--text-950)]">
                Recurring Quality Issues
              </h3>
              <div className="space-y-2.5 text-xs">
                {activeMonthlyReport.recurringQualityIssues.map((item) => (
                  <div
                    key={item.issue}
                    className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-3"
                  >
                    <span className="font-medium text-[var(--text-800)]">{item.issue}</span>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="font-mono text-[var(--text-600)]">
                        {item.occurrences}x
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          item.impact === 'High'
                            ? 'bg-[var(--danger-bg)] text-[var(--danger-fg)]'
                            : item.impact === 'Medium'
                              ? 'bg-[var(--warning-bg)] text-[var(--warning-fg)]'
                              : 'bg-[var(--surface-muted)] text-[var(--text-600)]'
                        }`}
                      >
                        {item.impact}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 text-sm font-semibold text-[var(--text-950)]">
                Monthly Observations
              </h3>
              <ul className="space-y-2.5 text-xs text-[var(--text-700)]">
                {activeMonthlyReport.observations.map((obs, idx) => (
                  <li
                    key={idx}
                    className="flex items-start gap-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-3"
                  >
                    <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--primary-500)]" />
                    <span>{obs}</span>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        </div>
      )}

      {/* WEEKLY EMPLOYEE REPORT */}
      {reportType === 'weekly' && (
        <div className="space-y-6">
          <section
            className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-6"
            style={{ boxShadow: 'var(--shadow-card)' }}
          >
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
              <div>
                <span className="text-[11px] font-semibold text-[var(--primary-600)]">
                  Weekly Employee Performance Report
                </span>
                <h2 className="mt-1 text-xl font-bold text-[var(--text-950)]">
                  {activeWeeklyReport.employeeName} ({activeWeeklyReport.employeeId})
                </h2>
                <p className="mt-0.5 text-xs text-[var(--text-600)]">
                  {activeWeeklyReport.department} • {activeWeeklyReport.weekLabel}
                </p>
              </div>
              <span className="rounded-xl bg-[var(--primary-50)] px-3 py-1.5 text-xs font-semibold text-[var(--primary-700)]">
                Report ID: {activeWeeklyReport.id}
              </span>
            </div>

            <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Calls Evaluated</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--text-950)]">
                  {activeWeeklyReport.evaluatedCalls}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Average Weekly Score</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--primary-600)]">
                  {activeWeeklyReport.averageScore}%
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Previous Week Score</span>
                <p className="mt-1.5 text-2xl font-bold text-[var(--text-800)]">
                  {activeWeeklyReport.previousWeekScore}%
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-4">
                <span className="text-xs text-[var(--text-500)]">Performance Trend</span>
                <div className="mt-2 flex items-center gap-1.5 text-base font-bold">
                  {activeWeeklyReport.trend === 'up' && (
                    <span className="inline-flex items-center gap-1 text-[var(--success-fg)]">
                      <TrendingUp className="h-5 w-5" /> Improving
                    </span>
                  )}
                  {activeWeeklyReport.trend === 'down' && (
                    <span className="inline-flex items-center gap-1 text-[var(--danger-fg)]">
                      <TrendingDown className="h-5 w-5" /> Declining
                    </span>
                  )}
                  {activeWeeklyReport.trend === 'stable' && (
                    <span className="inline-flex items-center gap-1 text-[var(--text-600)]">
                      <Minus className="h-5 w-5" /> Stable
                    </span>
                  )}
                </div>
              </div>
            </div>
          </section>

          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--text-950)]">
                <CheckCircle2 className="h-4 w-4 text-[var(--success-fg)]" />
                Strengths
              </h3>
              <ul className="space-y-2 text-xs text-[var(--text-700)]">
                {activeWeeklyReport.strengths.map((s, idx) => (
                  <li
                    key={idx}
                    className="rounded-xl border border-[var(--success-border)] bg-[var(--success-bg)] p-3"
                  >
                    {s}
                  </li>
                ))}
              </ul>
            </div>

            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--text-950)]">
                <AlertTriangle className="h-4 w-4 text-[var(--warning-fg)]" />
                Areas Requiring Improvement
              </h3>
              <ul className="space-y-2 text-xs text-[var(--text-700)]">
                {activeWeeklyReport.areasForImprovement.map((a, idx) => (
                  <li
                    key={idx}
                    className="rounded-xl border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3"
                  >
                    {a}
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 lg:col-span-7"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 text-sm font-semibold text-[var(--text-950)]">
                Relevant Call Findings
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-500)]">
                      <th className="pb-2 font-semibold">Call ID</th>
                      <th className="pb-2 font-semibold">Date</th>
                      <th className="pb-2 font-semibold">Category</th>
                      <th className="pb-2 font-semibold text-right">Score</th>
                      <th className="pb-2 font-semibold pl-3">Finding</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {activeWeeklyReport.relevantFindings.map((f) => (
                      <tr key={f.callId}>
                        <td className="py-2.5 font-mono font-semibold text-[var(--text-900)]">
                          {f.callId}
                        </td>
                        <td className="py-2.5 text-[var(--text-600)] whitespace-nowrap">
                          {formatShortDate(f.date)}
                        </td>
                        <td className="py-2.5 text-[var(--text-700)]">{f.category}</td>
                        <td className="py-2.5 text-right">
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${getScoreBadgeClasses(
                              f.score
                            )}`}
                          >
                            {f.score}%
                          </span>
                        </td>
                        <td className="py-2.5 pl-3 text-[var(--text-600)]">{f.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5 lg:col-span-5"
              style={{ boxShadow: 'var(--shadow-card)' }}
            >
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--text-950)]">
                <Lightbulb className="h-4 w-4 text-[var(--primary-500)]" />
                Coaching Recommendations
              </h3>
              <ul className="space-y-2.5 text-xs text-[var(--text-700)]">
                {activeWeeklyReport.recommendations.map((rec, idx) => (
                  <li
                    key={idx}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-3"
                  >
                    {rec}
                  </li>
                ))}
              </ul>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
