"""Nến 15 phút gộp từ nến 5 phút của DataPro, đã điều chỉnh giá, cũ tới mới.

DataPro giữ khoảng 51.000 nến 5 phút mỗi mã, tức từ giữa 2022 (VN30F1M từ 11/2017). Mỗi phiên luôn đủ cùng một bộ mốc giờ: lúc không có giao dịch
thì giữ giá trước và khối lượng bằng 0, nên số nến quy ra được số phiên.
"""

from __future__ import annotations

import time

import pandas as pd

from src.fincept_app import sources
from src.quant_app.runner import BadRequest

MORNING = [f"{h:02d}:{m:02d}" for h in (9, 10, 11) for m in (0, 15, 30, 45)][:10]
AFTERNOON = [f"{h:02d}:{m:02d}" for h in (13, 14) for m in (0, 15, 30, 45)]
SLOTS = {"HOSE": [*MORNING[1:], *AFTERNOON[:6], "14:45"], "HNX": [*MORNING, *AFTERNOON[:6], "14:45"], "UPCOM": [*MORNING, *AFTERNOON]}
SLOTS["INDUST"] = SLOTS["HOSE"]


def slots(symbol: str) -> list[str]:
    row = sources.quotes()["rows"].get(symbol) or {}
    if row.get("ex") not in SLOTS:
        raise BadRequest("Khung 15 phút mới có cho chứng khoán Việt Nam, mã này chọn khung 1 ngày giúp em")
    return SLOTS[row["ex"]]


def merge(rows: list[dict], marks: list[str]) -> pd.DataFrame:
    """Nến 5 phút thô thành bảng d, o, h, l, c, v."""
    num = sources._num
    t = pd.to_datetime([int(r["TRADING_TIME"]) for r in rows], unit="s")  # giờ Việt Nam ghi sẵn
    raw = pd.DataFrame({"t": t, "o": [num(r["OPEN_PX"]) for r in rows], "h": [num(r["HIGH_PX"]) for r in rows], "l": [num(r["LOW_PX"]) for r in rows],
                        "c": [num(r["CLOSE_PX"]) for r in rows], "v": [num(r["VOL"]) for r in rows]})
    raw = raw[(raw[["o", "h", "l", "c"]] > 0).all(axis=1)]
    if raw.empty:
        return pd.DataFrame(columns=["d", *"ohlcv"])
    day, minute = raw.t.dt.normalize(), raw.t.dt.hour * 60 + raw.t.dt.minute
    # một số phiên DataPro chỉ có nến 15 phút ghi theo giờ kết thúc (không có nến 13:00): lùi lại cho khớp cách ghi theo giờ bắt đầu
    whole = pd.DataFrame({"day": day, "off": minute % 15 != 0, "one": minute == 780, "n": 1}).groupby("day").agg({"off": "any", "one": "any", "n": "sum"})
    ends = day.isin(whole.index[~whole.off & ~whole.one & (whole.n >= 8)])
    minute = minute.where(~ends | (minute >= 885), minute - 1)
    start = pd.Series([int(m[:2]) * 60 + int(m[3:]) for m in marks])
    raw["slot"] = (start.searchsorted(minute, side="right") - 1).clip(0)
    raw["day"] = day
    got = raw.groupby(["day", "slot"]).agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"})
    last = got.index[-1]
    full = got.reindex(pd.MultiIndex.from_product([got.index.levels[0], range(len(marks))], names=["day", "slot"]))
    full = full[full.index <= last]
    full["v"], full["c"] = full.v.fillna(0), full.c.ffill()
    full = full.dropna(subset=["c"])
    for k in "ohl":
        full[k] = full[k].fillna(full.c)
    full.insert(0, "d", [f"{d:%Y-%m-%d} {marks[s]}" for d, s in full.index])
    return full.reset_index(drop=True)


def load(symbol: str, days: int = 0) -> tuple[pd.DataFrame, list[str]]:
    """`days` = 0 là lấy hết những gì DataPro có. Nến đang chạy dở bị bỏ; dữ liệu trễ hơn nến ngày thì báo, không dự báo trên giá cũ."""
    marks = slots(symbol)
    since = int(time.time()) - days * 86400 if days else 0
    table = merge(sources.datapro(f"/api/data/minute/{symbol}/{since}/0/1", 60), marks)
    at = sources.now()
    today = at.date().isoformat()
    if len(table):
        day, mark = table.d.iloc[-1].split()
        if day == today and mark != "14:45" and at.hour * 60 + at.minute < int(mark[:2]) * 60 + int(mark[3:]) + 15:
            table = table.iloc[:-1]
    if table.empty:
        raise BadRequest("DataPro không có nến 15 phút của mã này, chọn khung 1 ngày giúp em")
    have, newest = table.d.iloc[-1][:10], max((b["d"] for b in sources.daily(symbol)[-3:] if b["d"] != today or at.hour >= 16), default="")
    if have < newest:
        raise BadRequest(f"Nến 15 phút của mã này DataPro mới có tới {have[8:]}/{have[5:7]}, trong khi đã có phiên {newest[8:]}/{newest[5:7]}. Chọn khung 1 ngày giúp em")
    return table, marks


def hourly(table: pd.DataFrame) -> pd.DataFrame:
    """Gộp tiếp thành nến 1 giờ, ghi theo giờ bắt đầu."""
    return table.groupby(table.d.str[:13], sort=True).agg({"d": "first", "o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).reset_index(drop=True)


def weekly(table: pd.DataFrame) -> pd.DataFrame:
    """Nến ngày gộp thành nến tuần, ghi theo phiên đầu tuần."""
    return table.groupby(pd.to_datetime(table.d).dt.to_period("W")).agg({"d": "first", "o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).reset_index(drop=True)
