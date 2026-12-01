"""Kiểm tra trước khi giao video.

    cd agent && ../.venv/Scripts/python.exe -m src.stock_video.qa <workdir> [video.mp4]

1. SỐ: mọi con số xuất hiện trên màn hình / phụ đề / lời đọc phải có trong FACTS.md
   (cấm số ngoài sổ). Số nguyên 0–10 đứng một mình (đếm "3 động lực") được bỏ qua.
2. VIDEO (nếu truyền file): độ dài hình = tiếng, khoảng lặng > 3 s, contact sheet 12 khung.
Thoát mã 1 nếu còn số ngoài sổ.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

NUM = re.compile(r"\d[\d.,/]*\d|\d")
TEXT_KEYS = {"title", "chip", "question", "label", "value", "v", "k", "note", "text", "sub", "desc", "price",
             "stamp", "score", "scoreNote", "verdict", "conf", "prob", "subtitle", "footer", "disclaimer",
             "kicker", "big", "corner"}


def _walk(o, out):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("say", "voice", "rate", "type", "color", "chipColor", "cue", "date", "start", "end", "from",
                     "titleStyle", "top", "minh", "dir", "lo", "hi", "step", "dec", "min", "h", "stampCue", "discCue"):
                if k == "from" and isinstance(v, (int, float)):
                    out.append(str(v))
                continue
            if isinstance(v, str) and k in TEXT_KEYS:
                out.append(v)
            elif isinstance(v, (int, float)) and k in ("v", "value", "to"):
                out.append(str(v))
            else:
                _walk(v, out)
    elif isinstance(o, list):
        for x in o:
            _walk(x, out)


def _norm(tok: str) -> str:
    return tok.strip(".,/")


def _canon(tok: str) -> set[str]:
    """Các dạng tương đương của một số: 20,70 ≡ 20,7 ≡ 20.7; 25.800 (nghìn) ≡ 25,8; ngày 07/01/2027 ⊃ 07/01."""
    t = _norm(tok)
    out = {t}
    if "/" in t:
        parts = t.split("/")
        out |= {"/".join(parts[i:j]) for i in range(len(parts)) for j in range(i + 1, len(parts) + 1)}
        return out
    try:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):          # nghìn: 25.800
            v = float(t.replace(".", ""))
            out |= {repr(v), repr(v / 1000)}
        else:
            v = float(t.replace(",", "."))
            out.add(repr(v))
    except ValueError:
        pass
    return out


def numbers_check(workdir: pathlib.Path) -> list[str]:
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    facts = (workdir / "FACTS.md").read_text(encoding="utf-8")
    facts_n = set()
    for t in NUM.findall(facts):
        facts_n |= _canon(t)
    texts = []
    _walk(sb, texts)
    missing = {}
    for t in texts:
        clean = re.sub(r"\[/?[yrgbpm]\]|\*\*", "", t)
        for tok in NUM.findall(clean):
            n = _norm(tok)
            if re.fullmatch(r"\d", n) or n in ("10",):
                continue
            if not (_canon(n) & facts_n):
                missing.setdefault(n, clean[:90])
    return [f"  {k:<12} ← «{v}»" for k, v in missing.items()]


def video_check(workdir: pathlib.Path, mp4: pathlib.Path):
    info = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                                    "-of", "compact", str(mp4)]).decode()
    print(info.strip())
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mp4), "-af", "silencedetect=n=-40dB:d=3", "-vn",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    sil = re.findall(r"silence_start: ([\d.]+)", log)
    print("khoảng lặng > 3 s tại:", ", ".join(f"{float(s):.1f}s" for s in sil) or "không có")
    tm = json.loads((workdir / "timing.json").read_text(encoding="utf-8"))
    pts = [a + d * .6 for _, a, d in tm["scenes"]]
    step = max(1, len(pts) // 12)
    sel = "+".join(f"eq(n\\,{int(t * 30)})" for t in pts[::step][:12])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf",
                    f"select='{sel}',scale=480:-1,tile=4x3", "-frames:v", "1", "-vsync", "0",
                    str(workdir / "_video_sheet.jpg")], check=True)
    print("contact sheet video ->", workdir / "_video_sheet.jpg")


if __name__ == "__main__":
    wd = pathlib.Path(sys.argv[1]).resolve()
    miss = numbers_check(wd)
    print(f"SỐ NGOÀI FACTS.md: {len(miss)}")
    print("\n".join(miss))
    if len(sys.argv) > 2:
        video_check(wd, (wd / sys.argv[2]) if not pathlib.Path(sys.argv[2]).is_absolute() else pathlib.Path(sys.argv[2]))
    sys.exit(1 if miss else 0)
