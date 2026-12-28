from .schemas import TranscriptSegment, WordTimestamp

SENTENCE_ENDINGS = (".", "؟", "?", "!")


def group_words_into_segments(
    words: list[WordTimestamp],
    pause_threshold: float = 0.5,
) -> list[TranscriptSegment]:
    """Group word-level timestamps from Cohere into sentence/pause-based segments.

    Splits a new segment whenever the silence gap between consecutive words is at
    least `pause_threshold` seconds or the previous word ends with sentence punctuation.
    """
    if not words:
        return []

    segments: list[TranscriptSegment] = []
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
                TranscriptSegment(
                    start=round(seg_start if seg_start is not None else item.start, 2),
                    end=round(prev_end if prev_end is not None else item.end, 2),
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
            TranscriptSegment(
                start=round(seg_start, 2),
                end=round(prev_end, 2),
                text=" ".join(current_words),
            )
        )

    return segments
