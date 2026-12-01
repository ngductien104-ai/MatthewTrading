"""Bản tin sáng Xsigma (HTML) -> FACTS.md + vnindex.json cho video bản tin.

    cd agent
    ../.venv/Scripts/python.exe -m src.brief_video.extract <ban-tin.html> [<workdir>]

workdir mặc định: ../_brief_video/<yyyy-mm-dd>/ (ngày lấy từ tên file). Ghi:
  FACTS.md      toàn bộ chữ hiển thị của bản tin (nguồn duy nhất cho số trên video; qa.py đối chiếu)
  vnindex.json  [{"d":"07/09","c":1821.64}, ...] chuỗi VN-Index trong biểu đồ của bản tin
và tạo <workdir>/h/ (bản ngang) + <workdir>/v/ (bản dọc) — mỗi thư mục một storyboard.json;
render/qa đọc FACTS.md + vnindex.json ở thư mục cha.
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]


def visible_text(raw: str) -> list[str]:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", raw, flags=re.S)
    t = re.sub(r"<title>.*?</title>", "", t, flags=re.S)  # tooltip biểu đồ: lấy riêng ở series()
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    return [ln.strip() for ln in t.splitlines() if ln.strip()]


def series(raw: str) -> list[dict]:
    out = []
    for d, v in re.findall(r"<title>(\d{2}/\d{2}) · ([\d.,]+) điểm</title>", raw):
        out.append({"d": d, "c": float(v.replace(".", "").replace(",", "."))})
    return out


def run(src: pathlib.Path, wd: pathlib.Path | None):
    raw = src.read_text(encoding="utf-8")
    if wd is None:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", src.name)
        wd = ROOT / "_brief_video" / (m.group(1) if m else "latest")
    wd.mkdir(parents=True, exist_ok=True)
    lines = visible_text(raw)
    ser = series(raw)
    facts = [f"# FACTS — {src.name}", "", "Nguồn: bản tin sáng Xsigma (nguyên văn chữ hiển thị). "
             "Số trên video PHẢI có ở đây; số tự tính ghi ở mục cuối kèm công thức.", "", "## Nguyên văn", ""]
    facts += lines
    facts += ["", "## Chuỗi VN-Index (biểu đồ bản tin)", ""] + [f"{p['d']} {p['c']}" for p in ser]
    facts += ["", "## Số tự tính (ghi công thức)", ""]
    (wd / "FACTS.md").write_text("\n".join(facts) + "\n", encoding="utf-8")
    (wd / "vnindex.json").write_text(json.dumps(ser), encoding="utf-8")
    shutil.copy2(src, wd / "ban_tin.html")
    for sub in ("h", "v"):
        (wd / sub).mkdir(exist_ok=True)
    print(f"{wd}  ·  {len(lines)} dòng chữ  ·  {len(ser)} phiên VN-Index")


if __name__ == "__main__":
    run(pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None)
