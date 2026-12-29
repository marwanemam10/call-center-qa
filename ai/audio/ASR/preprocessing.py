import io
import mimetypes
import wave
from pathlib import Path

# pyrefly: ignore[missing-import]
import av
import numpy as np

from ai.audio.schemas import PreparedAudio

MIME_MAP: dict[str, str] = {
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
}

COHERE_SUPPORTED_FORMATS = {"flac", "mp3", "mpeg", "mpga", "ogg", "wav"}


def validate_audio_file(audio_path: str | Path) -> Path:
    """Validate that the audio file exists and is non-empty."""
    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"Audio file not found: {path.resolve()}")
    if not path.is_file():
        raise ValueError(f"Audio path is not a file: {path.resolve()}")
    if path.stat().st_size == 0:
        raise ValueError(f"Audio file is empty: {path.resolve()}")
    return path


def guess_audio_mime(audio_file: Path) -> str:
    """Return the best-guess audio MIME type for an audio file path."""
    ext = audio_file.suffix.lower()
    if ext in MIME_MAP:
        return MIME_MAP[ext]
    mime, _ = mimetypes.guess_type(str(audio_file))
    return mime or "audio/wav"


def convert_to_wav_bytes(audio_file: Path, sampling_rate: int = 16000) -> bytes:
    """Decode any audio format via PyAV into 16kHz mono PCM WAV bytes."""
    resampler = av.audio.resampler.AudioResampler(
        format="s16",
        layout="mono",
        rate=sampling_rate,
    )
    chunks: list[np.ndarray] = []
    with av.open(str(audio_file), mode="r") as container:
        audio_stream = container.streams.audio[0]
        for frame in container.decode(audio_stream):
            for resampled in resampler.resample(frame):
                chunks.append(resampled.to_ndarray().reshape(-1))
        for resampled in resampler.resample(None):
            chunks.append(resampled.to_ndarray().reshape(-1))

    pcm = np.concatenate(chunks).astype(np.int16) if chunks else np.array([], dtype=np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sampling_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def prepare_audio_for_cohere(audio_file: Path, sampling_rate: int = 16000) -> PreparedAudio:
    """Prepare audio bytes accepted by Cohere Transcribe 2 (flac/mp3/mpeg/mpga/ogg/wav).

    Converts raw AAC or mislabeled WhatsApp files (e.g. AAC saved as .wav) into
    a real 16kHz mono PCM WAV payload in memory.
    """
    path = validate_audio_file(audio_file)
    ext = path.suffix.lower().lstrip(".")

    with av.open(str(path), mode="r") as container:
        fmt_name = (container.format.name or "").lower()

    is_real_supported = ext in COHERE_SUPPORTED_FORMATS and any(
        fmt in fmt_name for fmt in COHERE_SUPPORTED_FORMATS
    )
    if is_real_supported:
        return PreparedAudio(
            filename=path.name,
            content=path.read_bytes(),
            mime_type=guess_audio_mime(path),
            original_path=path,
            was_converted=False,
        )

    wav_bytes = convert_to_wav_bytes(path, sampling_rate=sampling_rate)
    return PreparedAudio(
        filename=f"{path.stem}.wav",
        content=wav_bytes,
        mime_type="audio/wav",
        original_path=path,
        was_converted=True,
    )


def prepare_audio_for_gemini(audio_file: Path) -> PreparedAudio:
    """Prepare raw audio bytes and MIME type for Gemini multimodal Judge input."""
    path = validate_audio_file(audio_file)
    return PreparedAudio(
        filename=path.name,
        content=path.read_bytes(),
        mime_type=guess_audio_mime(path),
        original_path=path,
        was_converted=False,
    )
