"""Dựng khung thử / MP4 / ảnh bìa cho video bản tin sáng (khổ ngang h hoặc dọc v).

    cd agent
    ../.venv/Scripts/python.exe -m src.brief_video.render <workdir> test [giây,giây]   # contact sheet
    ../.venv/Scripts/python.exe -m src.brief_video.render <workdir> video [ten.mp4]
    ../.venv/Scripts/python.exe -m src.brief_video.render <workdir> thumbnail

<workdir> = _brief_video/<ngày>/h hoặc /v, chứa storyboard.json ("format":"h"|"v") + timing.json
(từ src.stock_video.tts). vnindex.json đọc ở workdir hoặc thư mục cha. Bản đồ: data/atlas/world_110m.json
(Natural Earth 110m, public domain). Logo: brand/logo_light.(svg|png) nếu có (logo chính thức bản nền sáng),
không thì brand/xsigma_paper.svg (logo chữ màu mực).
"""
from __future__ import annotations

import base64
import json
import pathlib
import subprocess
import sys

from playwright.sync_api import sync_playwright

from src.stock_video.render import _logo

HERE = pathlib.Path(__file__).resolve().parent
WORLD = HERE.parents[1] / "data" / "atlas" / "world_110m.json"
FPS = 30


def _find(workdir: pathlib.Path, name: str) -> pathlib.Path | None:
    for p in (workdir / name, workdir.parent / name):
        if p.exists():
            return p
    return None


def logo(workdir: pathlib.Path) -> str:
    """Nền giấy sáng: ưu tiên logo chính thức bản nền sáng (brand/logo_light.*), rồi logo chữ mực."""
    for p in [HERE / "brand/logo_light.svg", HERE / "brand/logo_light.png", HERE / "brand/xsigma_paper.svg"]:
        if p.exists():
            return _logo_file(p)
    return _logo(workdir.parent)


def _logo_file(p: pathlib.Path) -> str:
    mime = "image/svg+xml" if p.suffix == ".svg" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def size(sb: dict) -> tuple[int, int]:
    return (1080, 1920) if sb.get("format") == "v" else (1920, 1080)


def build_html(workdir: pathlib.Path, sb: dict | None = None, tm: dict | None = None) -> pathlib.Path:
    sb = sb or json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    tm = tm or json.loads((workdir / "timing.json").read_text(encoding="utf-8"))
    if len(tm["scenes"]) != len(sb["scenes"]):
        raise SystemExit("timing.json lệch số cảnh với storyboard.json — chạy lại tts trước.")
    ser = _find(workdir, "vnindex.json")
    used = {sc["type"] for sc in sb["scenes"]}
    data = {"sb": sb, "tm": tm, "fmt": sb.get("format", "h"), "logo": logo(workdir),
            "series": json.loads(ser.read_text()) if ser else [],
            "world": json.loads(WORLD.read_text(encoding="utf-8")) if "map" in used else {}}
    html = (HERE / "engine.html").read_text(encoding="utf-8").replace(
        "__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out = workdir / "_built.html"
    out.write_text(html, encoding="utf-8")
    return out


def _sheet(files, out, w, h, cols):
    n, rows = len(files), -(-len(files) // cols)
    args = sum((["-i", str(f)] for f in files), [])
    lay = "|".join(f"{w * (i % cols)}_{h * (i // cols)}" for i in range(cols * rows))
    flt = "".join(f"[{i}:v]scale={w}:{h}[v{i}];" for i in range(n))
    flt += "".join(f"color=c=black:s={w}x{h}:d=1[e{i}];" for i in range(cols * rows - n))
    flt += "".join(f"[v{i}]" for i in range(n)) + "".join(f"[e{i}]" for i in range(cols * rows - n))
    flt += f"xstack=inputs={cols * rows}:layout={lay}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", flt, "-frames:v", "1", str(out)],
                   check=True)


def _page(p, built, vw, vh):
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": vw, "height": vh})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(built.as_uri())
    pg.wait_for_timeout(800)
    if errs:
        raise SystemExit("Lỗi JS: " + "; ".join(errs))
    return b, pg


def thumbnails(workdir: pathlib.Path):
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    specs = sb.get("thumbnail") or []
    specs = specs if isinstance(specs, list) else [specs]
    if not specs:
        raise SystemExit('storyboard.json thiếu khoá "thumbnail"')
    fake = {**sb, "scenes": [{**t, "type": "thumb"} for t in specs]}
    tm = {"scenes": [[f"t{k}", k * 10, 10] for k in range(len(specs))], "subs": [], "duration": len(specs) * 10}
    vw, vh = size(sb)
    with sync_playwright() as p:
        b, pg = _page(p, build_html(workdir, fake, tm), vw, vh)
        for k in range(len(specs)):
            pg.evaluate(f"window.__render({k * 10 + 9})")
            png = workdir / f"thumb_{k + 1}.png"
            pg.screenshot(path=str(png))
            jpg = png.with_suffix(".jpg")
            scale = "1280:720" if vw > vh else "1080:1920"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(png), "-vf", f"scale={scale}",
                            "-q:v", "2", str(jpg)], check=True)
            print(jpg)
        b.close()


def run(workdir: pathlib.Path, mode: str, arg: str | None):
    if mode == "thumbnail":
        return thumbnails(workdir)
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    vw, vh = size(sb)
    built = build_html(workdir, sb)
    tm = json.loads((workdir / "timing.json").read_text(encoding="utf-8"))
    with sync_playwright() as p:
        b, pg = _page(p, built, vw, vh)
        if mode == "test":
            times = [float(x) for x in arg.split(",")] if arg else [a + min(d * .75, d - .5) for _, a, d in tm["scenes"]]
            tdir = workdir / "_test"
            tdir.mkdir(exist_ok=True)
            for f in tdir.glob("*.jpg"):
                f.unlink()
            files = []
            for k, t in enumerate(times):
                pg.evaluate(f"window.__render({t})")
                f = tdir / f"{k:02d}_{t:07.2f}.jpg"
                pg.screenshot(path=str(f), type="jpeg", quality=82)
                files.append(f)
            w, h, cols = (480, 270, 4) if vw > vh else (270, 480, 6)
            _sheet(files, workdir / "_contact_sheet.jpg", w, h, cols)
            print("contact sheet ->", workdir / "_contact_sheet.jpg", f"({len(files)} khung)")
        else:
            out = workdir / (arg or "video.mp4")
            n = int(tm["duration"] * FPS)
            audio = workdir / "mix_track.m4a"  # giọng + nhạc nền (src.brief_video.music)
            if not audio.exists():
                audio = workdir / "voice_track.m4a"
            print("audio:", audio.name if audio.exists() else "KHÔNG CÓ")
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg",
                   "-i", "-"]
            if audio.exists():
                cmd += ["-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:a", "copy", "-shortest"]
            cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
                    "-movflags", "+faststart", str(out)]
            ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            for i in range(n):
                pg.evaluate(f"window.__render({i / FPS})")
                ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
                if i % 900 == 0:
                    print(f"{i}/{n}", flush=True)
            ff.stdin.close()
            ff.wait()
            print("done", ff.returncode, out)
        b.close()


if __name__ == "__main__":
    wd = pathlib.Path(sys.argv[1]).resolve()
    run(wd, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
