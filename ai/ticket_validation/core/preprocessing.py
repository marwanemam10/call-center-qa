"""Stable segment ids and Arabic-aware text normalisation."""
import re
import unicodedata

from ..schemas import Segment

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ـ": None})


def normalize(text: str) -> str:
    text = text.translate(_DIGITS)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = text.translate(_LETTERS).casefold()
    text = re.sub(r"(?<=\d)[,٬](?=\d{3})", "", text)
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", normalize(text)))


def assign_ids(segments: list[Segment]) -> dict[str, Segment]:
    return {f"seg_{i:03d}": segment for i, segment in enumerate(segments, start=1)}


def render(segments: dict[str, Segment]) -> list[dict]:
    return [{"segment_id": sid, "speaker": s.speaker, "text": s.text} for sid, s in segments.items()]
