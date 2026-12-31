import React, { useMemo } from 'react';
import { getDemoCallAudio } from '../../utils/demoAudio';
import { AudioPlayer } from './AudioPlayer';

interface DemoPlayerProps {
  callId: string;
  durationSeconds: number;
}

/** Stand-in for mock calls, which have no recording. */
export const DemoPlayer: React.FC<DemoPlayerProps> = ({ callId, durationSeconds }) => {
  const { url, bars } = useMemo(
    () => getDemoCallAudio(callId, durationSeconds),
    [callId, durationSeconds]
  );

  return (
    <>
      <AudioPlayer
        url={url}
        bars={bars}
        durationSeconds={Math.min(Math.max(durationSeconds, 12), 60)}
      />
      <p className="mt-4 text-xs text-[var(--room-muted)]">
        Demo audio: a generated tone stands in for the recording.
      </p>
    </>
  );
};
