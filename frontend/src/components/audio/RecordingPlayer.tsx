import React, { useEffect, useState } from 'react';
import { fetchRecording } from '../../api/calls';
import { ApiError } from '../../api/client';
import { prepareRecording } from '../../utils/prepareRecording';
import type { WaveBar } from '../../utils/demoAudio';
import { AudioPlayer } from './AudioPlayer';

interface RecordingPlayerProps {
  recordingId: number;
  durationSeconds: number;
}

interface LoadedRecording {
  url: string;
  bars: WaveBar[];
  durationSeconds: number;
}

/** Loads a real recording from storage. Give it `key={recordingId}` so state never carries over. */
export const RecordingPlayer: React.FC<RecordingPlayerProps> = ({
  recordingId,
  durationSeconds,
}) => {
  const [recording, setRecording] = useState<LoadedRecording | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let url: string | null = null;

    (async () => {
      try {
        const blob = await fetchRecording(recordingId);
        const prepared = await prepareRecording(blob);
        if (cancelled) return;
        url = URL.createObjectURL(prepared?.playable ?? blob);
        setRecording({
          url,
          bars: prepared?.bars ?? [],
          durationSeconds: prepared?.durationSeconds ?? durationSeconds,
        });
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : 'The recording could not be loaded.');
      }
    })();

    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [recordingId, durationSeconds, attempt]);

  if (error) {
    return (
      <div role="alert" className="flex h-32 flex-col items-center justify-center gap-3 text-sm">
        <p>{error}</p>
        <button
          type="button"
          onClick={() => {
            setError(null);
            setAttempt((n) => n + 1);
          }}
          className="rounded-lg bg-[#f2f2f2] px-3 py-1.5 text-xs font-semibold text-[#340a0e] hover:bg-white"
        >
          Try again
        </button>
      </div>
    );
  }

  if (!recording) {
    return (
      <p
        role="status"
        className="flex h-32 items-center justify-center text-sm text-[var(--room-muted)]"
      >
        Loading recording...
      </p>
    );
  }

  return <AudioPlayer {...recording} />;
};
