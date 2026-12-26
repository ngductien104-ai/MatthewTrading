"""Quant AI: dự báo vùng giá của một mã theo biến động, kèm xác suất chạm từng mốc.

Cùng họ với mô-đun GluonTS trong AI Quant Lab của Fincept Terminal (dự báo phân vị thay vì một con số), nhưng viết lại từ đầu, không dùng mã nguồn
AGPL của họ. Khác ở chỗ đo biến động hiện tại của chính mã đó (gần đây nặng hơn, neo về mức dài hạn), rồi nhân với phân vị đã đo trên 140 mã.

Kiểm chứng ngày 25/12/2026, học tới hết 2021, chấm 2022–2026 (khoảng 30.000 lần mỗi kỳ hạn): dải 80% chứa giá thật 80–82% số lần ở mọi kỳ hạn.
Hướng tăng giảm thì không mô hình nào đoán được: AR(7) kiểu GluonTS, Ridge và cây tăng cường trên 18 yếu tố đều chỉ đúng 47–53%. Vì vậy kết quả
nói vùng giá và xác suất, không nói "sẽ tăng" hay "sẽ giảm".

Khung 15 phút dùng cùng cách, thêm một bước: biến động được chia theo giờ trong phiên, vì nến đầu phiên (gồm cả khoảng hở qua đêm) mạnh gấp nhiều lần nến giữa phiên.
Học tới hết 2024, chấm 2025–2026 trên 123 mã: dải 80% chứa giá thật 80,0% (1 phiên) và 79,4% (1 tuần).

Đo lại bảng phân vị sau vài năm: python -m src.fincept_app.quantcast
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.fincept_app import bars15, sources
from src.quant_app.runner import BadRequest

TABLE = Path(__file__).with_suffix(".json")
HORIZONS = {"1d": {5: "1 tuần", 22: "1 tháng", 66: "3 tháng"}, "15m": {1: "1 phiên", 5: "1 tuần"}}  # số phiên
STEPS = (1, 3, 5, 10, 15, 22, 33, 44, 66)
STEPS_15 = (1, 2, 4, 8, 16, 24, 32, 48, 64, 80, 90)  # số nến 15 phút
GRID = [.02, .05, .1, .15, .2, .25, .3, .35, .4, .45, .5, .55, .6, .65, .7, .75, .8, .85, .9, .95, .98]
SHOWN = (.1, .25, .5, .75, .9)
MIN_BARS, HISTORY = 320, 20_000  # số ngày đủ dài để lấy hết lịch sử DataPro có
MIN_DAYS_15 = 60


def spread(close: pd.Series) -> pd.Series:
    """Biến động một phiên của mã, đo tại từng phiên."""
    r2 = np.log(close).diff().clip(-.16, .16) ** 2
    return np.sqrt(.7 * r2.ewm(halflife=15, min_periods=60).mean() + .3 * r2.rolling(250, min_periods=120).mean())


def rhythm(bars: pd.DataFrame, marks: list[str]) -> tuple[pd.Series, np.ndarray]:
    """Khung 15 phút: biến động một nến trung bình hiện tại, và phần chia theo từng mốc giờ (trung bình bằng 1)."""
    r2, slot = np.log(bars.c).diff().clip(-.16, .16) ** 2, bars.d.str[11:]
    share = (r2.groupby(slot).mean() / r2.mean()).reindex(marks).fillna(1).clip(.05).to_numpy()
    n = len(marks)
    even = r2 / slot.map(dict(zip(marks, share)))
    return np.sqrt(even.ewm(halflife=4 * n, min_periods=20 * n).mean()), share  # neo dài hạn như khung ngày làm dải hẹp quá khi thị trường đổi nhịp


def ahead(share: np.ndarray, first: int, h: int) -> np.ndarray:
    """Tổng phần biến động của 1, 2, … h nến kế tiếp, nến đầu rơi vào mốc giờ thứ `first`."""
    return np.cumsum(share[(first + np.arange(h)) % len(share)])


def outcomes(bars: pd.DataFrame, h: int, marks: list[str] | None = None) -> pd.DataFrame:
    """Kết quả thật sau h nến, tính bằng số lần biến động: giá cuối kỳ, cao nhất và thấp nhất trong kỳ."""
    c = np.log(bars.c)
    if marks:
        level, share = rhythm(bars, marks)
        sums = np.array([ahead(share, i + 1, h)[-1] for i in range(len(marks))])
        unit = level * np.sqrt(sums[bars.d.str[11:].map({m: i for i, m in enumerate(marks)}).to_numpy()])
    else:
        unit = spread(bars.c) * np.sqrt(h)
    hi = np.log(bars.h)[::-1].rolling(h).max()[::-1].shift(-1)
    lo = np.log(bars.l)[::-1].rolling(h).min()[::-1].shift(-1)
    out = pd.DataFrame({"z": (c.shift(-h) - c) / unit, "up": (hi - c) / unit, "dn": (lo - c) / unit})
    return out.iloc[20 * len(marks)::7 if h < 40 else 23] if marks else out.iloc[260::5]  # bước lẻ so với số nến một phiên để đủ mọi mốc giờ


def pivots(bars: pd.DataFrame, price: float, gap: float, window: int) -> tuple[list[float], list[float]]:
    """Kháng cự và hỗ trợ: các đỉnh, đáy trong `window` nến mà 5 nến hai bên không vượt qua. Gần giá trước, cách nhau ít nhất `gap`."""
    last = bars.iloc[-window:]
    highs = last.h[last.h == last.h.rolling(11, center=True, min_periods=6).max()]
    lows = last.l[last.l == last.l.rolling(11, center=True, min_periods=6).min()]

    def near(values, side: int) -> list[float]:
        out: list[float] = []
        for v in sorted({float(x) for x in values}, key=lambda x: abs(x - price)):
            if side * (v - price) >= gap and all(abs(v - x) >= gap for x in out):
                out.append(v)
        return out[:2]
    return near(highs, 1), near(lows, -1)


def forecast(symbol: str, h: int, tf: str = "1d") -> dict:
    """`h` là số phiên. Kết quả kèm `bars` (và `slots` ở khung 15 phút) để biểu đồ vẽ đúng bộ nến đã dùng."""
    if h not in HORIZONS.get(tf, {}):
        raise BadRequest("Kỳ dự báo không đúng")
    if tf == "15m":
        bars, marks = bars15.load(symbol)
        n = len(marks)
        if len(bars) < MIN_DAYS_15 * n:
            raise BadRequest(f"Mã này mới có {len(bars) // n} phiên nến 15 phút, Quant AI cần ít nhất {MIN_DAYS_15} phiên. Anh/chị chọn Con người giúp em")
        level, share = rhythm(bars, marks)
        steps, table, h = STEPS_15, json.loads(TABLE.read_text("utf-8"))["m15"], h * n
        grown = float(level.iloc[-1]) * np.sqrt(ahead(share, marks.index(bars.d.iloc[-1][11:]) + 1, h))
        gap, window, start = float(level.iloc[-1]) * np.sqrt(n) * .4, 10 * n, 20 * n
    else:
        bars, marks = pd.DataFrame(sources.daily(symbol, HISTORY)), None
        if len(bars) < MIN_BARS:
            raise BadRequest(f"Mã này mới có {len(bars)} phiên giá, Quant AI cần ít nhất {MIN_BARS} phiên. Anh/chị chọn Con người giúp em")
        steps, table = STEPS, json.loads(TABLE.read_text("utf-8"))
        gap = float(spread(bars.c).iloc[-1])
        grown, window, start = gap * np.sqrt(np.arange(1, h + 1)), 120, 260
    price = float(bars.c.iloc[-1])
    if not gap > 0:
        raise BadRequest("Mã này gần như không giao dịch nên không dự báo được")

    def quantile(kind: str, k: int, q) -> np.ndarray:
        """Phân vị ở phiên thứ k, nối giữa các kỳ đã đo."""
        rows = np.array([np.interp(q, GRID, table["h"][str(s)][kind]) for s in steps])
        return np.array([np.interp(k, steps, col) for col in rows.T])

    fan = np.array([[round(float(price * np.exp(z * grown[k - 1])), 4) for z in quantile("z", k, SHOWN)] for k in range(1, h + 1)])
    fan[:, 3:], fan[:, :2] = np.maximum.accumulate(fan[:, 3:]), np.minimum.accumulate(fan[:, :2])  # càng xa dải càng rộng
    fan = fan.tolist()

    def touch(level: float) -> int:
        """Xác suất giá chạm mốc trong kỳ, làm tròn 5% vì sai số khi kiểm chứng cỡ đó."""
        x = float(np.log(level / price) / grown[-1])
        curve = quantile("up" if x > 0 else "dn", h, GRID)
        p = 1 - np.interp(x, curve, GRID) if x > 0 else np.interp(x, curve, GRID)
        return max(5, min(95, round(p * 20) * 5))

    ups, downs = pivots(bars, price, price * gap, window)
    ma20, ma50 = float(bars.c.iloc[-20:].mean()), float(bars.c.iloc[-50:].mean())
    past = outcomes(bars, h, marks).z.dropna()
    low, high = quantile("z", h, (.1, .9))
    return {"price": price, "day": bars.d.iloc[-1], "h": h, "fan": fan, "unit": round(gap * 100, 2), "tf": tf, "slots": marks, "bars": bars,
            "up": round(float(np.interp(h, steps, [table["h"][str(k)]["share"] for k in steps])) * 100), "trend": "up" if price > ma20 > ma50 else "down" if price < ma20 < ma50 else "flat",
            "resist": [{"price": v, "touch": touch(v)} for v in ups], "support": [{"price": v, "touch": touch(v)} for v in downs],
            "past": {"n": len(past), "hit": round(float(((past >= low) & (past <= high)).mean()) * 100), "since": bars.d.iloc[start][:4]},
            "thin": bool((bars.c * bars.v).iloc[-60 * len(marks or [0]):].mean() * len(marks or [0]) / 1e6 < 3) and not symbol.startswith("G-") and symbol not in sources.INDICES}


def calibrate(count: int = 150) -> dict:
    """Đo lại bảng phân vị trên các cổ phiếu giao dịch nhiều nhất, chỉ tính những lúc GTGD bình quân trên 3 tỷ một phiên."""
    rows = [q for q in sources.quotes()["rows"].values() if q["t"] == "STOCK" and q["val"]]
    names = [q["s"] for q in sorted(rows, key=lambda q: -q["val"])[:count]]
    books = [b for b in (pd.DataFrame(sources.daily(s, HISTORY)) for s in names) if len(b) > 700]
    def table(books: list, steps: tuple) -> dict:
        out = {}
        for h in steps:
            parts = []
            for b, marks in books:
                n = len(marks or [0])
                parts.append(outcomes(b, h, marks)[lambda x: ((b.c * b.v).rolling(60 * n).mean() * n / 1e6 > 3).loc[x.index]])
            all_ = pd.concat(parts).dropna()
            out[str(h)] = {k: [round(float(x), 3) for x in all_[k].quantile(GRID)] for k in ("z", "up", "dn")} | {"share": round(float((all_.z > 0).mean()), 3)}
        return {"symbols": len(books), "day": max(b.d.iloc[-1] for b, _ in books)[:10], "h": out}

    fine = [(b, m) for b, m in (quarter(s) for s in names) if len(b) > 200 * len(m)]
    return table([(b, None) for b in books], STEPS) | {"m15": table(fine, STEPS_15)}


def quarter(symbol: str) -> tuple[pd.DataFrame, list[str]]:
    marks = bars15.slots(symbol)
    return bars15.merge(sources.datapro(f"/api/data/minute/{symbol}/0/0/1", 60), marks), marks


if __name__ == "__main__":
    TABLE.write_text(json.dumps(calibrate(), separators=(",", ":")), "utf-8")
    print("Đã ghi", TABLE)
