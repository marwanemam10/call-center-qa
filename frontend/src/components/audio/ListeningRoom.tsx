import React from 'react';
import { X } from 'lucide-react';
import type { RecordedCall } from '../../types';
import { formatCallDate, formatDuration } from '../../utils/formatters';
import { DemoPlayer } from './DemoPlayer';
import { RecordingPlayer } from './RecordingPlayer';

interface ListeningRoomProps {
  call: RecordedCall;
  titleId: string;
  onClose: () => void;
  closeLabel: string;
}

/** Top half of every call detail dialog: who, when, the score, and the recording. */
export const ListeningRoom: React.FC<ListeningRoomProps> = ({ call, titleId, onClose, closeLabel }) => (
  <div className="listening-room px-5 pb-5 pt-4 sm:px-7 sm:pb-6">
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <h2 id={titleId} className="text-lg font-semibold">
          {call.id}
        </h2>
        <p className="mt-1 text-sm text-[var(--room-muted)]">
          {call.employeeName} ({call.employeeId}), {call.category}
        </p>
        <p className="mt-0.5 text-sm text-[var(--room-muted)]">
          {formatCallDate(call.date)}, {formatDuration(call.durationSeconds)} long
        </p>
      </div>
      <div className="flex shrink-0 items-start gap-4">
        <div className="text-right">
          {call.score !== null ? (
            <>
              <p className="font-mono text-5xl font-bold leading-none tracking-tighter">{call.score}</p>
              <p className="mt-1 text-xs text-[var(--room-muted)]">out of 100</p>
            </>
          ) : (
            <p className="pt-1 text-sm text-[var(--room-muted)]">{call.status}, no score</p>
          )}
        </div>
        <button
          onClick={onClose}
          className="-me-2 rounded-lg p-1.5 text-[var(--room-muted)] hover:bg-white/10 hover:text-white"
          aria-label={closeLabel}
        >
          <X className="h-5 w-5" />
        </button>
      </div>
    </div>
    <div className="mt-6">
      {call.recordingId !== undefined ? (
        <RecordingPlayer
          key={call.recordingId}
          recordingId={call.recordingId}
          durationSeconds={call.durationSeconds}
        />
      ) : (
        <DemoPlayer key={call.id} callId={call.id} durationSeconds={call.durationSeconds} />
      )}
    </div>
  </div>
);
