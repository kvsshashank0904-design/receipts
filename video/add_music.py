"""Lay background music under the finished video, ducked under the voice.

    video\\.venv\\Scripts\\python.exe video\\add_music.py
Reads work/final.mp4 and raw/music.mp3 ("Digital Ghosts" - Unicorn Heads, YouTube Audio Library).
Writes Receipts_final_music.mp4. The video stream is copied untouched.
"""

import re
import subprocess
from pathlib import Path

import compose

HERE = Path(__file__).resolve().parent
SRC, MUSIC, OUT = HERE / "work/final.mp4", HERE / "raw/music.mp3", HERE / "Receipts_final_music.mp4"
BED = 0.35          # music level with nobody talking
FADE_IN, FADE_OUT = 1.5, 3.5


def duration(path: Path) -> float:
    out = subprocess.run([str(compose.FFMPEG), "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def main() -> None:
    total = duration(SRC)
    graph = (
        f"[1:a]atrim=0:{total:.2f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
        f"volume={BED},afade=t=in:d={FADE_IN},afade=t=out:st={total - FADE_OUT:.2f}:d={FADE_OUT}[m];"
        "[0:a]aresample=48000,asplit=2[voice][key];"
        # duck the music whenever the voice is present
        "[m][key]sidechaincompress=threshold=0.06:ratio=3:attack=20:release=500:makeup=1[ducked];"
        "[voice][ducked]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[aout]"
    )
    cmd = [str(compose.FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-i", str(SRC), "-i", str(MUSIC),
           "-filter_complex", graph, "-map", "0:v", "-map", "[aout]", "-c:v", "copy",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(OUT)]
    subprocess.run(cmd, check=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
