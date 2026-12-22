"""Sandbox entrypoint: hand the bind receipt to the grader, nothing else.

The live bot runs outside the sandbox (bot.py) because the grading
environment has no network and no secrets. This file only copies
PREDICTED.json from the repository root into MAKEFUN_OUTPUT_DIR,
byte for byte, so two grader runs see identical output.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    here = Path(__file__).resolve().parent
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR") or here)
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    source = bot_dir / "PREDICTED.json"
    if not source.is_file():
        print(f"PREDICTED.json missing beside the entrypoint: {source}",
              file=sys.stderr)
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output_dir / "PREDICTED.json")
    print("PREDICTED.json copied to the output directory")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
