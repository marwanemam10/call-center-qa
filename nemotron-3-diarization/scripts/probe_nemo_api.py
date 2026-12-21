"""Standalone read-only diagnostic probe for nvidia/Nemotron-3-Diarization via NeMo.

Run this on a machine with ``nemo-toolkit[asr]`` installed to inspect the exact
runtime attributes, ``diarize()`` signature, and output structure before building
the production model wrapper.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import inspect
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

MODEL_ID = "nvidia/Nemotron-3-Diarization"
STREAMING_ATTRS = (
    "chunk_len",
    "chunk_right_context",
    "fifo_len",
    "spkcache_len",
    "spkcache_update_period",
)
CONFIDENCE_KEY_HINTS = ("conf", "prob", "score", "logit")


def _pkg_version(name: str) -> str:
    """Return installed package version or 'not installed'."""
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def _validate_wav_path(raw_path: str) -> Path:
    """Validate that the provided audio path exists, is a file, and ends in .wav."""
    path = Path(raw_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Audio file does not exist: {path.name}")
    if not path.is_file():
        raise ValueError(f"Audio path is not a regular file: {path.name}")
    if path.suffix.lower() != ".wav":
        raise ValueError(f"Expected a .wav file, got: {path.suffix or '<none>'}")
    return path


def _inspect_item(index: int, item: Any) -> None:
    """Print type, structure, and repr for a single diarize() output item."""
    print(f"  item[{index}] type: {type(item)!r}")
    if isinstance(item, str):
        print(f"  item[{index}] raw:  {item!r}")
    elif isinstance(item, Mapping):
        keys = list(item.keys())
        print(f"  item[{index}] keys: {keys}")
        print(f"  item[{index}] repr: {item!r}")
    elif isinstance(item, tuple | list):
        print(f"  item[{index}] len:  {len(item)}")
        print(f"  item[{index}] repr: {item!r}")
    else:
        print(f"  item[{index}] repr: {item!r}")


def _report_confidence_clues(items: Sequence[Any]) -> None:
    """Report whether inspected items have keys or tuple lengths suggesting confidence."""
    if not items:
        print("  confidence_clues: no items returned to inspect")
        return

    first = items[0]
    if isinstance(first, Mapping):
        matching = [
            k for k in first if any(hint in str(k).lower() for hint in CONFIDENCE_KEY_HINTS)
        ]
        print(f"  confidence_clues (dict keys): all={list(first.keys())}, matching={matching}")
    elif isinstance(first, tuple | list):
        print(f"  confidence_clues (sequence len): len(first)={len(first)}")
    elif isinstance(first, str):
        parts = first.strip().split()
        print(f"  confidence_clues (string tokens): token_count={len(parts)}, sample={first!r}")
    else:
        attrs = [a for a in dir(first) if not a.startswith("_")]
        print(f"  confidence_clues (object attrs): {attrs}")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Read-only NeMo API probe for nvidia/Nemotron-3-Diarization."
    )
    parser.add_argument(
        "--audio",
        required=True,
        help="Path to a short 16 kHz mono .wav file.",
    )
    parser.add_argument(
        "--device",
        choices=("cuda", "cpu"),
        default=None,
        help="Optional target device ('cuda' or 'cpu').",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the read-only NeMo diagnostic probe."""
    args = parse_args(argv)

    try:
        audio_path = _validate_wav_path(args.audio)
    except Exception as exc:
        print(f"[ERROR] Invalid --audio argument: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print("=== 1. ENVIRONMENT ===")
    print(f"python: {sys.version.split()[0]}")
    print(f"torch: {_pkg_version('torch')}")
    print(f"nemo_toolkit: {_pkg_version('nemo_toolkit')}")
    hf_set = bool(os.environ.get("HF_TOKEN", "").strip())
    print(f"HF_TOKEN: {'set' if hf_set else 'not set'}")

    try:
        import torch  # type: ignore[import-not-found]

        print(f"cuda_available: {torch.cuda.is_available()}")
        if torch.cuda.is_available():
            print(f"cuda_device_count: {torch.cuda.device_count()}")
    except Exception as exc:
        print(f"torch_probe_error: {type(exc).__name__}: {exc}")

    print("\n=== 2. MODEL LOAD ===")
    try:
        from nemo.collections.asr.models import (  # type: ignore[import-not-found]
            SortformerEncLabelModel,
        )
    except ImportError as exc:
        print(
            "[ERROR] NeMo is not installed. Install with: pip install -e '.[nemo]'\n"
            f"Details: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1

    try:
        diar_model = SortformerEncLabelModel.from_pretrained(MODEL_ID)
        diar_model.eval()
        if args.device is not None and hasattr(diar_model, "to"):
            diar_model = diar_model.to(args.device)
        print(f"loaded_model_class: {type(diar_model).__name__}")
        print(f"device: {getattr(diar_model, 'device', 'unknown')}")
    except Exception as exc:
        print(f"[ERROR] Failed to load {MODEL_ID}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("\n=== 3. STREAMING PARAMETERS ===")
    try:
        has_modules = hasattr(diar_model, "sortformer_modules")
        print(f"hasattr(diar_model, 'sortformer_modules'): {has_modules}")
        if has_modules:
            mods = diar_model.sortformer_modules
            for attr in STREAMING_ATTRS:
                present = hasattr(mods, attr)
                val = getattr(mods, attr, "<missing>") if present else "<missing>"
                print(f"  sortformer_modules.{attr}: hasattr={present}, value={val!r}")
        print(
            "hasattr(diar_model, '_check_streaming_parameters'): "
            f"{hasattr(diar_model, '_check_streaming_parameters')}"
        )
    except Exception as exc:
        print(f"streaming_probe_error: {type(exc).__name__}: {exc}")

    print("\n=== 4. DIARIZE SIGNATURE ===")
    try:
        sig = inspect.signature(diar_model.diarize)
        print(f"signature: {sig}")
        kw_names = [
            name
            for name, param in sig.parameters.items()
            if param.kind
            in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            )
        ]
        print(f"keyword_parameter_names: {kw_names}")
    except Exception as exc:
        print(f"signature_probe_error: {type(exc).__name__}: {exc}")

    print("\n=== 5. DIARIZE OUTPUT ===")
    try:
        out = diar_model.diarize(audio=[str(audio_path)], batch_size=1)
        print(f"type(out): {type(out)!r}")
        if hasattr(out, "__len__"):
            print(f"len(out): {len(out)}")
        if out and hasattr(out, "__getitem__"):
            first_elem = out[0]
            print(f"type(out[0]): {type(first_elem)!r}")
            if hasattr(first_elem, "__len__"):
                print(f"len(out[0]): {len(first_elem)}")
            if isinstance(first_elem, Sequence) and not isinstance(first_elem, str | bytes):
                sample = list(first_elem[:5])
                for idx, item in enumerate(sample):
                    _inspect_item(idx, item)
                _report_confidence_clues(sample)
            else:
                _inspect_item(0, first_elem)
    except Exception as exc:
        print(f"diarize_probe_error: {type(exc).__name__}: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
