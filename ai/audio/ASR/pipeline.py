import os
from pathlib import Path

from dotenv import load_dotenv

from .judge import DEFAULT_JUDGE_MODEL, verify_aligned_transcript_with_judge
from .preprocessing import prepare_audio_for_cohere, prepare_audio_for_gemini, validate_audio_file
from .schemas import AlignedTranscript, ASROutput, JudgedSegment, JudgedTranscript
from .transcription import PROJECT_ROOT, transcribe_with_cohere

# Load environment variables from repo root .env and backend/.env
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")


def run_asr_transcription(
    audio_path: str | Path,
    audio_id: str | int,
    agent_id: str | int,
    language: str = "ar",
    cohere_model: str | None = None,
    cohere_api_key: str | None = None,
    timeout: float = 120.0,
) -> ASROutput:
    """Step 1 (ASR): transcribe audio with Cohere and return raw_text + word timestamps.

    Output matches the shared JSON contract sent to Diarization/Alignment:
    `audio_id`, `agent_id`, `duration`, `language`, `raw_text`, `words`.
    """
    path = validate_audio_file(audio_path)
    resolved_cohere_key = cohere_api_key or os.getenv("COHERE_API_KEY")
    if not resolved_cohere_key:
        raise EnvironmentError("Missing COHERE_API_KEY in environment or backend/.env.")

    cohere_audio = prepare_audio_for_cohere(path)
    cohere_res = transcribe_with_cohere(
        audio=cohere_audio,
        api_key=resolved_cohere_key,
        model=cohere_model,
        language=language,
        timeout=timeout,
    )

    return ASROutput(
        audio_id=audio_id,
        agent_id=agent_id,
        duration=round(cohere_res.duration, 2) if cohere_res.duration is not None else None,
        language=cohere_res.language,
        raw_text=cohere_res.text,
        words=cohere_res.words,
    )


def run_asr_judge(
    audio_path: str | Path,
    aligned_transcript: AlignedTranscript,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    gemini_api_key: str | None = None,
    timeout: float = 120.0,
) -> JudgedTranscript:
    """Step 3 (Judge): verify diarized segments against audio, map speakers, and fix STT errors.

    Preserves `audio_id`, `agent_id`, and exact `start`/`end` timestamps from Alignment.
    Falls back safely to the unedited alignment segments if the Judge fails.
    """
    path = validate_audio_file(audio_path)
    resolved_gemini_key = gemini_api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_gemini_key:
        raise EnvironmentError("Missing GEMINI_API_KEY in environment or backend/.env.")

    try:
        gemini_audio = prepare_audio_for_gemini(path)
        judge_res = verify_aligned_transcript_with_judge(
            audio=gemini_audio,
            aligned_segments=aligned_transcript.segments,
            api_key=resolved_gemini_key,
            model=judge_model,
            timeout=timeout,
        )
        return JudgedTranscript(
            audio_id=aligned_transcript.audio_id,
            agent_id=aligned_transcript.agent_id,
            duration=aligned_transcript.duration,
            language=aligned_transcript.language,
            speaker_map=judge_res.speaker_map,
            segments=judge_res.segments,
            corrections=judge_res.corrections,
            needs_review=judge_res.needs_review,
            review_reasons=judge_res.review_reasons,
            judge_applied=True,
            timings={"judge_seconds": round(judge_res.elapsed_seconds, 3)},
        )
    except Exception as exc:
        fallback_segments = [
            JudgedSegment(
                start=round(seg.start, 2),
                end=round(seg.end, 2),
                speaker="unknown",
                text=seg.text,
            )
            for seg in aligned_transcript.segments
        ]
        return JudgedTranscript(
            audio_id=aligned_transcript.audio_id,
            agent_id=aligned_transcript.agent_id,
            duration=aligned_transcript.duration,
            language=aligned_transcript.language,
            speaker_map={},
            segments=fallback_segments,
            corrections=[],
            needs_review=True,
            review_reasons=[f"Judge verification failed: {exc}"],
            judge_applied=False,
            timings={},
        )


if __name__ == "__main__":
    import argparse
    import json
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Run ASR Step 1 (Cohere) or Step 3 (Gemini Judge).")
    subparsers = parser.add_subparsers(dest="step", required=True)

    asr_parser = subparsers.add_parser("asr", help="Step 1: run Cohere word-level ASR.")
    asr_parser.add_argument("audio_path", help="Path to the audio file.")
    asr_parser.add_argument("--audio-id", required=True, help="Call / audio ID from database.")
    asr_parser.add_argument("--agent-id", required=True, help="Agent ID from database.")
    asr_parser.add_argument("--language", default="ar", help="Language code (default: ar).")
    asr_parser.add_argument("--output", default=None, help="Optional JSON output path.")

    judge_parser = subparsers.add_parser("judge", help="Step 3: run Gemini Judge on aligned JSON.")
    judge_parser.add_argument("audio_path", help="Path to the original audio file.")
    judge_parser.add_argument("aligned_json", help="Path to AlignedTranscript JSON from alignment.")
    judge_parser.add_argument("--output", default=None, help="Optional JSON output path.")

    args = parser.parse_args()

    if args.step == "asr":
        output_obj = run_asr_transcription(
            audio_path=args.audio_path,
            audio_id=args.audio_id,
            agent_id=args.agent_id,
            language=args.language,
        )
    else:
        aligned_data = json.loads(Path(args.aligned_json).read_text(encoding="utf-8"))
        aligned = AlignedTranscript.model_validate(aligned_data)
        output_obj = run_asr_judge(audio_path=args.audio_path, aligned_transcript=aligned)

    json_output = output_obj.to_json(indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.write_text(json_output, encoding="utf-8")
        print(f"Saved JSON to {out_path.resolve()}")
    else:
        print(json_output)
