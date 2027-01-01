import React, { useEffect, useState } from 'react';
import { Filter, Search, X, Eye } from 'lucide-react';
import {
  buildCallsQuery,
  fetchLowScoreSummary,
  fetchTicketCategories,
  normalizeCallSearch,
  TYPING_DELAY_MS,
  type LowScoreSummary,
  type TicketCategory,
} from '../../api/calls';
import { ApiError } from '../../api/client';
import { useCallList } from '../../hooks/useCallList';
import type { RecordedCall } from '../../types';
import { EmptyState } from '../../components/common/EmptyState';
import { Pagination } from '../../components/common/Pagination';
import { formatCallDate, formatDuration, getScoreBadgeClasses } from '../../utils/formatters';
import { CallReviewModal } from './CallReviewModal';

const NO_FILTERS = { callId: '', employee: '', dateFrom: '', dateTo: '', category: 'all' };

type Filters = typeof NO_FILTERS;

function buildQuery(filters: Filters, scoreMax: string, page: number): string {
  return buildCallsQuery(
    {
      search: normalizeCallSearch(filters.callId),
      agent: filters.employee.trim(),
      date_from: filters.dateFrom,
      date_to: filters.dateTo,
      category_id: filters.category === 'all' ? undefined : filters.category,
      score_max: scoreMax,
    },
    page
  );
}

export const LowScoreCallsPage: React.FC = () => {
  const [summary, setSummary] = useState<LowScoreSummary | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaryAttempt, setSummaryAttempt] = useState(0);
  const [categories, setCategories] = useState<TicketCategory[]>([]);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [selectedCall, setSelectedCall] = useState<RecordedCall | null>(null);

  const list = useCallList(
    summary && buildQuery(filters, summary.scoreMax, page),
    filters.callId || filters.employee ? TYPING_DELAY_MS : 0
  );
  const error = summaryError ?? list.error;

  useEffect(() => {
    // The category filter is optional; without it the page still works.
    fetchTicketCategories().then(setCategories, () => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchLowScoreSummary().then(
      (loaded) => {
        if (!cancelled) setSummary(loaded);
      },
      (err) => {
        if (cancelled) return;
        setSummaryError(err instanceof ApiError ? err.message : 'Something went wrong.');
      }
    );
    return () => {
      cancelled = true;
    };
  }, [summaryAttempt]);

  const retry = () => {
    if (!summaryError) return list.retry();
    setSummaryError(null);
    setSummaryAttempt((n) => n + 1);
  };

  const updateFilters = (changes: Partial<Filters>) => {
    setFilters((current) => ({ ...current, ...changes }));
    setPage(1);
  };
  const clearFilters = () => updateFilters(NO_FILTERS);

  const hasFilters = (Object.keys(NO_FILTERS) as (keyof Filters)[]).some(
    (key) => filters[key] !== NO_FILTERS[key]
  );
  const thresholdLabel = summary ? `${summary.threshold}%` : 'the threshold';

  return (
    <div className="space-y-6">
      {/* A. Overview KPIs */}
      <section className="grid grid-cols-1 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-2 sm:grid-cols-3">
        {[
          {
            label: 'Low-Score Calls',
            value: summary?.total ?? '—',
            hint: `Scored below ${thresholdLabel}`,
          },
          {
            label: 'Lowest Score',
            value: summary?.lowestScore != null ? `${summary.lowestScore}%` : '—',
            hint: 'Across all low-score calls',
          },
          {
            label: 'Score Threshold',
            value: summary ? `${summary.threshold}%` : '—',
            hint: 'From the system settings',
          },
        ].map(({ label, value, hint }) => (
          <div key={label} className="rounded-xl bg-[var(--surface-card)] p-4">
            <p className="text-xs font-medium text-[var(--text-600)]">{label}</p>
            <p className="mt-2 text-2xl font-bold text-[var(--text-950)]">{value}</p>
            <p className="mt-1 text-[11px] text-[var(--text-500)]">{hint}</p>
          </div>
        ))}
      </section>

      {/* D. Filters */}
      <section
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
        style={{ boxShadow: 'var(--shadow-card)' }}
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Filter className="h-4 w-4 text-[var(--primary-500)]" />
            <h2 className="text-sm font-semibold text-[var(--text-950)]">
              Filter Low-Score Quality Control Queue
            </h2>
          </div>
          {hasFilters && (
            <button
              onClick={clearFilters}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-default)] px-2.5 py-1 text-xs font-medium text-[var(--text-700)] hover:bg-[var(--surface-muted)]"
            >
              <X className="h-3.5 w-3.5" />
              Clear Filters
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-400)]" />
            <input
              type="text"
              value={filters.callId}
              onChange={(e) => updateFilters({ callId: e.target.value })}
              placeholder="Search Call ID..."
              className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] py-2 pl-8 pr-3 text-xs text-[var(--text-900)] placeholder:text-[var(--text-400)] focus:border-[var(--primary-500)] focus:outline-none"
            />
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-400)]" />
            <input
              type="text"
              value={filters.employee}
              onChange={(e) => updateFilters({ employee: e.target.value })}
              placeholder="Search Employee..."
              className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] py-2 pl-8 pr-3 text-xs text-[var(--text-900)] placeholder:text-[var(--text-400)] focus:border-[var(--primary-500)] focus:outline-none"
            />
          </div>

          <select
            value={filters.category}
            onChange={(e) => updateFilters({ category: e.target.value })}
            aria-label="Filter by ticket category"
            className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
          >
            <option value="all">All Ticket Categories</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.name}
              </option>
            ))}
          </select>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:col-span-2 lg:col-span-3">
            <div className="flex min-w-0 flex-1 items-center gap-2">
              <span className="text-[11px] font-medium text-[var(--text-500)] shrink-0">From</span>
              <input
                type="date"
                value={filters.dateFrom}
                onChange={(e) => updateFilters({ dateFrom: e.target.value })}
                aria-label="Date from"
                className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
              />
            </div>
            <div className="flex min-w-0 flex-1 items-center gap-2">
              <span className="text-[11px] font-medium text-[var(--text-500)] shrink-0">To</span>
              <input
                type="date"
                value={filters.dateTo}
                onChange={(e) => updateFilters({ dateTo: e.target.value })}
                aria-label="Date to"
                className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
              />
            </div>
          </div>
        </div>
      </section>

      {/* B. Low Score Calls Table */}
      <section
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
        style={{ boxShadow: 'var(--shadow-card)' }}
      >
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-950)]">
              Calls Below {thresholdLabel}
              {list.hasLoaded && !error && ` (${list.total})`}
            </h2>
            <p className="text-xs text-[var(--text-500)]">
              Open a call to hear the recording and read its ticket and analysis.
            </p>
          </div>
        </div>

        {error ? (
          <EmptyState
            title="Could not load low-score calls"
            description={error}
            actionLabel="Try Again"
            onAction={retry}
          />
        ) : !list.hasLoaded ? (
          <p role="status" className="py-12 text-center text-sm text-[var(--text-500)]">
            Loading calls...
          </p>
        ) : list.calls.length === 0 ? (
          hasFilters ? (
            <EmptyState
              title="No low-score calls match your filters"
              description="Adjust your search or filter criteria to see more calls."
              actionLabel="Clear Filters"
              onAction={clearFilters}
            />
          ) : (
            <EmptyState
              title="No low-score calls"
              description={`Analyzed calls that score below ${thresholdLabel} will appear here.`}
            />
          )
        ) : (
          <div
            className={`overflow-x-auto transition-opacity ${list.isLoading ? 'opacity-60' : ''}`}
            aria-busy={list.isLoading}
          >
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-500)]">
                  <th className="pb-3 font-semibold">Call ID</th>
                  <th className="pb-3 font-semibold">Employee Name</th>
                  <th className="pb-3 font-semibold">Employee ID</th>
                  <th className="pb-3 font-semibold">Call Date</th>
                  <th className="pb-3 font-semibold">Duration</th>
                  <th className="pb-3 font-semibold text-right">Quality Score</th>
                  <th className="pb-3 font-semibold pl-4">Ticket ID</th>
                  <th className="pb-3 font-semibold">Ticket Category</th>
                  <th className="pb-3 font-semibold text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {list.calls.map((call) => (
                  <tr
                    key={call.id}
                    onClick={() => setSelectedCall(call)}
                    className="cursor-pointer hover:bg-[var(--surface-muted)]/60"
                  >
                    <td className="py-3 whitespace-nowrap font-mono font-semibold text-[var(--text-950)]">
                      {call.id}
                    </td>
                    <td className="py-3 font-medium text-[var(--text-900)]">{call.employeeName}</td>
                    <td className="py-3 font-mono text-[var(--text-600)]">{call.employeeId}</td>
                    <td className="py-3 text-[var(--text-600)] whitespace-nowrap">
                      {formatCallDate(call.date)}
                    </td>
                    <td className="py-3 font-mono text-[var(--text-700)]">
                      {formatDuration(call.durationSeconds)}
                    </td>
                    <td className="py-3 text-right">
                      <span
                        className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${getScoreBadgeClasses(
                          call.score
                        )}`}
                      >
                        {call.score}%
                      </span>
                    </td>
                    <td className="py-3 pl-4 whitespace-nowrap font-mono font-medium text-[var(--primary-700)]">
                      TKT-{call.ticketId}
                    </td>
                    <td className="py-3 text-[var(--text-700)]">{call.category}</td>
                    <td className="py-3 text-right">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedCall(call);
                        }}
                        className="inline-flex items-center gap-1 rounded-xl border border-[var(--primary-300)] bg-[var(--primary-50)] px-2.5 py-1 text-xs font-semibold text-[var(--primary-700)] hover:bg-[var(--primary-100)]"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Pagination page={page} pageCount={list.pageCount} onChange={setPage} />
      </section>

      {selectedCall && (
        <CallReviewModal
          key={selectedCall.id}
          call={selectedCall}
          onClose={() => setSelectedCall(null)}
        />
      )}
    </div>
  );
};
