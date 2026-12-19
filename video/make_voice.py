"""Generate the voiceover lines with edge-tts and measure their lengths.

    video\\.venv\\Scripts\\python.exe video\\make_voice.py
Writes video/work/vo/<id>.mp3 and video/work/durations.json.
"""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path

import edge_tts

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
FFMPEG = next((HERE.parent / ".venv/Lib/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))


def duration(path: Path) -> float:
    out = subprocess.run([str(FFMPEG), "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


async def main() -> None:
    cfg = json.loads((HERE / "narration.json").read_text(encoding="utf-8"))
    (WORK / "vo").mkdir(parents=True, exist_ok=True)
    durations = {}
    for seg in cfg["segments"]:
        out = WORK / "vo" / f"{seg['id']}.mp3"
        await edge_tts.Communicate(seg["text"], cfg["voice"], rate=cfg["rate"]).save(str(out))
        durations[seg["id"]] = round(duration(out), 2)
        print(f"{seg['id']}: {durations[seg['id']]:.1f}s")
    (WORK / "durations.json").write_text(json.dumps(durations, indent=1), encoding="utf-8")
    print(f"total voice: {sum(durations.values()):.0f}s")


if __name__ == "__main__":
    asyncio.run(main())
