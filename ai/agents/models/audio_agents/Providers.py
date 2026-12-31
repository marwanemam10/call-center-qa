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
    "diarization": {
        "url": "https://api.deepinfra.com/v1/inference/nvidia/Nemotron-3-Diarization",
        "env_key": "DEEPINFRA_API_KEY",
        "default_model": "nvidia/Nemotron-3-Diarization",
    },
    "deepinfra_embeddings": {
        "url": "https://api.deepinfra.com/v1/openai/embeddings",
        "env_key": "DEEPINFRA_API_KEY",
        "default_model": "BAAI/bge-m3",
    },
}