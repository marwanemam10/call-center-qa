import React, { useEffect, useRef, useState } from 'react';
import { Pause, Play, Volume2, VolumeX } from 'lucide-react';
import { formatDuration } from '../../utils/formatters';
import type { WaveBar } from '../../utils/demoAudio';

interface AudioPlayerProps {
  url: string;
  bars: WaveBar[];
  durationSeconds: number;
}

const PLAYBACK_SPEEDS = [1, 1.25, 1.5, 2] as const;

/**
 * Waveform player, sits inside a .listening-room. With known speakers the agent is drawn above
 * the centre line and the customer below; otherwise the wave is mirrored around it.
 */
export const AudioPlayer: React.FC<AudioPlayerProps> = ({ url, bars, durationSeconds: duration }) => {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [volume, setVolume] = useState(0.8);
  const [isMuted, setIsMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState<number>(1);

  const hasSpeakers = bars.some((bar) => bar.speaker);

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.volume = isMuted ? 0 : volume;
  }, [volume, isMuted]);

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.playbackRate = playbackRate;
  }, [playbackRate]);

  const togglePlay = async () => {
    const el = audioRef.current;
    if (!el) return;
    if (isPlaying) {
      el.pause();
      setIsPlaying(false);
    } else {
      try {
        await el.play();
        setIsPlaying(true);
      } catch {
        setIsPlaying(false);
      }
    }
  };

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const nextTime = Number(e.target.value);
    setCurrentTime(nextTime);
    if (audioRef.current) {
      audioRef.current.currentTime = nextTime;
    }
  };

  const progressPercent = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;

  return (
    <div>
      <audio
        ref={audioRef}
        src={url}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onEnded={() => setIsPlaying(false)}
      />

      <div className={hasSpeakers ? 'grid grid-cols-[4.5rem_1fr] items-stretch gap-3' : undefined}>
        {hasSpeakers && (
          <div className="flex flex-col justify-around py-3 text-xs">
            <span className="text-[var(--lane-agent)]">Agent</span>
            <span className="text-[var(--lane-customer)]">Customer</span>
          </div>
        )}
        <div className="wave-seek relative h-32 rounded-lg">
          <svg
            viewBox={`0 0 ${Math.max(1, bars.length * 4)} 120`}
            preserveAspectRatio="none"
            className="h-full w-full"
            aria-hidden="true"
          >
            <line x1="0" x2={bars.length * 4} y1="60" y2="60" stroke="var(--room-line)" strokeWidth="1" />
            {bars.map((bar, i) => {
              const height = Math.max(1.5, bar.level * 52);
              const played = ((i + 0.5) / bars.length) * 100 <= progressPercent;
              return (
                <rect
                  key={i}
                  x={i * 4}
                  y={bar.speaker === 'customer' ? 61 : 59 - height}
                  width="2.4"
                  height={bar.speaker ? height : height * 2 + 2}
                  fill={bar.speaker === 'customer' ? 'var(--lane-customer)' : 'var(--lane-agent)'}
                  opacity={played ? 1 : 0.42}
                />
              );
            })}
          </svg>
          <span
            className="pointer-events-none absolute inset-y-0 w-0.5 bg-[#f2f2f2]"
            style={{ left: `${progressPercent}%` }}
          />
          <input
            type="range"
            min={0}
            max={duration || 1}
            step={0.1}
            value={currentTime}
            onChange={handleSeek}
            aria-label="Seek in the recording"
            aria-valuetext={`${formatDuration(currentTime)} of ${formatDuration(duration)}`}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </div>
      </div>

      {/* Controls */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={togglePlay}
            className="flex h-12 w-12 items-center justify-center rounded-full bg-[#f2f2f2] text-[#340a0e] transition-colors hover:bg-white"
            aria-label={isPlaying ? 'Pause call recording' : 'Play call recording'}
          >
            {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
          </button>

          <span className="whitespace-nowrap font-mono text-sm tabular-nums">
            {formatDuration(currentTime)} / {formatDuration(duration)}
          </span>

          {/* Volume */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setIsMuted((m) => !m)}
              className="rounded-lg p-1.5 text-[var(--room-muted)] hover:bg-white/10 hover:text-white"
              aria-label={isMuted ? 'Unmute' : 'Mute'}
            >
              {isMuted || volume === 0 ? (
                <VolumeX className="h-4 w-4" />
              ) : (
                <Volume2 className="h-4 w-4" />
              )}
            </button>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={isMuted ? 0 : volume}
              onChange={(e) => {
                setIsMuted(false);
                setVolume(Number(e.target.value));
              }}
              aria-label="Volume"
              className="h-1.5 w-20 cursor-pointer appearance-none rounded-lg bg-[#f2f2f2]/30 accent-[#f2f2f2]"
            />
          </div>
        </div>

        {/* Playback speed */}
        <div className="flex items-center gap-1 rounded-lg border border-[var(--room-line)] p-0.5">
          {PLAYBACK_SPEEDS.map((speed) => (
            <button
              key={speed}
              type="button"
              onClick={() => setPlaybackRate(speed)}
              className={`rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                playbackRate === speed
                  ? 'bg-[#f2f2f2] text-[#340a0e]'
                  : 'text-[var(--room-muted)] hover:text-white'
              }`}
            >
              {speed}x
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
