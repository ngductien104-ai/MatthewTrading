"""Kiểm số video bản tin: mọi số trên màn hình/phụ đề phải có trong FACTS.md (nguyên văn bản tin).

    cd agent && ../.venv/Scripts/python.exe -m src.brief_video.qa <workdir> [video.mp4]
Thoát mã 1 nếu còn số ngoài sổ. Kiểm video: dùng lại src.stock_video.qa.video_check.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

from src.stock_video import qa as base
from src.brief_video.render import _find

base.TEXT_KEYS |= {"tag", "d", "t", "flag", "total", "lastLabel", "cta", "small", "kicker"}
_canon0 = base._canon


def _canon(tok: str) -> set[str]:
    """Thêm dạng nghìn có phần thập phân: 1.652,64 ≡ 1652,64 ≡ 1652.64."""
    out = _canon0(tok)
    t = base._norm(tok)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", t):
        out.add(repr(float(t.replace(".", "").replace(",", "."))))
    return out


base._canon = _canon


def numbers_check(workdir: pathlib.Path) -> list[str]:
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    facts = _find(workdir, "FACTS.md").read_text(encoding="utf-8")
    facts_n = set()
    for t in base.NUM.findall(facts):
        facts_n |= base._canon(t)
    texts: list[str] = []
    base._walk(sb, texts)
    # trường số của khuôn bản tin (value thanh, levels.v) cũng phải có nguồn
    for sc in sb["scenes"]:
        for g in sc.get("groups", []):
            texts += [str(i["value"]).replace(".", ",") for i in g["items"]]
        texts += [str(lv["v"]).replace(".", ",") for lv in sc.get("levels", [])]
    missing = {}
    for t in texts:
        clean = re.sub(r"\[/?[yrgbpm]\]|\*\*", "", t)
        for tok in base.NUM.findall(clean):
            n = base._norm(tok)
            if re.fullmatch(r"\d", n) or n == "10":
                continue
            if not (base._canon(n) & facts_n):
                missing.setdefault(n, clean[:90])
    return [f"  {k:<12} ← «{v}»" for k, v in missing.items()]


if __name__ == "__main__":
    wd = pathlib.Path(sys.argv[1]).resolve()
    miss = numbers_check(wd)
    print(f"SỐ NGOÀI FACTS.md: {len(miss)}")
    print("\n".join(miss))
    if len(sys.argv) > 2:
        mp4 = pathlib.Path(sys.argv[2])
        base.video_check(wd, mp4 if mp4.is_absolute() else wd / mp4)
    sys.exit(1 if miss else 0)
