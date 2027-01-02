"""Minimal Gemini JSON client (stdlib only): timeout, retries, structured output."""
import json
import os
import time
import urllib.error
import urllib.request

RETRY_STATUS = {429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    pass


class GeminiClient:
    def __init__(self, config: dict, timeout: int = 90, retries: int = 4):
        self.model = os.environ.get(config.get("model_env", ""), "") or config["default_model"]
        self.url = config["url"].format(model=self.model)
        self.api_key = os.environ.get(config["env_key"])
        if not self.api_key:
            raise LLMError(f"Missing environment variable {config['env_key']}")
        self.timeout, self.retries = timeout, retries

    def generate(self, system: str, user: str, schema: dict) -> str:
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        }).encode()
        request = urllib.request.Request(self.url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": self.api_key})

        for attempt in range(self.retries):
            last = attempt == self.retries - 1
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
                parts = data["candidates"][0]["content"]["parts"]
                return "".join(part.get("text", "") for part in parts)
            except urllib.error.HTTPError as error:
                if error.code not in RETRY_STATUS or last:
                    raise LLMError(f"Gemini HTTP {error.code}") from error
            except (urllib.error.URLError, TimeoutError) as error:
                if last:
                    raise LLMError("Gemini unreachable") from error
            except (KeyError, IndexError, ValueError) as error:
                raise LLMError("Unexpected Gemini response") from error
            time.sleep(5 * 2 ** attempt)
        raise LLMError("No attempts were made")
