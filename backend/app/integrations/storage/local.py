from pathlib import Path
from urllib.parse import quote

from app.integrations.storage.base import AudioStorage

SCHEME = "local://"


class LocalAudioStorage(AudioStorage):
    
    def __init__(self, base_dir: str, base_url: str) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_url = base_url.rstrip("/")

    def _relative(self, storage_uri: str) -> str | None:
        if not storage_uri.startswith(SCHEME):
            return None
        return storage_uri[len(SCHEME):].lstrip("/")

    def _resolve(self, storage_uri: str) -> Path | None:
        relative = self._relative(storage_uri)
        if not relative:
            return None
        path = (self.base_dir / relative).resolve()
        # Block path traversal such as local://../../etc/passwd
        if self.base_dir not in path.parents:
            return None
        return path

    def exists(self, storage_uri: str) -> bool:
        path = self._resolve(storage_uri)
        return path is not None and path.is_file()

    def get_playback_url(self, storage_uri: str, expires_in: int) -> str:
        # Local files are served without signing, so `expires_in` is ignored.
        relative = self._relative(storage_uri) or ""
        return f"{self.base_url}/{quote(relative)}"