from functools import lru_cache

from app.core.config import settings
from app.integrations.storage.base import AudioStorage
from app.integrations.storage.local import LocalAudioStorage


@lru_cache
def get_audio_storage() -> AudioStorage:
    """Pick the storage backend from settings (STORAGE_BACKEND)."""
    if settings.STORAGE_BACKEND == "local":
        return LocalAudioStorage(
            base_dir=settings.LOCAL_STORAGE_DIR,
            base_url=settings.LOCAL_STORAGE_BASE_URL,
        )
    
    # TODO: add S3/MinIO implementation (integrations/storage/s3.py)
    raise NotImplementedError(
        f"Storage backend '{settings.STORAGE_BACKEND}' is not implemented yet."
    )