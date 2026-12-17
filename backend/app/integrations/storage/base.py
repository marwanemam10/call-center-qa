from abc import ABC, abstractmethod


class AudioStorage(ABC):
    """Where call recordings live. The database only stores the `storage_uri`.

    URI format: "<scheme>://<path>", e.g. "local://calls/2026-12-17/abc.wav"
    (later: "s3://bucket/calls/2026-12-17/abc.wav").
    """

    @abstractmethod
    def exists(self, storage_uri: str) -> bool:
        """True if the recording exists in storage."""

    @abstractmethod
    def get_playback_url(self, storage_uri: str, expires_in: int) -> str:
        """A URL the browser can use to play the recording (signed + expiring for S3)."""