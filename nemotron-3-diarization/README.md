# nemotron-3-diarization

Standalone speaker diarization ("who spoke when") for **Raqeeb (رقيب)**, built around `nvidia/Nemotron-3-Diarization` via NVIDIA NeMo.

> [!NOTE]
> This package is strictly decoupled from ASR and LLM libraries. It takes audio in and produces a validated `DiarizationResult` JSON contract out, without importing Whisper, DiCoW, OpenAI, Anthropic, or any other ASR/LLM dependency.

## System Requirements

- **Python**: 3.12+
- **System tools**: `ffmpeg` and `ffprobe` on `PATH` (e.g. `apt-get install ffmpeg`), plus `libsndfile1` for NeMo audio loading
- **Hardware**: An NVIDIA GPU with CUDA is recommended for inference (CPU is supported for small clips/testing)

## Installation

Install the lightweight core package (preprocessing, schema, overlap metrics, CLI):

```bash
pip install -e .
```

Install with NeMo ASR runtime dependencies for inference:

```bash
pip install -e ".[nemo]"
```

Install development tools (`pytest`, `ruff`, `mypy`):

```bash
pip install -e ".[dev]"
```

## Hugging Face Access & Licensing

- **HF Token**: `nvidia/Nemotron-3-Diarization` may require accepting the model card terms on Hugging Face and authenticating via `HF_TOKEN` (or `huggingface-cli login`).
  ```bash
  export HF_TOKEN=...
  ```
  **Never** commit `.env` files or paste real tokens into code, docs, or CLI arguments.
- **Model License**: Read the license terms on the `nvidia/Nemotron-3-Diarization` Hugging Face model card before any commercial use. The `nvidia/Nemotron-3-Diarization-preview` repository is evaluation-only and is **not** used by this package.
- **Package License**: TODO — repository `LICENSE` file pending selection.

## Quick Start

### CLI

Run diarization and print JSON to `stdout`:

```bash
nemotron3-diarize /path/to/audio.wav
```

Write atomically to a `.json` file with post-processing and a metrics summary on `stderr`:

```bash
nemotron3-diarize /path/to/audio.mp3 \
  -o /path/to/output.json \
  --device cuda \
  --merge-gap 0.3 \
  --min-segment 0.2 \
  --summary \
  --force
```

### Python API

```python
from nemotron3_diarization.diarizer import DiarizerConfig, NemotronDiarizer
from nemotron3_diarization.overlap import find_overlaps, speaker_stats, summarize

diarizer = NemotronDiarizer(DiarizerConfig(device="cuda", merge_gap_s=0.3))
result = diarizer.diarize("/path/to/audio.wav")

print(result.to_json())
print(summarize(result))
print(speaker_stats(result))
print(find_overlaps(result.segments))
```

## Output Schema (`schema_version = "1.0"`)

```json
{
  "schema_version": "1.0",
  "source_name": "audio.wav",
  "duration_s": 10.0,
  "model_name": "nvidia/Nemotron-3-Diarization",
  "num_speakers": 2,
  "speakers": ["speaker_0", "speaker_1"],
  "segments": [
    {
      "start": 0.69,
      "end": 1.15,
      "speaker": "speaker_0",
      "confidence": null
    },
    {
      "start": 2.0,
      "end": 6.0,
      "speaker": "speaker_1",
      "confidence": null
    }
  ],
  "metadata": {
    "device": "cuda"
  }
}
```

- `source_name` is always the input basename (never a full directory path).
- `confidence` is always present (`null` when the model does not emit per-segment scores).

## CLI Exit Codes

| Exit Code | Meaning |
| --- | --- |
| `0` | Success |
| `2` | Usage or validation error (invalid flags, non-`.json` output, existing output without `--force`) |
| `3` | Audio preprocessing or `ffmpeg`/`ffprobe` error |
| `4` | Model loading or missing `nemo-toolkit[asr]` dependency error |
| `5` | Inference, output parsing, or atomic file write error |

## Metrics Definitions (`overlap.py`)

- `speech_time_s`: Total duration of the union of all speaker segments (seconds).
- `speech_ratio`: `speech_time_s / duration_s` (`0.0` when `duration_s == 0`).
- `overlap_time_s`: Total duration where two or more distinct speakers are active simultaneously (seconds).
- `overlap_ratio`: `overlap_time_s / speech_time_s` (`0.0` when `speech_time_s == 0`).
- `num_overlap_regions`: Count of maximal contiguous multi-speaker overlap regions.
- `silence_time_s`: `max(0.0, duration_s - speech_time_s)` (seconds).
- `SpeakerStats.talk_time_s`: Union duration of a single speaker's segments (seconds).
- `SpeakerStats.share_of_speech`: `talk_time_s / speech_time_s` (may sum to `> 1.0` when speakers overlap).

> [!NOTE]
> `overlap.py` does **not** compute Diarization Error Rate (DER). DER requires reference ground-truth annotations; use an established offline scorer (such as `pyannote.metrics` or `dscore`) for DER evaluation.

## Limitations

- Supports up to **8 speakers** per audio stream.
- Overlapping speech is preserved as overlapping `SpeakerSegment` entries rather than being dropped or forced into single-speaker turns.
- Arabic-specific diarization accuracy has **not** been benchmarked in this repository; evaluate on your own Arabic audio before relying on it in production.

## Integrating an ASR Model

This package never imports an ASR or LLM library. Downstream pipelines (such as Raqeeb) can consume `DiarizationResult.segments`, slice the audio per segment, and pass each slice to any transcriber:

```python
# Illustrative downstream pseudocode (not part of this package)
from nemotron3_diarization.schema import DiarizationResult

result = DiarizationResult.from_json(json_text)
for seg in result.segments:
    audio_slice = slice_audio("/path/to/audio_16k_mono.wav", seg.start, seg.end)
    transcript = my_asr_transcribe(audio_slice, language="ar")
    emit_turn(speaker=seg.speaker, start=seg.start, end=seg.end, text=transcript)
```

## Development Checks

Run lint, strict type-checking, unit tests, and repository hygiene checks:

```bash
ruff check . && mypy src && pytest && python scripts/check_repo.py
```
