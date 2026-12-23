"""Khối ```chart và ```stats trong báo cáo: nạp file số, kiểm lỗi, đổi ra bảng Markdown.

Agent tự kiểm: python agent/src/quant_app/visuals.py <report.md>
Định dạng: agent/src/skills/report-visuals/SKILL.md
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

BLOCK = re.compile(r"^```(chart|stats)[ \t]*\n(.*?)\n```[ \t]*$", re.M | re.S)
# loại: (số nhãn tối đa, số chuỗi tối đa)
LIMITS = {"line": (400, 4), "column": (24, 3), "bar": (20, 1), "split": (5, 1), "candle": (130, 2), "range": (12, 0), "heat": (10, 10)}
MAX_STATS = 8


def _number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _text(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _parse(raw: str):
    def bad(name: str):
        raise ValueError(f"{name} không phải JSON hợp lệ, dùng null")
    return json.loads(raw, parse_constant=bad)


def _chart_error(c) -> str | None:
    if not isinstance(c, dict) or c.get("type") not in LIMITS:
        return "type phải là một trong: " + ", ".join(LIMITS)
    kind = c["type"]
    if not _text(c.get("title")) or not _text(c.get("source")):
        return "thiếu title hoặc source"
    if not isinstance(c.get("unit", ""), str):
        return "unit phải là chữ"
    for key, fields in (("lines", ("value",)), ("bands", ("from", "to"))):
        items = c.get(key, [])
        if not isinstance(items, list) or len(items) > 4 or not all(
                isinstance(x, dict) and _text(x.get("name")) and all(_number(x.get(f)) for f in fields) for x in items):
            return f"{key}: tối đa 4 mục, mỗi mục có name và {', '.join(fields)} là số"
    if kind == "range":
        rows = c.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= LIMITS[kind][0]:
            return "rows cần 1–12 dòng"
        for r in rows:
            if not isinstance(r, dict) or not _text(r.get("name")) or not all(_number(r.get(k)) for k in ("low", "mid", "high")):
                return "mỗi dòng rows cần name, low, mid, high"
            if not r["low"] <= r["mid"] <= r["high"]:
                return f"{r['name']}: cần low ≤ mid ≤ high"
        return None
    labels, series = c.get("labels"), c.get("series", [])
    most_labels, most_series = LIMITS[kind]
    if not isinstance(labels, list) or not labels or not all(isinstance(x, str) for x in labels):
        return "labels phải là danh sách chữ"
    if len(labels) > most_labels:
        return f"{kind} chỉ nhận tối đa {most_labels} nhãn, đang có {len(labels)}"
    if not isinstance(series, list) or len(series) > most_series or (not series and kind != "candle"):
        return f"{kind} cần 1–{most_series} series"
    for s in series:
        if not isinstance(s, dict) or not _text(s.get("name")) or not isinstance(s.get("values"), list):
            return "mỗi series cần name và values"
        if len(s["values"]) != len(labels):
            return f"series {s['name']} có {len(s['values'])} số nhưng có {len(labels)} nhãn"
        if not all(v is None or _number(v) for v in s["values"]):
            return f"series {s['name']} có giá trị không phải số"
        if all(v is None for v in s["values"]):
            return f"series {s['name']} không có số nào"
        if kind == "split" and not all(_number(v) and v >= 0 for v in s["values"]):
            return "split chỉ nhận số không âm"
    if kind == "split" and not sum(series[0]["values"]):
        return "split có tổng bằng 0"
    if kind == "candle":
        bars = c.get("ohlc")
        if not isinstance(bars, list) or len(bars) != len(labels):
            return "ohlc phải có đúng một [mở, cao, thấp, đóng] cho mỗi nhãn"
        for label, b in zip(labels, bars):
            if not isinstance(b, list) or len(b) != 4 or not all(map(_number, b)):
                return f"nến {label} phải là 4 số [mở, cao, thấp, đóng]"
            if b[1] < max(b) or b[2] > min(b):
                return f"nến {label}: cao hoặc thấp không khớp, kiểm thứ tự [mở, cao, thấp, đóng]"
    return None


def _stats_error(items) -> str | None:
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_STATS:
        return f"cần danh sách 1–{MAX_STATS} thẻ"
    for x in items:
        if not isinstance(x, dict) or not _text(x.get("label")) or not _text(x.get("value")):
            return "mỗi thẻ cần label và value dạng chữ"
        if x.get("tone", "") not in ("", "up", "down") or not all(isinstance(x.get(k, ""), str) for k in ("delta", "note")):
            return "tone là up hoặc down; delta và note là chữ"
        trend = x.get("trend", [])
        if not isinstance(trend, list) or len(trend) == 1 or len(trend) > 60 or not all(map(_number, trend)):
            return "trend là danh sách 2–60 số"
    return None


def finish(report: Path, root: Path) -> list[str]:
    """Nạp các khối ghi `@file.json` vào báo cáo rồi kiểm mọi khối. `root`: thư mục của phiên, không đọc ra ngoài."""
    text, errors, count = report.read_text("utf-8"), [], 0
    root = root.resolve()

    def one(m: re.Match) -> str:
        nonlocal count
        count += 1
        kind, body = m[1], m[2].strip()
        try:
            source = None
            if body.startswith("@"):
                source = (report.parent / body[1:].strip()).resolve()
                if not source.is_relative_to(root) or source.suffix != ".json" or not source.is_file():
                    raise ValueError(f"không thấy file {body[1:].strip()} trong thư mục của phiên")
                body = source.read_text("utf-8-sig")
            value = _parse(body)
            problem = _chart_error(value) if kind == "chart" else _stats_error(value)
            if problem:
                raise ValueError(problem)
            if source:
                if kind == "chart":
                    value["file"] = f"../{source.relative_to(root).as_posix()}"
                return f"```{kind}\n{json.dumps(value, ensure_ascii=False, separators=(',', ':'))}\n```"
        except (ValueError, OSError, OverflowError, RecursionError) as exc:
            errors.append(f"Khối {kind} thứ {count}: {exc}")
        return m[0]

    new = BLOCK.sub(one, text)
    if new != text:
        report.write_text(new, "utf-8")
    return errors


def _cell(x) -> str:
    if _number(x):
        whole, _, rest = f"{x:,.4f}".rstrip("0").rstrip(".").partition(".")
        return whole.replace(",", ".") + ("," + rest if rest else "")
    return "" if x is None else str(x).replace("|", "/").replace("\n", " ")


def _table(head: list, rows: list[list]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(map(_cell, r)) + " |" for r in lines)


def to_tables(text: str) -> str:
    """Bản đọc được ở nơi không vẽ biểu đồ, ví dụ Obsidian. Khối hỏng giữ nguyên."""
    def one(m: re.Match) -> str:
        try:
            c = _parse(m[2])
            if (_chart_error(c) if m[1] == "chart" else _stats_error(c)):
                return m[0]
        except (ValueError, OverflowError, RecursionError):
            return m[0]
        if m[1] == "stats":
            return _table(["Chỉ số", "Giá trị", "Thay đổi", "Ghi chú"],
                          [[x["label"], x["value"], x.get("delta", ""), x.get("note", "")] for x in c])
        if c["type"] == "range":
            table = _table(["", "Thấp", "Giữa", "Cao"], [[r["name"], r["low"], r["mid"], r["high"]] for r in c["rows"]])
        else:
            cols = [[*c["labels"]], *([*zip(*c["ohlc"])] if c["type"] == "candle" else []), *(s["values"] for s in c.get("series", []))]
            head = ["", *(["Mở", "Cao", "Thấp", "Đóng"] if c["type"] == "candle" else []), *(s["name"] for s in c.get("series", []))]
            rows, cut = [list(r) for r in zip(*cols)], ""
            if len(rows) > 30:
                rows, cut = rows[-30:], f" 30 dòng cuối trong {len(rows)}."
            table = _table(head, rows) + (f"\n\n*{cut.strip()}*" if cut else "")
        marks = [f"{x['name']}: {_cell(x['value'])}" for x in c.get("lines", [])]
        marks += [f"{x['name']}: {_cell(x['from'])}–{_cell(x['to'])}" for x in c.get("bands", [])]
        unit = f" ({c['unit']})" if c.get("unit") else ""
        return "\n\n".join(filter(None, [f"**{c['title']}**{unit}", table, "; ".join(marks), f"Nguồn: {c['source']}"]))
    return BLOCK.sub(one, text)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]).resolve()
    found = finish(path, path.parent.parent)
    print("\n".join(found) or f"Đạt: {len(BLOCK.findall(path.read_text('utf-8')))} khối")
    sys.exit(bool(found))
