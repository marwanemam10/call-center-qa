import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Headphones, Search, X, Filter } from 'lucide-react';
import {
  CALL_STATUS_LABELS,
  fetchCalls,
  fetchTicketCategories,
  type TicketCategory,
} from '../../api/calls';
import { ApiError } from '../../api/client';
import type { RecordedCall } from '../../types';
import { AnalysisStatusBadge } from '../../components/common/StatusBadge';
import { EmptyState } from '../../components/common/EmptyState';
import { AudioPlayerModal } from '../../components/audio/AudioPlayerModal';
import { formatCallDate, formatDuration, getScoreBadgeClasses } from '../../utils/formatters';

const PAGE_SIZE = 20;
const TYPING_DELAY_MS = 300;

type ScoreRangeFilter = 'all' | '90-100' | '70-89' | '50-69' | 'below-50';

// Scores are stored with two decimals, so each range ends just before the next one starts.
const SCORE_RANGES: Record<ScoreRangeFilter, { min?: string; max?: string }> = {
  all: {},
  '90-100': { min: '90' },
  '70-89': { min: '70', max: '89.99' },
  '50-69': { min: '50', max: '69.99' },
  'below-50': { max: '49.99' },
};

const NO_FILTERS = {
  callId: '',
  employee: '',
  dateFrom: '',
  dateTo: '',
  category: 'all',
  status: 'all',
  scoreRange: 'all' as ScoreRangeFilter,
};

type Filters = typeof NO_FILTERS;

function buildQuery(filters: Filters, page: number): string {
  const range = SCORE_RANGES[filters.scoreRange];
  const params: Record<string, string | undefined> = {
    // Ignore a partly typed "CALL-" prefix so the list doesn't go blank mid-typing.
    search: filters.callId.trim().replace(/^(call-?|cal|ca|c)(?=\d|$)/i, ''),
    agent: filters.employee.trim(),
    date_from: filters.dateFrom,
    date_to: filters.dateTo,
    category_id: filters.category === 'all' ? undefined : filters.category,
    analysis_status: filters.status === 'all' ? undefined : filters.status,
    score_min: range.min,
    score_max: range.max,
    page: String(page),
    page_size: String(PAGE_SIZE),
  };
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  return query.toString();
}

interface CallsResult {
  request: string;
  calls: RecordedCall[];
  total: number;
  error: string | null;
}

export const CallsManagementPage: React.FC = () => {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [attempt, setAttempt] = useState(0);
  const [categories, setCategories] = useState<TicketCategory[]>([]);
  const [result, setResult] = useState<CallsResult | null>(null);
  const [activeCall, setActiveCall] = useState<RecordedCall | null>(null);

  const query = buildQuery(filters, page);
  const request = `${attempt}:${query}`;
  const isLoading = result?.request !== request;
  const isTyping = Boolean(filters.callId || filters.employee);

  useEffect(() => {
    // The category filter is optional; without it the page still works.
    fetchTicketCategories().then(setCategories, () => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(
      () => {
        fetchCalls(query).then(
          (loaded) => {
            if (!cancelled) setResult({ request, ...loaded, error: null });
          },
          (err) => {
            if (cancelled) return;
            const error = err instanceof ApiError ? err.message : 'Something went wrong.';
            setResult({ request, calls: [], total: 0, error });
          }
        );
      },
      isTyping ? TYPING_DELAY_MS : 0
    );
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, request, isTyping]);

  const updateFilters = (changes: Partial<Filters>) => {
    setFilters((current) => ({ ...current, ...changes }));
    setPage(1);
  };
  const clearFilters = () => updateFilters(NO_FILTERS);

  const hasActiveFilters = (Object.keys(NO_FILTERS) as (keyof Filters)[]).some(
    (key) => filters[key] !== NO_FILTERS[key]
  );
  const calls = result?.calls ?? [];
  const total = result?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-5">
      {/* Search & Filters Card */}
      <section
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
        style={{ boxShadow: 'var(--shadow-card)' }}
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Filter className="h-4 w-4 text-[var(--primary-500)]" />
            <h2 className="text-sm font-semibold text-[var(--text-950)]">
              Search & Filter Recorded Calls
            </h2>
          </div>
          {hasActiveFilters && (
            <button
              onClick={clearFilters}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-default)] px-2.5 py-1 text-xs font-medium text-[var(--text-700)] hover:bg-[var(--surface-muted)]"
            >
              <X className="h-3.5 w-3.5" />
              Clear Filters
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-400)]" />
            <input
              type="text"
              value={filters.callId}
              onChange={(e) => updateFilters({ callId: e.target.value })}
              placeholder="Search Call ID (e.g. CALL-12)"
              className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] py-2 pl-8 pr-3 text-xs text-[var(--text-900)] placeholder:text-[var(--text-400)] focus:border-[var(--primary-500)] focus:outline-none"
            />
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-400)]" />
            <input
              type="text"
              value={filters.employee}
              onChange={(e) => updateFilters({ employee: e.target.value })}
              placeholder="Employee Name or ID..."
              className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] py-2 pl-8 pr-3 text-xs text-[var(--text-900)] placeholder:text-[var(--text-400)] focus:border-[var(--primary-500)] focus:outline-none"
            />
          </div>

          <select
            value={filters.category}
            onChange={(e) => updateFilters({ category: e.target.value })}
            aria-label="Filter by call category"
            className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
          >
            <option value="all">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.name}
              </option>
            ))}
          </select>

          <select
            value={filters.status}
            onChange={(e) => updateFilters({ status: e.target.value })}
            aria-label="Filter by analysis status"
            className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
          >
            <option value="all">All Analysis Statuses</option>
            {Object.entries(CALL_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>

          <select
            value={filters.scoreRange}
            onChange={(e) => updateFilters({ scoreRange: e.target.value as ScoreRangeFilter })}
            aria-label="Filter by score range"
            className="w-full rounded-xl border border-[var(--border-default)] bg-[var(--surface-page)] px-3 py-2 text-xs text-[var(--text-900)] focus:border-[var(--primary-500)] focus:outline-none"
          >
            <option value="all">All Score Ranges</option>
            <option value="90-100">90% – 100% (Excellent)</option>
            <option value="70-89">70% – 89% (Good)</option>
            <option value="50-69">50% – 69% (Needs Attention)</option>
            <option value="below-50">Below 50% (Low Score)</option>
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

      {/* Calls Table */}
      <section
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-card)] p-5"
        style={{ boxShadow: 'var(--shadow-card)' }}
      >
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-950)]">
              Recorded Calls{result && !result.error && ` (${total})`}
            </h2>
            <p className="text-xs text-[var(--text-500)]">
              Click Listen to open the audio playback console for any call recording.
            </p>
          </div>
        </div>

        {!result ? (
          <p role="status" className="py-12 text-center text-sm text-[var(--text-500)]">
            Loading calls...
          </p>
        ) : result.error ? (
          <EmptyState
            title="Could not load calls"
            description={result.error}
            actionLabel="Try Again"
            onAction={() => setAttempt((n) => n + 1)}
          />
        ) : calls.length === 0 ? (
          hasActiveFilters ? (
            <EmptyState
              title="No matching calls found"
              description="Try adjusting your Call ID, employee search, date range, or score filter."
              actionLabel="Clear All Filters"
              onAction={clearFilters}
            />
          ) : (
            <EmptyState
              title="No calls yet"
              description="Calls appear here once they are registered."
            />
          )
        ) : (
          <div
            className={`overflow-x-auto transition-opacity ${isLoading ? 'opacity-60' : ''}`}
            aria-busy={isLoading}
          >
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-500)]">
                  <th className="pb-3 font-semibold">Call ID</th>
                  <th className="pb-3 font-semibold">Employee Name</th>
                  <th className="pb-3 font-semibold">Employee ID</th>
                  <th className="pb-3 font-semibold">Call Date</th>
                  <th className="pb-3 font-semibold">Duration</th>
                  <th className="pb-3 font-semibold">Call Category</th>
                  <th className="pb-3 font-semibold text-right">Score</th>
                  <th className="pb-3 font-semibold">Analysis Status</th>
                  <th className="pb-3 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {calls.map((call) => (
                  <tr key={call.id} className="hover:bg-[var(--surface-muted)]/50">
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
                    <td className="py-3 text-[var(--text-700)]">{call.category}</td>
                    <td className="py-3 text-right">
                      {call.score !== null ? (
                        <span
                          className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${getScoreBadgeClasses(
                            call.score
                          )}`}
                        >
                          {call.score}%
                        </span>
                      ) : (
                        <span className="text-[var(--text-400)]">—</span>
                      )}
                    </td>
                    <td className="py-3">
                      <AnalysisStatusBadge status={call.status} />
                    </td>
                    <td className="py-3 text-right">
                      <button
                        onClick={() => setActiveCall(call)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--primary-500)] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[var(--primary-hover)]"
                      >
                        <Headphones className="h-3.5 w-3.5" />
                        Listen
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {pageCount > 1 && (
          <div className="mt-4 flex items-center justify-end gap-2 text-xs text-[var(--text-600)]">
            <span>
              Page {page} of {pageCount}
            </span>
            <button
              onClick={() => setPage((p) => p - 1)}
              disabled={page <= 1}
              aria-label="Previous page"
              className="rounded-lg border border-[var(--border-default)] p-1.5 hover:bg-[var(--surface-muted)] disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => setPage((p) => p + 1)}
              disabled={page >= pageCount}
              aria-label="Next page"
              className="rounded-lg border border-[var(--border-default)] p-1.5 hover:bg-[var(--surface-muted)] disabled:opacity-40"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </section>

      <AudioPlayerModal call={activeCall} onClose={() => setActiveCall(null)} />
    </div>
  );
};
