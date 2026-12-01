"""Dựng khung thử / xuất MP4 từ storyboard + timing.

    cd agent
    ../.venv/Scripts/python.exe -m src.stock_video.render <workdir> test          # 1 khung giữa mỗi cảnh -> contact sheet
    ../.venv/Scripts/python.exe -m src.stock_video.render <workdir> test 12,48.5   # khung tại các giây chỉ định
    ../.venv/Scripts/python.exe -m src.stock_video.render <workdir> video [ten.mp4]
    ../.venv/Scripts/python.exe -m src.stock_video.render <workdir> thumbnail      # ảnh bìa YouTube từ storyboard["thumbnail"]
    ../.venv/Scripts/python.exe -m src.stock_video.render <workdir> vtest          # như test, khung dọc 9:16
    ../.venv/Scripts/python.exe -m src.stock_video.render <workdir> vertical [ten.mp4]  # bản TikTok 1080x1920, đủ nội dung
Bản dọc: khung 16:9 thu 0,5625 ở giữa, trên là logo + tên cảnh, dưới là phụ đề chữ lớn (né vùng nút TikTok).

Logo: <workdir>/logo.(svg|png) nếu có, không thì brand/logo.(svg|png), cuối cùng brand/xsigma.svg.
Video chạy nền ~1,3 phút render cho mỗi phút phim (1080p30) — gọi bằng run_in_background.
"""
from __future__ import annotations

import base64
import json
import pathlib
import subprocess
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
FPS = 30

# Bản dọc 9:16: chèn lên chính engine.html, không sửa engine.
V_CSS = """
html,body{width:1080px!important;height:1920px!important;background:#0e1626}
#stage{position:absolute;left:0;top:470px;transform:scale(.5625);transform-origin:0 0}
#stage .sub,#stage .bug,#stage .chip{display:none!important}
#vhead{position:absolute;left:60px;right:60px;top:150px}
#vhead .top{display:flex;align-items:center;gap:20px;font-weight:800;font-size:30px;letter-spacing:2px}
#vhead img{height:64px}
#vchip{margin-top:44px;font-family:"Segoe UI Black","Segoe UI";font-weight:900;font-size:50px;line-height:1.12;text-transform:uppercase}
#vbar{position:absolute;left:0;top:1086px;height:8px;background:#ffc83d}
#vsub{position:absolute;left:60px;right:150px;top:1140px;font-size:54px;font-weight:700;line-height:1.3;text-align:left}
"""
V_JS = """
(()=>{const st=document.getElementById('stage');
 const h=document.createElement('div');h.id='vhead';
 h.innerHTML=`<div class="top"><img src="${D.logo}"><span>${mk(SB.bug||('PHÂN TÍCH '+SB.ticker+' · '+SB.date))}</span></div><div id="vchip"></div>`;
 document.body.appendChild(h);
 const bar=document.createElement('div');bar.id='vbar';document.body.appendChild(bar);
 const vs=document.createElement('div');vs.id='vsub';document.body.appendChild(vs);
 const chip=document.getElementById('vchip');const COL={r:'#ef4a3c',g:'#2fcf8a',b:'#4aa3ff',p:'#b48cff'};
 const base=window.__render;
 window.__render=t=>{base(t);
  let k=0;TM.scenes.forEach((s,i)=>{if(t>=s[1])k=i;});const sc=SB.scenes[k]||{};
  chip.textContent=sc.chip||(sc.type==='outro'?'Xsigma':'Phân tích cổ phiếu');chip.style.color=COL[sc.chipColor]||'#ffc83d';
  const s=SUBS.find(x=>t>=x[0]&&t<x[2]);vs.innerHTML=s?mk(s[1]):'';
  bar.style.width=(1080*Math.min(1,t/DURATION))+'px';};
})();
"""


def _logo(workdir: pathlib.Path) -> str:
    for p in [workdir / "logo.svg", workdir / "logo.png", HERE / "brand/logo.svg", HERE / "brand/logo.png",
              HERE / "brand/xsigma.svg"]:
        if p.exists():
            mime = "image/svg+xml" if p.suffix == ".svg" else "image/png"
            return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    raise SystemExit("Thiếu logo")


def build_html(workdir: pathlib.Path, sb: dict | None = None, tm: dict | None = None) -> pathlib.Path:
    sb = sb or json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    tm = tm or json.loads((workdir / "timing.json").read_text(encoding="utf-8"))
    if len(tm["scenes"]) != len(sb["scenes"]):
        raise SystemExit("timing.json lệch số cảnh với storyboard.json — chạy lại tts trước.")
    wk = workdir / "weekly.json"
    data = {"sb": sb, "tm": tm, "weekly": json.loads(wk.read_text()) if wk.exists() else [], "logo": _logo(workdir)}
    html = (HERE / "engine.html").read_text(encoding="utf-8").replace(
        "__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out = workdir / "_built.html"
    out.write_text(html, encoding="utf-8")
    return out


def _sheet(files, out, cols=4, w=480, h=270):
    n = len(files)
    rows = -(-n // cols)
    args = sum((["-i", str(f)] for f in files), [])
    # khung trống cho ô thiếu
    pad = cols * rows - n
    lay = "|".join(f"{w * (i % cols)}_{h * (i // cols)}" for i in range(cols * rows))
    flt = "".join(f"[{i}:v]scale={w}:{h}[v{i}];" for i in range(n))
    flt += "".join(f"color=c=black:s={w}x{h}:d=1[e{i}];" for i in range(pad))
    flt += "".join(f"[v{i}]" for i in range(n)) + "".join(f"[e{i}]" for i in range(pad))
    flt += f"xstack=inputs={cols * rows}:layout={lay}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", flt, "-frames:v", "1", str(out)],
                   check=True)


def thumbnails(workdir: pathlib.Path):
    """Ảnh bìa: mỗi phần tử của storyboard["thumbnail"] (object hoặc list) -> thumb_<k>.png (1920x1080)
    + thumb_<k>.jpg (1280x720, < 2 MB cho YouTube) + _thumb_check.jpg (ảnh thu nhỏ 120/246 px để thử độ đọc)."""
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    specs = sb.get("thumbnail")
    if not specs:
        raise SystemExit('storyboard.json thiếu khoá "thumbnail" — xem SCENES.md')
    specs = specs if isinstance(specs, list) else [specs]
    fake = {**sb, "scenes": [{**t, "type": "thumb"} for t in specs]}
    tm = {"scenes": [[f"t{k}", k * 10, 10] for k in range(len(specs))], "subs": [], "duration": len(specs) * 10}
    built = build_html(workdir, fake, tm)
    outs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(built.as_uri())
        pg.wait_for_timeout(800)
        if errs:
            raise SystemExit("Lỗi JS: " + "; ".join(errs))
        for k in range(len(specs)):
            pg.evaluate(f"window.__render({k * 10 + 5})")
            png = workdir / f"thumb_{k + 1}.png"
            pg.screenshot(path=str(png))
            jpg = png.with_suffix(".jpg")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(png), "-vf", "scale=1280:720",
                            "-q:v", "2", str(jpg)], check=True)
            outs.append(jpg)
            print(f"{jpg}  ({jpg.stat().st_size / 1e6:.2f} MB)")
        b.close()
    # thử độ đọc: mỗi ảnh ở 246 px (lưới gợi ý YouTube) và 120 px (cột bên/điện thoại)
    args = sum((["-i", str(f)] for f in outs), [])
    n = len(outs)
    flt = "".join(f"[{i}:v]split[a{i}][b{i}];[a{i}]scale=246:-1[l{i}];[b{i}]scale=120:-1,pad=246:139:0:0:black[s{i}];"
                  for i in range(n))
    flt += "".join(f"[l{i}][s{i}]" for i in range(n)) + f"vstack=inputs={2 * n}"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", flt, "-frames:v", "1",
                    str(workdir / "_thumb_check.jpg")], check=True)
    print("thử độ đọc ->", workdir / "_thumb_check.jpg")


def run(workdir: pathlib.Path, mode: str, arg: str | None):
    if mode == "thumbnail":
        return thumbnails(workdir)
    built = build_html(workdir)
    tm = json.loads((workdir / "timing.json").read_text(encoding="utf-8"))
    vert = mode in ("vtest", "vertical")
    if vert:
        mode = {"vtest": "test", "vertical": "video"}[mode]
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920} if vert else {"width": 1920, "height": 1080})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(built.as_uri())
        if vert:
            pg.add_style_tag(content=V_CSS)
            pg.add_script_tag(content=V_JS)
        pg.wait_for_timeout(800)
        if errs:
            raise SystemExit("Lỗi JS: " + "; ".join(errs))
        if mode == "test":
            times = [float(x) for x in arg.split(",")] if arg else [a + min(d * .7, d - .5) for _, a, d in tm["scenes"]]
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
            sheet = workdir / ("_contact_sheet_v.jpg" if vert else "_contact_sheet.jpg")
            _sheet(files, sheet, *((7, 270, 480) if vert else (4,)))
            print("contact sheet ->", sheet, f"({len(files)} khung)")
        else:
            out = workdir / (arg or "video.mp4")
            n = int(tm["duration"] * FPS)
            audio = workdir / "voice_track.m4a"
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
