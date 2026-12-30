"""End-to-end audio pipeline: Preprocessing -> (ASR || Diarization) -> Alignment -> Judge."""

from __future__ import annotations

import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ai.audio.ASR.judge import DEFAULT_JUDGE_MODEL, run_asr_judge
from ai.audio.ASR.preprocessing import prepare_audio_for_cohere
from ai.audio.ASR.transcription import run_asr_transcription
from ai.audio.diarization.alignment import align_words_with_diarization
from ai.audio.diarization.diarizer import run_diarization
from ai.audio.schemas import JudgedSegment, JudgedTranscript


def run_audio_pipeline(
    audio_path: str | Path,
    audio_id: str | int,
    agent_id: str | int,
    *,
    language: str = "ar",
    cohere_model: str | None = None,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    use_judge: bool = True,
    cohere_api_key: str | None = None,
    gemini_api_key: str | None = None,
    timeout: float = 120.0,
) -> JudgedTranscript:
    """Run the full RAQEEB audio pipeline end-to-end.

    Steps:
        1. Validate & preprocess audio once (converts raw/mislabeled AAC to real 16kHz mono WAV).
        2. Run Cohere ASR (`raw_text` + `words`) and DeepInfra Diarization in parallel.
        3. Align word timestamps with diarization speaker turns (`speaker_1`, `speaker_2`, ...).
        4. Optionally run multimodal Gemini Judge to map `speaker_map` (`agent`/`customer`),
           fix STT errors against the banking reference, and convert spoken numbers to digits.
    """
    total_start = time.time()

    # Step 1: Preprocess once so both Cohere and DeepInfra receive a valid audio file
    prepared = prepare_audio_for_cohere(Path(audio_path))
    temp_file: Path | None = None
    working_audio_path = prepared.original_path

    if prepared.was_converted:
        tmp = tempfile.NamedTemporaryFile(suffix=Path(prepared.filename).suffix, delete=False)
        temp_file = Path(tmp.name)
        tmp.write(prepared.content)
        tmp.close()
        working_audio_path = temp_file

    try:
        # Step 2: Run ASR and Diarization in parallel
        parallel_start = time.time()
        with ThreadPoolExecutor(max_workers=2) as pool:
            asr_future = pool.submit(
                run_asr_transcription,
                working_audio_path,
                audio_id,
                agent_id,
                language,
                cohere_model,
                cohere_api_key,
                timeout,
            )
            diar_future = pool.submit(
                run_diarization,
                str(working_audio_path),
                timeout=timeout,
            )
            asr_output = asr_future.result()
            diarization_turns = diar_future.result()
        parallel_elapsed = round(time.time() - parallel_start, 3)

        # Step 3: Align words with diarization speaker turns
        align_start = time.time()
        aligned = align_words_with_diarization(asr_output, diarization_turns)
        align_elapsed = round(time.time() - align_start, 3)

        if not use_judge:
            return JudgedTranscript(
                audio_id=aligned.audio_id,
                agent_id=aligned.agent_id,
                duration=aligned.duration,
                language=aligned.language,
                raw_text=asr_output.raw_text,
                speaker_map={},
                segments=[
                    JudgedSegment(
                        start=seg.start,
                        end=seg.end,
                        speaker="unknown",
                        text=seg.text,
                    )
                    for seg in aligned.segments
                ],
                corrections=[],
                needs_review=False,
                review_reasons=[],
                judge_applied=False,
                timings={
                    "asr_and_diarization_parallel_seconds": parallel_elapsed,
                    "alignment_seconds": align_elapsed,
                    "total_seconds": round(time.time() - total_start, 3),
                },
            )

        # Step 4: Multimodal Gemini Judge (speaker_map + corrections + digits)
        judged = run_asr_judge(
            audio_path=working_audio_path,
            aligned_transcript=aligned,
            judge_model=judge_model,
            gemini_api_key=gemini_api_key,
            timeout=timeout,
        )
        judged.raw_text = asr_output.raw_text
        judged.timings = {
            "asr_and_diarization_parallel_seconds": parallel_elapsed,
            "alignment_seconds": align_elapsed,
            **judged.timings,
            "total_seconds": round(time.time() - total_start, 3),
        }
        return judged
    finally:
        if temp_file and temp_file.exists():
            temp_file.unlink(missing_ok=True)


if __name__ == "__main__":
    import argparse
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Run full audio pipeline: Preprocessing -> (ASR || Diarization) -> Alignment -> Judge."
    )
    parser.add_argument("audio_path", help="Path to the audio file.")
    parser.add_argument("--audio-id", required=True, help="Call / audio ID from database.")
    parser.add_argument("--agent-id", required=True, help="Agent ID from database.")
    parser.add_argument("--language", default="ar", help="Language code (default: ar).")
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Skip Gemini Judge and return aligned segments directly.",
    )
    parser.add_argument("--output", default=None, help="Optional JSON output file path.")
    args = parser.parse_args()

    result = run_audio_pipeline(
        audio_path=args.audio_path,
        audio_id=args.audio_id,
        agent_id=args.agent_id,
        language=args.language,
        use_judge=not args.no_judge,
    )
    json_output = result.to_json(indent=2)

    if args.output:
        out_path = Path(args.output)
        out_path.write_text(json_output, encoding="utf-8")
        print(f"Saved JSON to {out_path.resolve()}")
    else:
        print(json_output)
