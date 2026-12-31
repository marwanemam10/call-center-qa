import json
import os
import time
import urllib.error
import urllib.request

from ai.agents.models.sentiment_agents.sentiment_models import PROVIDERS

RETRY_STATUS = {429, 500, 502, 503, 504}

RESPONSE_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "segment_id": {"type": "INTEGER"},
            "polarity": {"type": "STRING", "enum": ["positive", "neutral", "negative", "unclear"]},
            "intensity": {"type": "STRING", "enum": ["mild", "strong"], "nullable": True},
            "emotions": {"type": "ARRAY", "items": {"type": "STRING", "enum": [
                "frustration", "anger", "anxiety", "disappointment", "confusion",
                "gratitude", "satisfaction", "relief"]}},
            "confidence": {"type": "STRING", "enum": ["low", "medium", "high"]},
        },
        "required": ["segment_id", "polarity", "emotions", "confidence"],
    },
}


class LLMError(RuntimeError):
    pass


class GeminiClient:
    def __init__(self, provider: str = "gemini_sentiment", timeout: int = 60, retries: int = 3):
        config = PROVIDERS[provider]
        self.model = config["default_model"]
        self.url = config["url"].format(model=self.model)
        self.api_key = os.environ.get(config["env_key"])
        if not self.api_key:
            raise LLMError(f"Missing environment variable {config['env_key']}")
        self.timeout, self.retries = timeout, retries

    def generate(self, system: str, user: str) -> str:
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": RESPONSE_SCHEMA,
            },
        }).encode()
        request = urllib.request.Request(self.url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": self.api_key})

        for attempt in range(self.retries):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
                return data["candidates"][0]["content"]["parts"][0]["text"]
            except urllib.error.HTTPError as error:
                if error.code not in RETRY_STATUS or attempt == self.retries - 1:
                    raise LLMError(f"Gemini HTTP {error.code}") from error
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == self.retries - 1:
                    raise LLMError("Gemini unreachable") from error
            except (KeyError, IndexError, ValueError) as error:
                raise LLMError("Unexpected Gemini response") from error
            time.sleep(2 ** (attempt + 1))
        raise LLMError("No attempts were made")
