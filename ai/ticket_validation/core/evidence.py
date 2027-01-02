"""Programmatic evidence check. Timestamps and speakers come from the transcript, never from the LLM."""
from .preprocessing import normalize
from ..schemas import Evidence, Quote, Segment


def _contains(haystack: str, needle: str) -> bool:
    """Whole-word match; only the attached Arabic conjunctions may be left out of the quote."""
    return any(f" {prefix}{needle} " in f" {haystack} " for prefix in ("", "و", "ف"))


class EvidenceStore:
    def __init__(self, segments: dict[str, Segment]):
        self.segments = segments
        self.items: list[Evidence] = []
        self.rejected = 0
        self._seen: dict[tuple[str, str], Evidence] = {}

    def verify(self, quotes: list[Quote]) -> list[Evidence]:
        """Return only quotes that really exist (on word boundaries) in the cited segment."""
        valid = []
        for q in quotes:
            segment = self.segments.get(q.segment_id)
            needle = normalize(q.quote)
            if not segment or not needle or not _contains(normalize(segment.text), needle):
                self.rejected += 1
                continue
            key = (q.segment_id, needle)
            if key not in self._seen:
                item = Evidence(evidence_id=f"ev_{len(self.items) + 1}", segment_id=q.segment_id,
                                speaker=segment.speaker, start=segment.start, end=segment.end,
                                quote=q.quote)
                self._seen[key] = item
                self.items.append(item)
            valid.append(self._seen[key])
        return valid
