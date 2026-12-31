import type { RecordedCall, RecordedCallStatus } from '../types';
import { ApiError, apiRequest } from './client';

type ApiAnalysisStatus = 'not_sampled' | 'pending' | 'processing' | 'completed' | 'failed';

interface CallResponse {
  id: number;
  call_code: string;
  agent: { id: number; full_name: string };
  ticket: { category: string; subcategory: string };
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
    date: call.started_at,
    durationSeconds: call.duration_seconds,
    status: CALL_STATUS_LABELS[call.analysis_status],
    score: call.total_score === null ? null : Math.round(call.total_score),
  };
}

/** `query` holds the filters of GET /calls, already encoded. */
export async function fetchCalls(query: string): Promise<{ calls: RecordedCall[]; total: number }> {
  const page = await apiRequest<PageResponse<CallResponse>>(`/calls?${query}`);
  return { calls: page.items.map(toRecordedCall), total: page.total };
}

export function fetchTicketCategories(): Promise<TicketCategory[]> {
  return apiRequest<TicketCategory[]>('/ticket-categories');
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
