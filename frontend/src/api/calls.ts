import type { LowScoreReviewStatus, RecordedCall, RecordedCallStatus } from '../types';
import { ApiError, apiRequest } from './client';

export const PAGE_SIZE = 20;
export const TYPING_DELAY_MS = 300;

type ApiAnalysisStatus = 'not_sampled' | 'pending' | 'processing' | 'completed' | 'failed';

interface CallResponse {
  id: number;
  call_code: string;
  agent: { id: number; full_name: string };
  ticket: { id: number; category: string; subcategory: string };
  started_at: string;
  duration_seconds: number;
  analysis_status: ApiAnalysisStatus;
  total_score: number | null;
}

interface PageResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

interface AudioUrlResponse {
  url: string;
  audio_format: string;
}

export interface TicketCategory {
  id: number;
  name: string;
}

export const CALL_STATUS_LABELS: Record<ApiAnalysisStatus, RecordedCallStatus> = {
  not_sampled: 'Not Sampled',
  pending: 'Pending',
  processing: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
};

function toRecordedCall(call: CallResponse): RecordedCall {
  return {
    id: call.call_code,
    recordingId: call.id,
    employeeId: `EMP-${call.agent.id}`,
    employeeName: call.agent.full_name,
    category: call.ticket.category,
    ticketId: call.ticket.id,
    date: call.started_at,
    durationSeconds: call.duration_seconds,
    status: CALL_STATUS_LABELS[call.analysis_status],
    score: call.total_score,
  };
}

/** Encode GET /calls filters for one page of results; empty ones are left out. */
export function buildCallsQuery(
  filters: Record<string, string | undefined>,
  page: number,
): string {
  const query = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
  for (const [key, value] of Object.entries(filters)) {
    if (value) query.set(key, value);
  }
  return query.toString();
}

/** Ignore a partly typed "CALL-" prefix so the list doesn't go blank mid-typing. */
export function normalizeCallSearch(text: string): string {
  return text.trim().replace(/^(call-?|cal|ca|c)(?=\d|$)/i, '');
}

/** `query` comes from buildCallsQuery. */
export async function fetchCalls(query: string): Promise<{ calls: RecordedCall[]; total: number }> {
  const page = await apiRequest<PageResponse<CallResponse>>(`/calls?${query}`);
  return { calls: page.items.map(toRecordedCall), total: page.total };
}

export function fetchTicketCategories(): Promise<TicketCategory[]> {
  return apiRequest<TicketCategory[]>('/ticket-categories');
}

export interface LowScoreSummary {
  threshold: number;
  /** GET /calls `score_max` for "strictly below the threshold"; scores have two decimals. */
  scoreMax: string;
  total: number;
  lowestScore: number | null;
}

export async function fetchLowScoreSummary(): Promise<LowScoreSummary> {
  const settings = await apiRequest<{ qc_score_threshold: number }>('/settings');
  const threshold = settings.qc_score_threshold;
  const scoreMax = Math.max(0, threshold - 0.01).toFixed(2);
  const lowest = await fetchCalls(
    new URLSearchParams({ score_max: scoreMax, sort: 'total_score', page_size: '1' }).toString(),
  );
  return {
    threshold,
    scoreMax,
    total: lowest.total,
    lowestScore: lowest.calls[0]?.score ?? null,
  };
}

export interface Ticket {
  category: string;
  subcategory: string;
  is_complaint: boolean;
  description: string | null;
  resolution_status: string;
}

export function fetchTicket(ticketId: number): Promise<Ticket> {
  return apiRequest<Ticket>(`/tickets/${ticketId}`);
}

interface AnalysisResponse {
  results: {
    compliance: { explanation: string } | null;
    ticket_validation: { explanation: string } | null;
    sentiment: { explanation: string } | null;
    supervisor: { final_explanation: string } | null;
  };
  qc_review: { status: 'pending_review' | 'under_review' | 'reviewed' } | null;
}

export interface CallAnalysis {
  findings: { label: string; text: string }[];
  reviewStatus: LowScoreReviewStatus | null;
}

const REVIEW_STATUS_LABELS = {
  pending_review: 'Pending Review',
  under_review: 'Under Review',
  reviewed: 'Reviewed',
} as const;

export async function fetchCallAnalysis(callId: number): Promise<CallAnalysis> {
  const { results, qc_review } = await apiRequest<AnalysisResponse>(`/calls/${callId}/analysis`);
  return {
    findings: [
      { label: 'Summary', text: results.supervisor?.final_explanation },
      { label: 'Compliance', text: results.compliance?.explanation },
      { label: 'Ticket validation', text: results.ticket_validation?.explanation },
      { label: 'Customer sentiment', text: results.sentiment?.explanation },
    ].filter((finding): finding is { label: string; text: string } => Boolean(finding.text)),
    reviewStatus: qc_review && REVIEW_STATUS_LABELS[qc_review.status],
  };
}

const AUDIO_MIME_TYPES: Record<string, string> = { mp3: 'audio/mpeg', m4a: 'audio/mp4' };

/**
 * Download a recording through its short-lived signed URL. Taking the whole file keeps
 * playback working after the URL expires.
 */
export async function fetchRecording(callId: number): Promise<Blob> {
  const audio = await apiRequest<AudioUrlResponse>(`/calls/${callId}/audio`);
  const response = await fetch(audio.url).catch(() => null);
  if (!response?.ok) {
    throw new ApiError(
      response?.status ?? 0,
      'AUDIO_DOWNLOAD_FAILED',
      'The recording could not be downloaded.',
    );
  }
  // Storage labels .aac files with a type some browsers refuse, so set it from the format.
  const format = audio.audio_format.toLowerCase();
  return new Blob([await response.arrayBuffer()], {
    type: AUDIO_MIME_TYPES[format] ?? `audio/${format}`,
  });
}
