PROVIDERS = {
    # "groq": {
    #     "url": "https://api.groq.com/openai/v1/audio/transcriptions",
    #     "env_key": "GROQ_API_KEY",
    #     "default_model": "whisper-large-v3",
    # },
    # "gemini": {
    #     "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    #     "env_key": "GEMINI_API_KEY",
    #     "default_model": "gemini-3.5-transcribe",
    # },
    "gemini_judge": {
        "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "env_key": "GEMINI_API_KEY",
        "default_model": "gemini-3.5-flash-lite",
    },
    "cohere": {
        "url": "https://api.cohere.com/v2/audio/transcriptions",
        "env_key": "COHERE_API_KEY",
        "default_model": "cohere-transcribe-2.0",
    },
}