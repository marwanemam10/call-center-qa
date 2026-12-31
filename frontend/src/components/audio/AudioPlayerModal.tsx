import React from 'react';
import type { RecordedCall } from '../../types';
import { ListeningRoom } from './ListeningRoom';
import { useEscapeKey } from '../../hooks/useEscapeKey';

interface AudioPlayerModalProps {
  call: RecordedCall | null;
  onClose: () => void;
}

export const AudioPlayerModal: React.FC<AudioPlayerModalProps> = ({ call, onClose }) => {
  useEscapeKey(call !== null, onClose);

  if (!call) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="audio-modal-title"
    >
      <div
        className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-2xl"
        style={{ boxShadow: 'var(--shadow-elevated)' }}
        onClick={(e) => e.stopPropagation()}
      >
        <ListeningRoom
          call={call}
          titleId="audio-modal-title"
          onClose={onClose}
          closeLabel="Close audio player"
        />
      </div>
    </div>
  );
};
