const WAVE_BARS = 300;
// Plenty for speech, and keeps long calls light in memory.
const SAMPLE_RATE = 24000;

export interface PreparedRecording {
  playable: Blob;
  /** Loudness of each slice, 0-1 relative to the loudest. */
  levels: number[];
  durationSeconds: number;
}

function measureLoudness(channels: Float32Array[]): number[] {
  const perBar = Math.max(1, Math.floor(channels[0].length / WAVE_BARS));
  const levels = Array.from({ length: WAVE_BARS }, (_, bar) => {
    let energy = 0;
    for (const channel of channels) {
      for (const sample of channel.subarray(bar * perBar, (bar + 1) * perBar)) {
        energy += sample ** 2;
      }
    }
    return Math.sqrt(energy / perBar);
  });
  const loudest = levels.reduce((max, level) => Math.max(max, level), 0) || 1;
  return levels.map((level) => level / loudest);
}

/** 16-bit PCM WAV. */
function encodeWav(channels: Float32Array[]): Blob {
  const frames = channels[0].length;
  const blockAlign = channels.length * 2;
  const header = new DataView(new ArrayBuffer(44));
  const writeText = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) header.setUint8(offset + i, text.charCodeAt(i));
  };
  writeText(0, 'RIFF');
  header.setUint32(4, 36 + frames * blockAlign, true);
  writeText(8, 'WAVEfmt ');
  header.setUint32(16, 16, true); // fmt chunk size
  header.setUint16(20, 1, true); // PCM
  header.setUint16(22, channels.length, true);
  header.setUint32(24, SAMPLE_RATE, true);
  header.setUint32(28, SAMPLE_RATE * blockAlign, true);
  header.setUint16(32, blockAlign, true);
  header.setUint16(34, 16, true);
  writeText(36, 'data');
  header.setUint32(40, frames * blockAlign, true);

  const samples = new Int16Array(frames * channels.length);
  channels.forEach((channel, c) => {
    for (let i = 0; i < frames; i++) {
      samples[i * channels.length + c] = Math.max(-1, Math.min(1, channel[i])) * 32767;
    }
  });
  return new Blob([header.buffer, samples], { type: 'audio/wav' });
}

/**
 * Decode a recording for the player, or return null when the browser cannot decode it.
 * Raw .aac files carry no index, so browsers guess their length and seek to the wrong
 * place; playing the decoded audio keeps sound, clock and waveform in step.
 */
export async function prepareRecording(recording: Blob): Promise<PreparedRecording | null> {
  try {
    const context = new OfflineAudioContext(1, 1, SAMPLE_RATE);
    const audio = await context.decodeAudioData(await recording.arrayBuffer());
    const channels = Array.from({ length: audio.numberOfChannels }, (_, c) =>
      audio.getChannelData(c),
    );
    return {
      playable: recording.type === 'audio/aac' ? encodeWav(channels) : recording,
      levels: measureLoudness(channels),
      durationSeconds: audio.duration,
    };
  } catch {
    return null;
  }
}
