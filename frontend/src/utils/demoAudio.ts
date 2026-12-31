/**
 * Generates an in-memory WAV audio Blob URL for demo call playback.
 * Produces a gentle, non-intrusive synthetic telephony cadence so that
 * HTMLAudioElement play/pause, seeking, volume, and playbackRate work reliably
 * without requiring external MP3/WAV files.
 */
export interface WaveBar {
  /** Loudness (RMS) of this slice, 0-1 relative to the loudest slice. */
  level: number;
  /** Absent when the recording has no speaker separation. */
  speaker?: 'agent' | 'customer';
}

export interface DemoCallAudio {
  url: string;
  bars: WaveBar[];
}

const WAVE_BARS = 300;
const PHRASE_SECONDS = 2.4;
const cachedAudio = new Map<string, DemoCallAudio>();

export function getDemoCallAudio(callId: string, durationSeconds: number): DemoCallAudio {
  const key = `${callId}-${durationSeconds}`;
  const existing = cachedAudio.get(key);
  if (existing) return existing;

  const sampleRate = 8000;
  // Cap synthesized buffer to 60s for instant generation while keeping realistic feel
  const effectiveDuration = Math.min(Math.max(durationSeconds, 12), 60);
  const numSamples = sampleRate * effectiveDuration;
  const buffer = new ArrayBuffer(44 + numSamples * 2);
  const view = new DataView(buffer);

  const writeString = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  // RIFF header
  writeString(0, 'RIFF');
  view.setUint32(4, 36 + numSamples * 2, true);
  writeString(8, 'WAVE');
  writeString(12, 'fmt ');
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, 'data');
  view.setUint32(40, numSamples * 2, true);

  // Deterministic seed from callId
  let seed = 0;
  for (let i = 0; i < callId.length; i++) {
    seed = (seed * 31 + callId.charCodeAt(i)) % 10000;
  }

  for (let i = 0; i < numSamples; i++) {
    const t = i / sampleRate;
    // Brief opening chime (0.0s - 0.6s)
    if (t < 0.6) {
      const env = Math.sin((t / 0.6) * Math.PI);
      const sample = Math.sin(2 * Math.PI * 440 * t) * 0.14 * env;
      view.setInt16(44 + i * 2, Math.round(sample * 32767), true);
      continue;
    }

    // Simulated alternating speaker cadence (gentle low-volume warm harmonic)
    const phraseIndex = Math.floor(t / PHRASE_SECONDS);
    const phraseOffset = t % PHRASE_SECONDS;
    const isSpeaking = phraseOffset < 1.75;
    const isAgent = (phraseIndex + seed) % 2 === 0;
    const baseFreq = isAgent ? 185 + ((seed % 5) * 6) : 235 + ((seed % 4) * 8);

    let sample = 0;
    if (isSpeaking) {
      const syllableMod = 0.5 + 0.5 * Math.sin(2 * Math.PI * 3.8 * t);
      const envelope = Math.min(phraseOffset * 8, 1) * Math.min((1.75 - phraseOffset) * 8, 1);
      const wave =
        0.55 * Math.sin(2 * Math.PI * baseFreq * t) +
        0.25 * Math.sin(2 * Math.PI * (baseFreq * 1.5) * t) +
        0.1 * Math.sin(2 * Math.PI * (baseFreq * 2) * t);
      sample = wave * 0.08 * syllableMod * envelope;
    }

    view.setInt16(44 + i * 2, Math.round(sample * 32767), true);
  }

  const blob = new Blob([buffer], { type: 'audio/wav' });
  const url = URL.createObjectURL(blob);

  // Read the bars back from the generated samples so the drawing matches the sound.
  const perBar = Math.floor(numSamples / WAVE_BARS);
  const levels = Array.from({ length: WAVE_BARS }, (_, bar) => {
    let energy = 0;
    for (let i = bar * perBar; i < (bar + 1) * perBar; i++) {
      energy += view.getInt16(44 + i * 2, true) ** 2;
    }
    return Math.sqrt(energy / perBar);
  });
  const chimeBars = Math.ceil((0.6 * sampleRate) / perBar);
  const loudest = Math.max(1, ...levels.slice(chimeBars));
  const bars = levels.map((level, bar): WaveBar => {
    const phrase = Math.floor(((bar + 0.5) * perBar) / sampleRate / PHRASE_SECONDS);
    return {
      level: Math.min(1, level / loudest),
      speaker: (phrase + seed) % 2 === 0 ? 'agent' : 'customer',
    };
  });

  const audio = { url, bars };
  cachedAudio.set(key, audio);
  return audio;
}
