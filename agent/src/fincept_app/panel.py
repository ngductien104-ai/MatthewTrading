"""Hình vẽ dự báo của hội đồng phân tích kĩ thuật (preset `technical_analysis_panel`).

Agent tổng hợp ghi `forecast.json` theo ngày và giá, rồi tự chạy file này để kiểm:
    .venv/Scripts/python.exe agent/src/fincept_app/panel.py <thư mục có bars.json và forecast.json>
App đọc lại bằng cùng phép kiểm đó, nên hình sai không bao giờ lên biểu đồ. Chỉ dùng thư viện chuẩn vì agent gọi thẳng file.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

PRESET, LAST_STEP = "technical_analysis_panel", "task-aggregate"
ROLES = {"classic_ta_analyst": "Kĩ thuật cổ điển", "ichimoku_analyst": "Ichimoku", "gann_analyst": "Gann: giá và thời gian", "wave_analyst": "Sóng Elliott",
         "smc_analyst": "Dấu chân dòng tiền lớn (SMC)", "signal_aggregator": "Tổng hợp và vẽ biểu đồ"}


def brief(symbol: str, h: int, text: str, bars: list[list], folder: str, files: dict[str, str], slots: list[str] | None = None) -> str:
    """Phần "yêu cầu thêm" gửi kèm cho cả sáu agent."""
    last, end = bars[-1], day_of(h, bars[-1][0], slots)
    when, unit = ("YYYY-MM-DD HH:MM", "nến 15 phút") if slots else ("YYYY-MM-DD", "phiên")
    marks = f" Mỗi phiên có {len(slots)} nến, giờ hợp lệ: {', '.join(slots)}." if slots else ""
    asked = f"Câu hỏi của người dùng: {text}\n\n" if text else ""
    return f"""{asked}Mục tiêu: dự báo đường giá {symbol} cho {h} {unit} tới, từ {last[0]} (đóng cửa {last[4]:g}) tới khoảng {end}.{marks} Mọi vai trò: nêu mốc giá và {"ngày giờ" if slots else "ngày"} cụ thể trong khoảng này, cùng đơn vị giá với số đóng cửa vừa nêu.

Mọi vai trò dùng chung bộ giá này (DataPro, đã điều chỉnh, toàn bộ lịch sử; cột: d,o,h,l,c,v), đọc bằng Python, không in cả file. Không tải lại giá của {symbol}; dữ liệu khác thì tự lấy.
{chr(10).join(f"- {folder}/{k}: {v}" for k, v in files.items())}

RIÊNG vai trò Signal Aggregator, ngoài report.md còn phải vẽ dự báo: ghi file JSON UTF-8 `{folder}/forecast.json`, chỉ dựa trên năm báo cáo đầu vào:
{{"trend": "up|flat|down",
 "headline": "một câu kết luận, dưới 200 ký tự",
 "scenarios": [{{"name": "Kịch bản chính", "chance": 55, "path": [["{when}", giá], ...]}}],
 "supports": [giá], "resistances": [giá],
 "lines": [{{"type": "trendline", "points": [["{when}", giá], ["{when}", giá]]}}, {{"type": "channel", "points": [hai điểm của một cạnh, rồi một điểm trên cạnh đối diện]}}],
 "plan": [["Vùng mua", "..."], ["Cắt lỗ", "..."], ["Chốt lời", "..."], ["Dự báo sai khi", "..."]]}}
- scenarios: 2 hoặc 3 kịch bản, khả năng cao nhất đứng đầu, tổng chance không quá 100. path gồm 2–8 điểm đi qua các nhịp hồi và nhịp chỉnh, chỉ thời điểm tương lai, tăng dần, điểm cuối gần {end}. App tự nối từ giá đóng cửa hiện tại.
- trend phải khớp điểm cuối của kịch bản đầu tiên. Năm trường phái bất đồng thì để chance thấp, không ép cho đẹp.
- supports dưới giá hiện tại, resistances trên giá hiện tại, mỗi loại tối đa 3. lines tối đa 4, neo vào đỉnh đáy có thật trong `{folder}/bars.json` (mỗi dòng: ngày, mở, cao, thấp, đóng, khối lượng).
- plan: dòng ngắn, tiếng Việt, có giá cụ thể. Không khuyên bán khống cổ phiếu cơ sở.
- Ghi xong chạy `.venv/Scripts/python.exe agent/src/fincept_app/panel.py {folder}` từ gốc repo và sửa tới khi báo ĐẠT."""


HOLIDAYS = ("01-01", "04-30", "05-01", "09-02")  # nghỉ theo dương lịch, giống board.js; Tết và nghỉ bù chưa tính


def trades(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat()[5:] not in HOLIDAYS


def day_of(ahead: int, last: str, slots: list[str] | None = None) -> str:
    """Nến thứ `ahead` sau nến cuối. Khung 15 phút (`slots`) thì ghi cả giờ."""
    if slots:
        days, at = divmod(slots.index(last[11:]) + ahead, len(slots))
        return f"{day_of(days, last[:10])} {slots[at]}"
    d = date.fromisoformat(last)
    while ahead > 0:
        d += timedelta(1)
        ahead -= trades(d)
    return d.isoformat()


def place(day: str, bars: list[list], slots: list[str] | None = None) -> int:
    """Ngày thành thứ tự nến; sau nến cuối thì đếm ngày giao dịch, đúng cách biểu đồ ghi nhãn."""
    if slots:
        datetime.strptime(day, "%Y-%m-%d %H:%M")
        if day > bars[-1][0]:
            k = 0
            while k < 400 and day_of(k + 1, bars[-1][0], slots) <= day:
                k += 1
            return len(bars) - 1 + k
        if day < bars[0][0]:
            raise ValueError(f"{day} trước nến đầu tiên ({bars[0][0]})")
        return max(i for i, b in enumerate(bars) if b[0] <= day)
    d, last = date.fromisoformat(day), date.fromisoformat(bars[-1][0])
    if d <= last:
        if day < bars[0][0]:
            raise ValueError(f"{day} trước nến đầu tiên ({bars[0][0]})")
        return max(i for i, b in enumerate(bars) if b[0] <= day)
    return len(bars) - 1 + sum(trades(last + timedelta(k)) for k in range(1, (d - last).days + 1))


def read(raw: str, bars: list[list], h: int, slots: list[str] | None = None) -> dict:
    """Nội dung forecast.json thành phần app vẽ được; sai chỗ nào thì ValueError nói rõ chỗ đó."""
    data, now, n = json.loads(raw), bars[-1][4], len(bars)
    unit = "nến" if slots else "phiên"
    if not isinstance(data, dict):
        raise ValueError("Cần một đối tượng JSON")

    def price(v, where: str) -> float:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not now * .3 <= v <= now * 3:
            raise ValueError(f"{where}: giá {v} không hợp lý so với giá hiện tại {now:g} (kiểm lại đơn vị)")
        return float(v)

    def words(v, where: str, most: int) -> str:
        if not isinstance(v, str) or not v.strip() or len(v) > most:
            raise ValueError(f"{where}: cần chữ, không quá {most} ký tự")
        return v.strip()

    def points(v, where: str, low: int, high: int) -> list[list]:
        if not isinstance(v, list) or not low <= len(v) <= high or not all(isinstance(p, list) and len(p) == 2 for p in v):
            raise ValueError(f"{where}: cần {low}–{high} điểm dạng [ngày, giá]")
        return [[place(str(d), bars, slots), price(y, where)] for d, y in v]

    def many(key: str, most: int) -> list:
        v = data.get(key) or []
        if not isinstance(v, list) or len(v) > most:
            raise ValueError(f"{key}: cần danh sách tối đa {most} mục")
        return v

    trend, shapes, chances = data.get("trend"), [], []
    if trend not in ("up", "flat", "down"):
        raise ValueError("trend phải là up, flat hoặc down")
    paths = many("scenarios", 3)
    if len(paths) < 2:
        raise ValueError("Cần 2 hoặc 3 kịch bản")
    for s in paths:
        if not isinstance(s, dict):
            raise ValueError("scenarios: mỗi kịch bản là một đối tượng")
        name, c = words(s.get("name"), "Tên kịch bản", 40), s.get("chance")
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not 1 <= c <= 95:
            raise ValueError(f"{name}: chance cần từ 1 tới 95")
        path = [[n - 1, now], *points(s.get("path"), name, 2, 8)]
        for (x1, y1), (x2, y2) in zip(path, path[1:]):
            if x2 <= x1:
                raise ValueError(f"{name}: các thời điểm phải ở tương lai và tăng dần, mỗi {unit} một điểm")
            if max(y1 / y2, y2 / y1) > 1.15 ** ((x2 - x1 - 1) // len(slots) + 1 if slots else x2 - x1):
                raise ValueError(f"{name}: từ {y1:g} tới {y2:g} trong {x2 - x1} {unit} là vượt biên độ")
        ahead = path[-1][0] - n + 1
        if not h * .7 <= ahead <= h * 1.3 + 1:
            raise ValueError(f"{name}: điểm cuối cách {ahead} {unit}, cần gần {h} {unit}")
        chances.append(c)
        shapes.append({"t": "path", "p": path, "main": not shapes, "name": name, "chance": round(c)})
    if chances[0] < max(chances) or sum(chances) > 100:
        raise ValueError("Kịch bản khả năng cao nhất phải đứng đầu, và tổng chance không quá 100")
    move = shapes[0]["p"][-1][1] / now - 1
    if trend == "up" and move <= 0 or trend == "down" and move >= 0 or trend == "flat" and abs(move) > .05:
        raise ValueError(f"trend {trend} không khớp điểm cuối kịch bản chính ({move:+.1%}; đi ngang là trong ±5%)")
    for key, t, side in (("supports", "support", -1), ("resistances", "resist", 1)):
        for v in many(key, 3):
            if (price(v, key) - now) * side <= 0:
                raise ValueError(f"{key}: {v} nằm sai phía so với giá hiện tại {now:g}")
            shapes.append({"t": t, "p": [[n - 1, float(v)]]})
    for x in many("lines", 4):
        kind = {"trendline": ("line", 2), "channel": ("channel", 3)}.get(x.get("type") if isinstance(x, dict) else None)
        if not kind:
            raise ValueError("lines: type phải là trendline hoặc channel")
        p = points(x.get("points"), x["type"], kind[1], kind[1])
        if p[0][0] == p[1][0]:
            raise ValueError(f"{x['type']}: hai điểm đầu trùng thời điểm")
        shapes.append({"t": kind[0], "p": p})
    plan = many("plan", 6)
    if not plan or not all(isinstance(r, list) and len(r) == 2 for r in plan):
        raise ValueError("plan: cần 1–6 dòng dạng [tên, nội dung]")
    return {"trend": trend, "headline": words(data.get("headline"), "headline", 240), "drawings": shapes,
            "plan": [[words(k, "plan", 40), words(v, "plan", 300)] for k, v in plan]}


def load(folder: Path) -> dict:
    kept = json.loads((folder / "bars.json").read_text("utf-8"))
    return read((folder / "forecast.json").read_text("utf-8-sig"), kept["bars"], kept["h"], kept.get("slots"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        load(Path(sys.argv[1]))
        print("ĐẠT")
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        print("CHƯA ĐẠT:", exc)
        sys.exit(1)
