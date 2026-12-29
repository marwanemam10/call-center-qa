from functools import lru_cache

from app.core.config import settings
from app.integrations.storage.base import AudioStorage
from app.integrations.storage.supabase import SupabaseAudioStorage


@lru_cache
def get_audio_storage() -> AudioStorage:
    """Audio recordings live in Supabase Storage (private bucket, signed URLs)."""
    return SupabaseAudioStorage(
        supabase_url=settings.SUPABASE_URL,
        service_role_key=settings.SUPABASE_SERVICE_ROLE_KEY,
        bucket=settings.SUPABASE_STORAGE_BUCKET,
    )
