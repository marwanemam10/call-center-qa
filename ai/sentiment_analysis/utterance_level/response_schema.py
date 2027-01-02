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