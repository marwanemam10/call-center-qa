"""Usage: python -m ai.sentiment_analysis.scripts.run_utterance final.json output.json"""
import json
import sys
from pathlib import Path

from ai.sentiment_analysis.utterance_level import analyze_utterances

try:
    from dotenv import load_dotenv

    ROOT_DIR = Path(__file__).resolve().parents[3]
    ENV_PATH = ROOT_DIR / "backend" / ".env"

    load_dotenv(ENV_PATH)
except ImportError:
    pass

source, target = map(Path, sys.argv[1:3])
result = analyze_utterances(json.loads(source.read_text(encoding="utf-8")))
target.write_text(result.model_dump_json(indent=2), encoding="utf-8")
print(f"{len(result.utterances)} utterances -> {target}")
