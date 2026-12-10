"""Offline CLI helper to download verified Piper voice models for enabled languages."""

from __future__ import annotations

import argparse
from pathlib import Path

from piper_tts.download_voices import download_voice

from app.core.config import get_settings
from app.services.voice.languages import LANGUAGE_CATALOG


def main() -> None:
    parser = argparse.ArgumentParser(description="Download local Piper ONNX voice models.")
    parser.add_argument(
        "--language",
        choices=[*sorted(LANGUAGE_CATALOG.keys()), "all"],
        default="en",
        help="Language code (or 'all') to download verified Piper ONNX voice models for.",
    )
    args = parser.parse_args()

    settings = get_settings()
    models_dir = Path(settings.piper_models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)

    targets = sorted(LANGUAGE_CATALOG.keys()) if args.language == "all" else [args.language]
    for code in targets:
        voice_id = LANGUAGE_CATALOG[code].piper_voice_id
        onnx_path = models_dir / f"{voice_id}.onnx"
        if onnx_path.exists():
            print(f"[{code}] Piper voice '{voice_id}' already present at '{onnx_path}'.")
            continue
        print(f"[{code}] Downloading Piper voice '{voice_id}' into '{models_dir}'...")
        download_voice(voice_id, models_dir)
        print(f"[{code}] Downloaded '{voice_id}' successfully.")


if __name__ == "__main__":
    main()
