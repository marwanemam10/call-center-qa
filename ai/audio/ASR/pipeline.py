import os
import time
from pathlib import Path

from dotenv import load_dotenv

from .alignment import group_words_into_segments
from .judge import DEFAULT_JUDGE_MODEL, verify_transcript_with_judge
from .preprocessing import prepare_audio_for_cohere, prepare_audio_for_gemini, validate_audio_file
from .schemas import ASRResult, CorrectionItem
from .transcription import PROJECT_ROOT, transcribe_with_cohere

# Load environment variables from repo root .env and backend/.env
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")


def run_asr_pipeline(
    audio_path: str | Path,
    language: str = "ar",
    cohere_model: str | None = None,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    pause_threshold: float = 0.5,
    use_judge: bool = True,
    cohere_api_key: str | None = None,
    gemini_api_key: str | None = None,
    timeout: float = 120.0,
) -> ASRResult:
    """Run the Cohere Transcribe 2 + Gemini Judge ASR pipeline end-to-end.

    Steps:
    1. Validate and prepare audio for Cohere (converts raw AAC/mislabeled files to WAV).
    2. Transcribe with Cohere Transcribe 2 to get Arabic text + word-level timestamps.
    3. Group word timestamps into sentence/pause-level segments.
    4. Optionally verify segments against the original audio and banking STT reference
       using Gemini Judge (strict 1-to-1 id mapping preserves exact timestamps).
    """
    path = validate_audio_file(audio_path)

    resolved_cohere_key = cohere_api_key or os.getenv("COHERE_API_KEY")
    if not resolved_cohere_key:
        raise EnvironmentError("Missing COHERE_API_KEY in environment or backend/.env.")

    resolved_gemini_key = gemini_api_key or os.getenv("GEMINI_API_KEY")
    if use_judge and not resolved_gemini_key:
        raise EnvironmentError("Missing GEMINI_API_KEY in environment or backend/.env.")

    total_start = time.time()

    # Step 1 & 2: Cohere Transcribe 2 (text + word timestamps in one call)
    cohere_audio = prepare_audio_for_cohere(path)
    cohere_res = transcribe_with_cohere(
        audio=cohere_audio,
        api_key=resolved_cohere_key,
        model=cohere_model,
        language=language,
        timeout=timeout,
    )

    # Step 3: Group word timestamps into segments
    group_start = time.time()
    initial_segments = group_words_into_segments(
        words=cohere_res.words,
        pause_threshold=pause_threshold,
    )
    group_elapsed = time.time() - group_start

    timings: dict[str, float] = {
        "cohere_seconds": round(cohere_res.elapsed_seconds, 3),
        "grouping_seconds": round(group_elapsed, 3),
    }

    final_segments = initial_segments
    corrections: list[CorrectionItem] = []
    needs_review = False
    review_reasons: list[str] = []
    judge_applied = False

    # Step 4 (optional): Multimodal verification judge
    if use_judge and resolved_gemini_key and initial_segments:
        try:
            gemini_audio = prepare_audio_for_gemini(path)
            judge_res = verify_transcript_with_judge(
                audio=gemini_audio,
                aligned_segments=initial_segments,
                word_timestamps=cohere_res.words,
                api_key=resolved_gemini_key,
                model=judge_model,
                timeout=timeout,
            )
            timings["judge_seconds"] = round(judge_res.elapsed_seconds, 3)
            if judge_res.transcript_segments:
                final_segments = judge_res.transcript_segments
                judge_applied = True
            corrections = judge_res.corrections
            needs_review = judge_res.needs_review
            review_reasons = judge_res.review_reasons
        except Exception as exc:
            # Fall back safely to Cohere segments and flag for human review
            needs_review = True
            review_reasons = [f"Judge verification failed: {exc}"]

    timings["total_seconds"] = round(time.time() - total_start, 3)

    return ASRResult(
        audio_path=str(path),
        duration=cohere_res.duration,
        language=cohere_res.language,
        raw_text=cohere_res.text,
        words=cohere_res.words,
        initial_segments=initial_segments,
        final_segments=final_segments,
        corrections=corrections,
        needs_review=needs_review,
        review_reasons=review_reasons,
        judge_applied=judge_applied,
        timings=timings,
    )


if __name__ == "__main__":
    import argparse
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Run the Cohere + Gemini Judge ASR pipeline and output JSON."
    )
    parser.add_argument("audio_path", help="Path to the audio file.")
    parser.add_argument("--language", default="ar", help="Language code (default: ar).")
    parser.add_argument(
        "--pause-threshold",
        type=float,
        default=0.5,
        help="Pause gap in seconds for grouping word timestamps (default: 0.5).",
    )
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Skip Gemini Judge verification and return Cohere segments directly.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional path to save the JSON output file.",
    )
    args = parser.parse_args()

    result = run_asr_pipeline(
        audio_path=args.audio_path,
        language=args.language,
        pause_threshold=args.pause_threshold,
        use_judge=not args.no_judge,
    )
    json_output = result.to_json(indent=2)

    if args.output:
        out_path = Path(args.output)
        out_path.write_text(json_output, encoding="utf-8")
        print(f"Saved JSON to {out_path.resolve()}")
    else:
        print(json_output)
