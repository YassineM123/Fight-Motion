"""Render the requested project and show a local completion notice."""

import ctypes
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROJECT = "fm_test_5punch"
OUT = ROOT / "projects" / PROJECT / "output"
VIDEO = OUT / f"{PROJECT}_9x16_quality.mp4"
LOG = OUT / "character_rerender.log"
STATUS = OUT / "character_rerender_status.json"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    started = datetime.now().astimezone()
    previous_mtime = VIDEO.stat().st_mtime_ns if VIDEO.exists() else 0
    with LOG.open("w", encoding="utf-8") as log:
        result = subprocess.run(
            [sys.executable, "-u", str(ROOT / "fm.py"), "render", PROJECT, "--force"],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        )
    fresh_video = VIDEO.exists() and VIDEO.stat().st_mtime_ns > previous_mtime
    success = result.returncode == 0 and fresh_video
    STATUS.write_text(
        json.dumps(
            {
                "started": started.isoformat(),
                "finished": datetime.now().astimezone().isoformat(),
                "return_code": result.returncode,
                "success": success,
                "video": str(VIDEO) if fresh_video else None,
                "log": str(LOG),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    title = "FightMotion render complete" if success else "FightMotion render failed"
    message = str(VIDEO) if success else f"Check render log: {LOG}"
    ctypes.windll.user32.MessageBoxW(0, message, title, 0x40 if success else 0x10)


if __name__ == "__main__":
    main()
