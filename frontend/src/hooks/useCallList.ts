import { useEffect, useState } from 'react';
import { fetchCalls, PAGE_SIZE } from '../api/calls';
import { ApiError } from '../api/client';
import type { RecordedCall } from '../types';

interface CallListResult {
  request: string;
  calls: RecordedCall[];
  total: number;
  error: string | null;
}

/**
 * Loads GET /calls for an encoded `query`, keeping the previous rows until the next ones
 * arrive. Pass null while the query is not known yet.
 */
export function useCallList(query: string | null, delayMs = 0) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<CallListResult | null>(null);
  const request = `${attempt}:${query}`;

  useEffect(() => {
    if (query === null) return;
    let cancelled = false;
    const timer = setTimeout(() => {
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
    }, delayMs);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, request, delayMs]);

  return {
    calls: result?.calls ?? [],
    total: result?.total ?? 0,
    pageCount: Math.max(1, Math.ceil((result?.total ?? 0) / PAGE_SIZE)),
    error: result?.error ?? null,
    hasLoaded: result !== null,
    isLoading: result?.request !== request,
    retry: () => setAttempt((n) => n + 1),
  };
}
