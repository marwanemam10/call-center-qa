"""Mask PII in the LLM copy of the transcript.

Trade-off: numbers are masked aggressively (they carry no emotion); names and
addresses are masked narrowly, so some may leak but complaints survive.
Regex masking is not enough for real customer data.
"""
import re

D = "0-9٠-٩"

MONTHS = (
    "يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|"
    "أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر"
)

DATE_PATTERNS = [
    re.compile(rf"(?<![{D}])(?:19|20)[{D}]{{2}}\s*[/\-]\s*[{D}]{{1,2}}\s*[/\-]\s*[{D}]{{1,2}}(?![{D}])"),
    re.compile(rf"(?<![{D}])[{D}]{{1,2}}\s*[/\-]\s*[{D}]{{1,2}}\s*[/\-]\s*[{D}]{{2,4}}(?![{D}])"),
    re.compile(rf"(?<![{D}])[{D}]{{1,2}}\s+(?:{MONTHS})\s+[{D}]{{2,4}}"),
]

MOBILE_PHONE = re.compile(rf"(?<![{D}])(?:\+?20[\s-]*1[0125]|01[0125])(?:[\s-]*[{D}]){{8}}(?![{D}])")
LANDLINE_PHONE = re.compile(rf"(?<![{D}])0[2-9](?:[\s-]*[{D}]){{7,8}}(?![{D}])")
LONG_NUMBER = re.compile(rf"(?<![{D}])[{D}]{{6,}}(?![{D}])")
SPACED_DIGITS = re.compile(rf"(?<![{D}])[{D}](?:[\s-]+[{D}]){{3,}}(?![{D}])")

# Up to 3 words may sit between the label and the number ("رقم الحساب بتاعي 12345").
SENSITIVE_NUMBER = re.compile(
    rf"((?:رقم\s+(?:الطلب|الاعتراض|الحساب|الكارت|البطاقة)|كود\s+التحقق|OTP)"
    rf"(?:\s+[^\s{D}.،,؟?!]+){{0,3}}?\s*[:：]?\s*)"
    rf"(\+?[{D}](?:[\s-]*[{D}]){{2,}})",
    re.IGNORECASE,
)

# Address: at most 3 words, stopping before anything that starts a new idea.
_STOP = (
    r"(?:(?:بس|لكن|أنا|انا|مش|محدش|ما|من|بقالي|امبارح|النهاردة)(?!\w)"
    r"|(?!وسط)و\w|متضايق|خايف|زعلان)"
)
_WORD = rf"(?!{_STOP})[^\s.،,؟?!]+"
ADDRESS = re.compile(
    r"(?<!\w)(?P<prefix>(?:كنت\s+)?ساكن[ةه]?(?:\s+في)?"
    r"|نقلت(?!\s+(?:ال)?(?:فلوس|مبلغ|رصيد|تحويل))(?:\s+إلى)?"
    r"|عنواني(?:\s+الجديد)?(?:\s+هو)?"
    r"|شارع)"
    rf"\s+{_WORD}(?:\s+{_WORD}){{0,2}}"
)

NAME_REQUEST = re.compile(r"اسم\s+حضرتك|اسمك|باسم\s+حضرتك|اسم\s+العميل")
RELATIVE_NAME = re.compile(
    r"(?:أختي|أخويا|أخي|ابني|بنتي|زوجتي|زوجي|والدي|والدتي)\s+([\u0600-\u06FF]{2,})"
)

# Skipped before a name starts.
FILLERS = set(
    "أيوه ايوه أيوة طبعا طبعاً اه أه آه ماشي تمام حاضر طب ثانية واحدة مساء صباح "
    "النور الخير أهلا أهلاً يا أستاذ أستاذة فندم أنا انا اسمي".split()
)
# A name ends at any of these (also with a leading "و").
BREAKS = set(
    "بس لكن عايز عايزة محتاج محتاجة أنا انا مش رقم كنت عندي عندها هي هو من في "
    "حضرتك مع كده بالكامل".split()
)


def _name_words(text: str) -> list[str]:
    names: list[str] = []
    for word in re.findall(r"[\u0600-\u06FF]+", text):
        if not names and word in FILLERS:
            continue
        if word in BREAKS or (word.startswith("و") and word[1:] in BREAKS):
            break
        names.append(word)
        if len(names) == 4:
            break
    return [w for w in names if len(w) >= 2]


def _introduced_names(text: str) -> list[str]:
    """Names from "اسمي X" or a short "X مع حضرتك" that ends its clause."""
    names = []
    for clause in re.split(r"[،,.؟?!]", text):
        match = re.search(r"(?<!\w)اسمي\s+(.+)", clause)
        if match:
            names += _name_words(match.group(1))
        match = re.fullmatch(r"\s*(.+?)\s+مع\s+حضرتك\s*", clause)
        if match:
            words = match.group(1).split()
            if len(words) <= 3 and not BREAKS.intersection(words):
                names += _name_words(match.group(1))
    return names


def _extract_names(segments: list[dict]) -> set[str]:
    names: set[str] = set()
    asked_name = False

    for seg in segments:
        text = seg["text"]
        if seg["speaker"] == "agent":
            asked_name = bool(NAME_REQUEST.search(text))
            continue

        found = _introduced_names(text)
        if asked_name and not found:
            # first clause that is more than filler: "أيوه طبعاً، محمد علي"
            for clause in re.split(r"[،,.؟?!]", text):
                found = _name_words(clause)
                if found:
                    break
        asked_name = False
        names.update(found)
        for match in RELATIVE_NAME.finditer(text):
            names.update(_name_words(match.group(1)))

    return names


def _mask_names(text: str, names: set[str]) -> str:
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[NAME]", text)
    return text


def prepare(segments: list[dict]) -> list[dict]:
    """Return masked copies for the LLM; segment_id matches the original order."""
    names = _extract_names(segments)
    turns = []

    for i, seg in enumerate(segments):
        text = seg["text"]
        for pattern in DATE_PATTERNS:  # dates first, to avoid partial masking
            text = pattern.sub("[DATE]", text)
        text = SENSITIVE_NUMBER.sub(r"\1[NUMBER]", text)
        text = MOBILE_PHONE.sub("[PHONE]", text)
        text = LANDLINE_PHONE.sub("[PHONE]", text)
        text = SPACED_DIGITS.sub("[NUMBER]", text)
        text = LONG_NUMBER.sub("[NUMBER]", text)
        text = ADDRESS.sub(r"\g<prefix> [ADDRESS]", text)
        text = _mask_names(text, names)
        turns.append({"segment_id": i, "speaker": seg["speaker"], "text": text})

    return turns
