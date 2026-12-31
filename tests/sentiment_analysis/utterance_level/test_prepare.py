
import json
import sys
from pathlib import Path

from ai.sentiment_analysis.utterance_level.preprocessing import prepare


def main():
    if len(sys.argv) < 2:
        print("Usage: python test_prepare.py data/input-7.json")
        sys.exit(1)

    input_path = Path(sys.argv[1])

    if not input_path.exists():
        print(f"File not found: {input_path}")
        sys.exit(1)

    # Load transcript
    with input_path.open("r", encoding="utf-8") as f:
        transcript = json.load(f)

    segments = transcript["segments"]

    # Run preprocessing only - NO LLM CALL
    prepared_segments = prepare(segments)

    print("\n" + "=" * 80)
    print("PII MASKING TEST")
    print("=" * 80)

    changed_count = 0
    unchanged_count = 0

    for original, prepared in zip(segments, prepared_segments):
        original_text = original["text"]
        masked_text = prepared["text"]

        if original_text != masked_text:
            changed_count += 1
            status = "MASKED"
        else:
            unchanged_count += 1
            status = "UNCHANGED"

        print(f"\nSegment ID : {prepared['segment_id']}")
        print(f"Speaker    : {original['speaker']}")
        print(f"Status     : {status}")
        print(f"Original   : {original_text}")
        print(f"Masked     : {masked_text}")
        print("-" * 80)

    print("\n" + "=" * 80)
    print("MASKING SUMMARY")
    print("=" * 80)
    print(f"Total segments     : {len(segments)}")
    print(f"Changed segments   : {changed_count}")
    print(f"Unchanged segments : {unchanged_count}")

    # Save prepared output for further inspection
    output_path = input_path.with_name(
        input_path.stem + "_masked.json"
    )

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(
            prepared_segments,
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"\nMasked output saved to: {output_path}")


if __name__ == "__main__":
    main()
