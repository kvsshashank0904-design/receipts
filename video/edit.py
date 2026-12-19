"""Assemble the final video: cold open -> face intro -> screen demo -> face ending -> end card.

    video\\.venv\\Scripts\\python.exe video\\edit.py
Needs: raw/clip1.mp4 (intro), raw/clip2.mp4 (ending) with their .words.json (transcribe.py),
work/screen_demo.mp4 + timeline.json + durations.json (record_demo.py, compose.py).
Writes work/final.mp4.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import compose

HERE = Path(__file__).resolve().parent
RAW, WORK = HERE / "raw", HERE / "work"
FFMPEG = str(compose.FFMPEG)
FONT = "Arial Black"
FPS = 30

# ---------------------------------------------------------------- face clips
# Regions of each take to keep (seconds); pauses inside are tightened automatically.
FACE = {
    "intro": {"src": "clip1", "regions": [(0.6, 23.75), (24.2, 35.33), (46.15, 47.85)]},
    "outro": {"src": "clip2", "regions": [(6.05, 18.4)]},
}
MAX_PAUSE, PAD = 0.45, 0.14
# Fix what the speech model misheard; captions show what was meant.
FIXES = [
    (r"\b1\s*\.42 crores\b", "₹4.2 crore"), (r"\b40 lakhs\b", "₹40 lakh"), (r"\bResupts\b", "Receipts"),
    (r"\brecipes\b", "receipts"), (r"\bNAI\b", "an AI"), (r"\bQuotes on\b", "Code's on"),
    (r"\bresults\b", "receipts"), (r"\bclaims everything a\b", "tracks everything a"),
    (r"\b12 %", "12%"), (r"\bthen\.", ""), (r"\bwhich claims\b", "which tracks"),
]
# How the voiceover is spoken vs how it should read on screen.
SPOKEN_TO_WRITTEN = [
    ("four point two crore A R R", "₹4.2 crore ARR"), ("thirty-five lakh", "₹35 lakh"),
    ("forty lakh M R R", "₹40 lakh MRR"), ("twelve percent", "12%"), ("twenty people", "20 people"),
    ("to fourteen", "to 14"), ("two crore", "₹2 crore"), ("twenty-four months", "24 months"),
    ("Not twenty-four", "Not 24"), ("three crore", "₹3 crore"), ("eighteen months", "18 months"),
    ("thirteen months", "13 months"), ("eighth of April", "8th of April"), ("third of March", "3rd of March"),
]
HIGHLIGHT = re.compile(r"(₹[\d.]+ (?:lakh|crore)|12%|AI|memory|receipts|Receipts|zero|GitHub|April|March)", re.I)

# ---------------------------------------------------------------- screen demo punch-ins
# (start, end, crop w:h:x:y) in screen_demo.mp4 time
PUNCH = [
    (44.0, 52.0, "1200:675:720:200"),    # revenue receipt
    (112.0, 120.5, "1200:675:720:200"),  # "Not raised again"
    (140.5, 148.5, "1440:810:440:150"),  # lie caught
]
COLD_OPEN = (45.0, "1200:675:720:200")  # still of the revenue card under the first line of the intro
COLD_OPEN_LEN = 2.6


def run(args: list[str]) -> None:
    r = subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])


def ass_time(t: float) -> str:
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_header(styles: str) -> str:
    return ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 0\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n" + styles +
            "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


STYLES = (
    f"Style: Cap,{FONT},66,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,5,2,2,80,80,150,1\n"
    f"Style: Demo,{FONT},50,&H00FFFFFF,&H00FFFFFF,&H00000000,&HA0000000,0,0,0,0,100,100,0,0,3,14,0,2,120,120,40,1\n"
    f"Style: Name,{FONT},64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,4,2,7,110,80,110,1\n"
    f"Style: Sub,Segoe UI,40,&H0027C7FA,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,1,0,1,3,1,7,114,80,192,1\n"
    f"Style: Big,{FONT},120,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,3,0,1,0,0,5,0,0,0,1\n"
    f"Style: Small,Segoe UI,44,&H00D0D0D0,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,0,0,5,0,0,0,1\n"
)


def styled(text: str) -> str:
    """Yellow for key words (ASS colour is &HBBGGRR)."""
    return HIGHLIGHT.sub(lambda m: "{\\c&H2BD4FF&}" + m.group(0) + "{\\c&HFFFFFF&}", text)


# ---------------------------------------------------------------- face part
def face_pieces(name: str) -> tuple[list[tuple[float, float]], list[dict]]:
    cfg = FACE[name]
    words = json.loads((RAW / f"{cfg['src']}.words.json").read_text(encoding="utf-8"))
    pieces = []
    for a, b in cfg["regions"]:
        inside = [w for w in words if w["s"] >= a - 0.05 and w["s"] < b]
        cur = a
        for w, nxt in zip(inside, inside[1:]):
            if nxt["s"] - w["e"] > MAX_PAUSE:
                pieces.append((cur, min(w["e"] + PAD, b)))
                cur = nxt["s"] - PAD
        pieces.append((cur, b))
    pieces = [(round(x, 3), round(y, 3)) for x, y in pieces if y - x > 0.25]
    return pieces, words


def to_new_time(t: float, pieces) -> float | None:
    out = 0.0
    for a, b in pieces:
        if a <= t <= b:
            return out + t - a
        out += b - a
    return None


def face_captions(pieces, words, extra: list[str]) -> str:
    kept = []
    for w in words:
        t = to_new_time(w["s"], pieces)
        if t is not None:
            kept.append({**w, "t": t, "te": to_new_time(min(w["e"], next((b for a, b in pieces if a <= w["s"] <= b))), pieces)})
    events, chunk = [], []

    def flush():
        if not chunk:
            return
        text = " ".join(x["w"].strip() for x in chunk)
        for pat, rep in FIXES:
            text = re.sub(pat, rep, text)
        text = re.sub(r"\s+", " ", text).strip(" ,")
        if text:
            events.append(f"Dialogue: 0,{ass_time(chunk[0]['t'])},{ass_time(chunk[-1]['te'] + 0.15)},Cap,,0,0,0,,"
                          + styled(text.upper()))
        chunk.clear()

    for w in kept:
        chunk.append(w)
        if len(chunk) >= 4 or re.search(r"[.,?!]$", w["w"].strip()):
            flush()
    flush()
    return ass_header(STYLES) + "\n".join(events + extra) + "\n"


def build_face(name: str, out: Path, cold_open: bool = False) -> float:
    pieces, words = face_pieces(name)
    total = sum(b - a for a, b in pieces)
    extra = []
    if name == "intro":
        t_name = to_new_time(24.36, pieces) or 0
        extra += [f"Dialogue: 1,{ass_time(t_name)},{ass_time(t_name + 3.6)},Name,,0,0,0,,{{\\fad(200,200)}}SHASHANK",
                  f"Dialogue: 1,{ass_time(t_name)},{ass_time(t_name + 3.6)},Sub,,0,0,0,,{{\\fad(200,200)}}BUILDER OF RECEIPTS"]
    ass = WORK / f"{name}.ass"
    ass.write_text(face_captions(pieces, words, extra), encoding="utf-8")

    src = str(RAW / f"{FACE[name]['src']}.mp4")
    parts, labels = [], []
    for i, (a, b) in enumerate(pieces):
        zoom = 1.0 if i % 2 == 0 else 1.12  # jump-cut punch-in on every other piece
        w, h = int(1024 / zoom) // 2 * 2, int(576 / zoom) // 2 * 2
        x, y = (1024 - w) // 2, int((576 - h) * 0.25)
        parts.append(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS,crop={w}:{h}:{x}:{y},scale=1920:1080:flags=lanczos,setsar=1,fps={FPS}[v{i}]")
        parts.append(f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st={b - a - 0.03:.3f}:d=0.03[a{i}]")
        labels.append(f"[v{i}][a{i}]")
    grade = ("eq=contrast=1.08:saturation=1.05:brightness=-0.02:gamma=0.97,"
             "colorbalance=rs=-0.02:bs=0.04:rh=0.05:bh=-0.04,vignette=PI/5,unsharp=5:5:0.6,"
             "crop=1920:960:0:0,pad=1920:1080:0:60:black")
    ass_path = str(ass).replace("\\", "/").replace(":", "\\:")
    graph = ";".join(parts) + f";{''.join(labels)}concat=n={len(pieces)}:v=1:a=1[cv][ca];" \
        f"[cv]{grade},ass='{ass_path}'[vg]"
    if cold_open:
        t0, crop = COLD_OPEN
        graph += (f";[1:v]trim={t0}:{t0 + 0.04},setpts=PTS-STARTPTS,crop={crop},scale=1920:1080:flags=lanczos,setsar=1,"
                  f"loop=loop={int(COLD_OPEN_LEN * FPS)}:size=1:start=0,fps={FPS},"
                  f"zoompan=z='1+0.0009*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps={FPS},setsar=1,"
                  f"trim=duration={COLD_OPEN_LEN},setpts=PTS-STARTPTS[co];"
                  f"[vg]trim=start={COLD_OPEN_LEN},setpts=PTS-STARTPTS[vrest];[co][vrest]concat=n=2:v=1:a=0[vout]")
    else:
        graph += ";[vg]null[vout]"
    graph += ";[ca]highpass=f=80,afftdn=nf=-25,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000[aout]"
    inputs = ["-i", src] + (["-i", str(WORK / "screen_demo.mp4")] if cold_open else [])
    run([*inputs, "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]", "-ac", "2",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS), "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", str(out)])
    return total


# ---------------------------------------------------------------- screen demo part
def demo_captions() -> str:
    tl = json.loads((WORK / "timeline.json").read_text(encoding="utf-8"))
    dur = json.loads((WORK / "durations.json").read_text(encoding="utf-8"))
    keep = compose.keep_intervals(tl["start"], tl["stop"], tl["lines"], dur)
    texts = {s["id"]: s["text"] for s in json.loads((HERE / "narration.json").read_text(encoding="utf-8"))["segments"]}
    events = []
    for seg, t in tl["lines"].items():
        start, length = compose.remap(t, keep), dur[seg]
        text = texts[seg]
        for spoken, written in SPOKEN_TO_WRITTEN:
            text = text.replace(spoken, written)
        words = text.split()
        chunks = [" ".join(words[i:i + 6]) for i in range(0, len(words), 6)]
        total_chars = sum(len(c) for c in chunks)
        cur = start
        for c in chunks:
            d = length * len(c) / total_chars
            events.append(f"Dialogue: 0,{ass_time(cur)},{ass_time(cur + d)},Demo,,0,0,0,,{styled(c)}")
            cur += d
    return ass_header(STYLES) + "\n".join(events) + "\n"


def build_demo(out: Path) -> None:
    ass = WORK / "demo.ass"
    ass.write_text(demo_captions(), encoding="utf-8")
    ass_path = str(ass).replace("\\", "/").replace(":", "\\:")
    # Split into normal / punch-in sections and stitch back together.
    edges, t = [], 0.0
    for a, b, crop in PUNCH:
        edges += [(t, a, None), (a, b, crop)]
        t = b
    edges.append((t, None, None))
    parts, labels = [], []
    for i, (a, b, crop) in enumerate(edges):
        trim = f"trim=start={a}" + (f":end={b}" if b else "")
        zoom = f",crop={crop},scale=1920:1080:flags=lanczos,setsar=1" if crop else ""
        parts.append(f"[0:v]{trim},setpts=PTS-STARTPTS{zoom}[d{i}]")
        labels.append(f"[d{i}]")
    graph = ";".join(parts) + f";{''.join(labels)}concat=n={len(edges)}:v=1:a=0,ass='{ass_path}'[vout];" \
        "[0:a]loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000[aout]"
    run(["-i", str(WORK / "screen_demo.mp4"), "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
         "-ac", "2", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS), "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", str(out)])


# ---------------------------------------------------------------- end card
def build_endcard(out: Path, seconds: float = 4.0) -> None:
    ass = WORK / "end.ass"
    ass.write_text(ass_header(STYLES) + "\n".join([
        f"Dialogue: 0,0:00:00.00,{ass_time(seconds)},Big,,0,0,0,,{{\\fad(300,0)\\pos(960,450)}}RECEIPTS",
        f"Dialogue: 0,0:00:00.40,{ass_time(seconds)},Small,,0,0,0,,{{\\fad(300,0)\\pos(960,580)}}"
        "Memory by Hindsight  ·  Agents on Band",
        f"Dialogue: 0,0:00:00.80,{ass_time(seconds)},Small,,0,0,0,,{{\\fad(300,0)\\pos(960,650)\\c&H2BD4FF&}}"
        "Code on GitHub  —  link in the description",
    ]) + "\n", encoding="utf-8")
    ass_path = str(ass).replace("\\", "/").replace(":", "\\:")
    run(["-f", "lavfi", "-i", f"color=c=0x0d0d0f:s=1920x1080:r={FPS}:d={seconds}",
         "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", str(seconds),
         "-vf", f"ass='{ass_path}',fade=t=out:st={seconds - 0.6}:d=0.6", "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(out)])


def main() -> None:
    parts = [WORK / "p1_intro.mp4", WORK / "p2_demo.mp4", WORK / "p3_outro.mp4", WORK / "p4_end.mp4"]
    print("intro:", round(build_face("intro", parts[0], cold_open=True), 1), "s")
    build_demo(parts[1])
    print("demo: done")
    print("outro:", round(build_face("outro", parts[2]), 1), "s")
    build_endcard(parts[3])
    lst = WORK / "parts.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    run(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(WORK / "final.mp4")])
    print("wrote", WORK / "final.mp4")


if __name__ == "__main__":
    main()
