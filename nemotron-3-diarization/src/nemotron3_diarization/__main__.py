"""Module entry point for ``python -m nemotron3_diarization``."""

from __future__ import annotations

import sys

from nemotron3_diarization.cli import main

if __name__ == "__main__":
    sys.exit(main())
