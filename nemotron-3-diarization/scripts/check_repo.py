"""Repository hygiene check for tracked files (stdlib only).

Run from the repository root:
    python scripts/check_repo.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024

FORBIDDEN_EXTENSIONS: frozenset[str] = frozenset(
    {
        # Audio and video
        ".wav",
        ".mp3",
        ".flac",
        ".m4a",
        ".ogg",
        ".opus",
        ".aac",
        ".wma",
        ".amr",
        ".mp4",
        ".mkv",
        ".webm",
        ".mov",
        # Model weights and artifacts
        ".nemo",
        ".ckpt",
        ".pt",
        ".pth",
        ".safetensors",
        ".onnx",
        ".bin",
        ".gguf",
        # Keys
        ".pem",
        ".key",
    }
)

# Split literals so this script does not trigger its own secret scanners.
_HF_TOKEN_RE = re.compile(r"hf_" r"[A-Za-z0-9]{20,}")
_PRIVATE_KEY_RE = re.compile(r"-----BEGIN " r"(?:[A-Z0-9 ]+ )?PRIVATE KEY-----")


def _list_tracked_files(repo_root: Path) -> list[Path]:
    """Return tracked file paths relative to ``repo_root`` using ``git ls-files -z``."""
    git_bin = shutil.which("git")
    if git_bin is None:
        raise FileNotFoundError("git executable not found on PATH")
    result = subprocess.run(  # noqa: S603
        [git_bin, "ls-files", "-z"],
        cwd=repo_root,
        check=True,
        capture_output=True,
    )
    raw_entries = result.stdout.split(b"\x00")
    return [Path(entry.decode("utf-8")) for entry in raw_entries if entry]


def _check_file(repo_root: Path, rel_path: Path) -> list[str]:
    """Check a single tracked file and return a list of violation reasons."""
    reasons: list[str] = []
    name = rel_path.name

    if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
        reasons.append("forbidden environment secret file")

    suffix = rel_path.suffix.lower()
    if suffix in FORBIDDEN_EXTENSIONS:
        reasons.append(f"forbidden extension '{suffix}'")

    full_path = repo_root / rel_path
    if not full_path.is_file():
        return reasons

    size = full_path.stat().st_size
    if size > MAX_FILE_SIZE_BYTES:
        reasons.append(f"file exceeds 5 MB limit ({size} bytes)")
        return reasons

    try:
        text = full_path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        reasons.append(f"could not read file: {exc}")
        return reasons

    if _HF_TOKEN_RE.search(text):
        reasons.append("contains potential Hugging Face token")
    if _PRIVATE_KEY_RE.search(text):
        reasons.append("contains private key header")

    return reasons


def main() -> int:
    """Validate all git-tracked files and exit non-zero on violations."""
    repo_root = Path.cwd().resolve()
    try:
        tracked = _list_tracked_files(repo_root)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"FAIL: could not list git-tracked files: {exc}", file=sys.stderr)
        return 1

    violations: list[tuple[Path, str]] = []
    for rel_path in tracked:
        for reason in _check_file(repo_root, rel_path):
            violations.append((rel_path, reason))

    if violations:
        for rel_path, reason in violations:
            print(f"FAIL: {rel_path.as_posix()} — {reason}")
        return 1

    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
