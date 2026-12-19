"""Combine the screen recording with the voiceover into one 1080p MP4, cutting long waits.

    video\\.venv\\Scripts\\python.exe video\\compose.py
Reads video/work/screen.webm, timeline.json, durations.json, vo/*.mp3.
Writes video/work/screen_demo.mp4.

Long silent gaps (the app waiting on Hindsight / the LLM) are shortened: we keep the first
KEEP_HEAD seconds and the last KEEP_TAIL seconds of each gap, so viewers still see the click
and the result appearing, and drop the spinner in between.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
FFMPEG = next((HERE.parent / ".venv/Lib/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))
GAP = 0.6
MAX_GAP, KEEP_HEAD, KEEP_TAIL = 4.0, 1.2, 2.5


def keep_intervals(start: float, stop: float, lines: dict[str, float], dur: dict[str, float]):
    order = sorted(lines.items(), key=lambda kv: kv[1])
    keep, cursor = [], start
    for seg, t in order:
        if t - cursor > MAX_GAP:
            keep += [(cursor, cursor + KEEP_HEAD), (t - KEEP_TAIL, t)]
        else:
            keep.append((cursor, t))
        cursor = t + dur[seg] + GAP
        keep.append((t, min(cursor, stop)))
    keep.append((cursor, stop))
    merged = []
    for a, b in sorted((a, b) for a, b in keep if b > a):
        if merged and a <= merged[-1][1] + 0.01:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def remap(t: float, keep) -> float:
    """Where original time t lands in the cut video."""
    out = 0.0
    for a, b in keep:
        if t >= b:
            out += b - a
        elif t >= a:
            return out + (t - a)
    return out


def main() -> None:
    tl = json.loads((WORK / "timeline.json").read_text(encoding="utf-8"))
    dur = json.loads((WORK / "durations.json").read_text(encoding="utf-8"))
    keep = keep_intervals(tl["start"], tl["stop"], tl["lines"], dur)
    sel = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in keep)

    inputs = ["-i", str(WORK / "screen.webm")]
    filters = [f"[0:v]fps=30,select='{sel}',setpts=N/30/TB,scale=1920:1080:flags=lanczos,format=yuv420p[vout]"]
    labels = []
    for i, (seg, t) in enumerate(tl["lines"].items(), start=1):
        inputs += ["-i", str(WORK / "vo" / f"{seg}.mp3")]
        delay = int(remap(t, keep) * 1000)
        filters.append(f"[{i}:a]adelay={delay}|{delay},volume=1.6[a{i}]")
        labels.append(f"[a{i}]")
    filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[aout]")
    total = sum(b - a for a, b in keep)
    cmd = [str(FFMPEG), "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.2f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "30",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(WORK / "screen_demo.mp4")]
    subprocess.run(cmd, check=True, capture_output=True)
    print(f"wrote {WORK / 'screen_demo.mp4'} ({total:.0f}s, cut from {tl['stop'] - tl['start']:.0f}s)")


if __name__ == "__main__":
    main()
