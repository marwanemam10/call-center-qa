PROVIDERS = {
    "gemini_ticket_validation": {
        "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "env_key": "GEMINI_API_KEY",
        "default_model": "gemini-3.5-flash-lite",
        "model_env": "TICKET_VALIDATION_MODEL",
    },
}
