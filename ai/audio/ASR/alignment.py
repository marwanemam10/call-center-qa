from .schemas import AlignedSegment, WordTimestamp

SENTENCE_ENDINGS = (".", "؟", "?", "!")


def group_words_into_segments(
    words: list[WordTimestamp],
    pause_threshold: float = 0.5,
) -> list[AlignedSegment]:
    """Optional helper: group word-level timestamps by pause/punctuation.

    NOTE: The production speaker-aware alignment is handled by Hendy's
    Diarization + Alignment step, which outputs `AlignedTranscript`.
    """
    if not words:
        return []

    segments: list[AlignedSegment] = []
    current_words: list[str] = []
    seg_start: float | None = None
    prev_end: float | None = None

    for item in words:
        word = item.word.strip()
        if not word:
            continue

        gap = (item.start - prev_end) if prev_end is not None else 0.0
        ends_sentence = bool(current_words) and current_words[-1].endswith(SENTENCE_ENDINGS)

        if current_words and (gap >= pause_threshold or ends_sentence):
            segments.append(
                AlignedSegment(
                    start=round(seg_start if seg_start is not None else item.start, 2),
                    end=round(prev_end if prev_end is not None else item.end, 2),
                    speaker="speaker_1",
                    text=" ".join(current_words),
                )
            )
            current_words = []
            seg_start = None

        if seg_start is None:
            seg_start = item.start
        current_words.append(word)
        prev_end = item.end

    if current_words and seg_start is not None and prev_end is not None:
        segments.append(
            AlignedSegment(
                start=round(seg_start, 2),
                end=round(prev_end, 2),
                speaker="speaker_1",
                text=" ".join(current_words),
            )
        )

    return segments
