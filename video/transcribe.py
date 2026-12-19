"""Transcribe clips with word timestamps.

    video\\.venv\\Scripts\\python.exe video\\transcribe.py video\\raw\\clip1.mp4 ...
Writes <clip>.words.json next to each clip.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

FFMPEG = next((Path(__file__).resolve().parent.parent / ".venv/Lib/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))


def load_audio(path: str) -> np.ndarray:
    raw = subprocess.run([str(FFMPEG), "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


model = WhisperModel("small", device="cpu", compute_type="int8")
for path in sys.argv[1:]:
    segs, _ = model.transcribe(load_audio(path), language="en", word_timestamps=True)
    words, lines = [], []
    for s in segs:
        lines.append(f"[{s.start:6.2f}-{s.end:6.2f}] {s.text.strip()}")
        words += [{"w": w.word, "s": round(w.start, 2), "e": round(w.end, 2)} for w in s.words]
    Path(path).with_suffix(".words.json").write_text(json.dumps(words, indent=0), encoding="utf-8")
    print(f"== {path}")
    print("\n".join(lines))
