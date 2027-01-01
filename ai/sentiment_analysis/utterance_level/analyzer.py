import json
from pathlib import Path

from ..schemas import UtteranceAnalysis, UtteranceSentiment
from ai.agents.models.common.llm_client import GeminiClient
from ai.agents.models.sentiment_agents.sentiment_models import PROVIDERS
from .response_schema import RESPONSE_SCHEMA
from .parser import ParseError, parse
from .preprocessing import prepare
from .rules import apply_rules

PROMPT = Path(__file__).parents[2] / "agents/prompts/sentiment_prompts/utterance_sentiment.md"


def analyze_utterances(transcript: dict, client=None) -> UtteranceAnalysis:
    client = client or GeminiClient(PROVIDERS["gemini_sentiment"], timeout=60, retries=3)
    segments = transcript["segments"]
    targets = [i for i, s in enumerate(segments) if s["speaker"] == "customer"]
    labels = []

    if targets:
        conversation = "\n".join(json.dumps(t, ensure_ascii=False) for t in prepare(segments))
        user = f"Conversation:\n{conversation}\n\nTarget segment_id values: {targets}"
        system = PROMPT.read_text(encoding="utf-8")
        for attempt in (1, 2):  # one retry for a malformed answer
            try:
                labels = parse(client.generate(system, user, RESPONSE_SCHEMA), targets)
                break
            except ParseError:
                if attempt == 2:
                    raise

    utterances = []
    for label in map(apply_rules, labels):
        seg = segments[label.segment_id]
        utterances.append(UtteranceSentiment(
            **label.model_dump(), start=seg["start"], end=seg["end"], text=seg["text"]))

    return UtteranceAnalysis(
        audio_id=str(transcript["audio_id"]), agent_id=str(transcript["agent_id"]),
        model=client.model, utterances=utterances)
