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
        choices=sorted(LANGUAGE_CATALOG.keys()),
        default="en",
        help="Language code to download the default verified Piper ONNX model for.",
    )
    args = parser.parse_args()

    settings = get_settings()
    models_dir = Path(settings.piper_models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    voice_id = LANGUAGE_CATALOG[args.language].piper_voice_id
    print(f"Downloading Piper voice '{voice_id}' into '{models_dir}'...")
    download_voice(voice_id, models_dir)
    print(f"Downloaded '{voice_id}' successfully.")


if __name__ == "__main__":
    main()
