from abc import ABC, abstractmethod


class AudioStorage(ABC):
    """Where call recordings live (Supabase Storage). The database only stores `storage_uri`.

    URI format: "supabase://<bucket>/<object_key>", e.g. "supabase://calls-audio/call-1.aac"
    ("s3://<bucket>/<object_key>" is also accepted).
    Playback URLs are generated on demand as short-lived signed URLs.
    """

    @abstractmethod
    def exists(self, storage_uri: str) -> bool:
        """True if the recording exists in storage."""

    @abstractmethod
    def get_playback_url(self, storage_uri: str, expires_in: int) -> str:
        """A URL the browser can use to play the recording (signed + expiring for S3)."""