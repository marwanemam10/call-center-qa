import json

import pytest

from ai.sentiment_analysis.utterance_level import analyze_utterances
from ai.sentiment_analysis.utterance_level.parser import ParseError
from ai.sentiment_analysis.utterance_level.preprocessing import prepare

SEGMENTS = [
    {"start": 0, "end": 1, "speaker": "agent", "text": "أتشرف باسم حضرتك بالكامل"},
    {"start": 1, "end": 2, "speaker": "customer", "text": "هاني مسلمان."},
    {"start": 2, "end": 3, "speaker": "customer", "text": "12/8/1985 و 554120"},
]
CALL = {"audio_id": "1", "agent_id": "7", "segments": SEGMENTS}


def label(i, **extra):
    return {"segment_id": i, "polarity": "neutral", "emotions": [], "confidence": "high", **extra}


class Fake:
    model = "fake"

    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def generate(self, system, user, schema):
        self.sent.append(user)
        return json.dumps(self.answers.pop(0))


def test_masks_pii_for_llm_only():
    client = Fake([label(1), label(2)])
    result = analyze_utterances(CALL, client)
    for secret in ("هاني", "مسلمان", "1985", "554120"):
        assert secret not in client.sent[0]
    assert result.utterances[0].text == "هاني مسلمان."
    assert prepare(SEGMENTS)[2]["text"] == "[DATE] و [NUMBER]"


def test_low_confidence_becomes_unclear():
    client = Fake([label(1, polarity="negative", intensity="strong", emotions=["anger"], confidence="low"),
                   label(2, polarity="positive", emotions=["gratitude", "anger"])])
    first, second = analyze_utterances(CALL, client).utterances
    assert (first.polarity, first.intensity, first.emotions) == ("unclear", None, [])
    assert (second.intensity, second.emotions) == ("mild", ["gratitude"])


def test_retries_once_then_fails():
    assert len(analyze_utterances(CALL, Fake([label(1)], [label(1), label(2)])).utterances) == 2
    with pytest.raises(ParseError):
        analyze_utterances(CALL, Fake([label(1)], [label(1)]))


@pytest.mark.parametrize("text, expected", [
    ("4 8 2 1.", "[NUMBER]."),
    ("8 سبتمبر 1990، إيداع 3000 جنيه", "[DATE]، إيداع 3000 جنيه"),
    ("لأ، أنا نقلت الرحاب المرحلة التانية.", "لأ، أنا نقلت [ADDRESS]."),
    ("سحبت 4000 من مكنة 8841", "سحبت 4000 من مكنة 8841"),
])
def test_masking_patterns(text, expected):
    assert prepare([{"speaker": "customer", "text": text}])[0]["text"] == expected


@pytest.mark.parametrize("text, expected", [
    ("أنا ساكنة في المعادي ومحدش جالي وأنا متضايقة جدا",
     "أنا ساكنة في [ADDRESS] ومحدش جالي وأنا متضايقة جدا"),
    ("أنا نقلت الفلوس امبارح ومحدش رد عليا", "أنا نقلت الفلوس امبارح ومحدش رد عليا"),
    ("رقم الحساب بتاعي 12345", "رقم الحساب بتاعي [NUMBER]"),
    ("5 شارع التحرير، وأنا خايفة", "5 شارع [ADDRESS]، وأنا خايفة"),
    ("أنا كنت بتكلم مع حضرتك امبارح", "أنا كنت بتكلم مع حضرتك امبارح"),
    ("اسمي محمد وعايز أوقف الكارت", "اسمي [NAME] وعايز أوقف الكارت"),
])
def test_keeps_emotion_and_masks_pii(text, expected):
    assert prepare([{"speaker": "customer", "text": text}])[0]["text"] == expected


def test_name_after_filler():
    turns = prepare([
        {"speaker": "agent", "text": "اسم حضرتك؟"},
        {"speaker": "customer", "text": "أيوه طبعاً، محمد علي"},
    ])
    assert turns[1]["text"] == "أيوه طبعاً، [NAME] [NAME]"
