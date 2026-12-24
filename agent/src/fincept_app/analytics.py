"""Phép tính của FinceptTerminal: toàn cảnh thị trường, danh mục, theo dõi khuyến nghị, quét kỹ thuật."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

from src.fincept_app import desk
from src.fincept_app import signals as board
from src.fincept_app import sources as src

RF = 0.045  # lãi suất phi rủi ro, cùng giá trị với website Fincept
YEAR = 252


# ---------- chỉ báo ----------

def rsi(close: pd.DataFrame | pd.Series, n: int = 14):
    """RSI Wilder."""
    move = close.diff()
    up = move.clip(lower=0).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    down = (-move.clip(upper=0)).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def _clean(x, digits: int = 2):
    return round(float(x), digits) if x is not None and math.isfinite(x) else None


# ---------- toàn cảnh ----------

def _brief(q: dict) -> dict:
    return {k: q[k] for k in ("s", "n", "c", "chg", "pct", "val")}


def overview() -> dict:
    pack, icb = src.quotes(), src.sectors()
    rows = pack["rows"]
    stocks = [q for q in rows.values() if q["t"] == "STOCK" and q["ex"] in ("HOSE", "HNX", "UPCOM")]
    traded = [q for q in stocks if q["v"] and q["ref"]]
    breadth = {ex: {"up": sum(q["chg"] > 0 for q in part), "flat": sum(q["chg"] == 0 for q in part), "down": sum(q["chg"] < 0 for q in part),
                    "val": round(sum(q["val"] for q in part), 1)}
               for ex in ("HOSE", "HNX", "UPCOM") for part in [[q for q in traded if q["ex"] == ex]]}

    hose = [q for q in stocks if q["ex"] == "HOSE" and q["ref"] and q["so"]]
    base = sum(q["ref"] * q["so"] for q in hose)
    index = rows.get("VNINDEX")
    pull = sorted(({"s": q["s"], "pct": q["pct"], "pts": round(q["chg"] * q["so"] / base * index["ref"], 2)} for q in hose),
                  key=lambda x: x["pts"]) if index and base else []

    groups: dict[str, list[dict]] = {}
    for q in traded:
        if q["ex"] != "UPCOM" and q["cap"] and q["s"] in icb:
            groups.setdefault(icb[q["s"]], []).append(q)
    heat = []
    for name, part in groups.items():
        cap = sum(q["ref"] * q["so"] for q in part)
        part.sort(key=lambda q: q["cap"], reverse=True)
        heat.append({"name": name, "pct": round(sum(q["chg"] * q["so"] for q in part) / cap * 100, 2), "cap": round(sum(q["cap"] for q in part)),
                     "val": round(sum(q["val"] for q in part), 1), "up": sum(q["chg"] > 0 for q in part), "down": sum(q["chg"] < 0 for q in part),
                     "items": [{"s": q["s"], "pct": q["pct"], "cap": q["cap"], "val": q["val"], "c": q["c"]} for q in part[:14]]})
    heat.sort(key=lambda g: g["cap"], reverse=True)

    liquid = [q for q in traded if q["val"] >= 5 and q["ex"] != "UPCOM"]
    close = src.market_close()
    return {
        "at": pack["at"], "live": src.in_session(),
        "tape": [_brief(rows[s]) | {"n": n, "h": rows[s]["h"], "l": rows[s]["l"]} for s, n in src.INDICES.items() if s in rows],
        "world": [{"name": g, "items": [_brief(rows[s]) | {"n": n} for s, n in names.items() if s in rows]} for g, names in src.WORLD.items()],
        "breadth": breadth, "heat": heat, "pull": pull[::-1][:8], "drag": pull[:8],
        "movers": {"value": [_brief(q) for q in sorted(traded, key=lambda q: -q["val"])[:15]],
                   "up": [_brief(q) for q in sorted(liquid, key=lambda q: -q["pct"])[:15] if q["pct"] > 0],
                   "down": [_brief(q) for q in sorted(liquid, key=lambda q: q["pct"])[:15] if q["pct"] < 0]},
        "foreign": {"date": close.get("date"), "buy": close.get("foreignBuy", []), "sell": close.get("foreignSell", []),
                    "net": close.get("foreignNet"), "coverage": close.get("foreignCoverage")},
    }


RANGES = {"1M": 23, "3M": 66, "6M": 128, "1Y": 252}


def chart(symbol: str, span: str = "3M") -> dict:
    if span == "1D":
        bars = src.intraday(symbol)
        return {"span": span, "labels": [b["d"] for b in bars], "close": [b["c"] for b in bars], "day": bars[-1]["day"] if bars else None}
    bars = src.daily(symbol)
    close = pd.Series([b["c"] for b in bars], dtype=float)
    ma20, ma50 = close.rolling(20).mean(), close.rolling(50).mean()
    n = RANGES.get(span, 66)
    label = "%d/%m/%y" if span == "1Y" else "%d/%m"
    return {"span": span, "labels": [date.fromisoformat(b["d"]).strftime(label) for b in bars[-n:]], "close": [b["c"] for b in bars[-n:]],
            "ohlc": [[b["o"], b["h"], b["l"], b["c"]] for b in bars[-n:]], "ma20": [_clean(x) for x in ma20[-n:]],
            "ma50": [_clean(x) for x in ma50[-n:]], "day": bars[-1]["d"] if bars else None}


def symbol_page(symbol: str) -> dict:
    pack = src.quotes()
    q = pack["rows"].get(symbol)
    if not q:
        raise src.SourceError(f"Không có mã {symbol}")
    out = {"at": pack["at"], "quote": q, "sector": src.sectors().get(symbol, "")}
    stock = q["t"] == "STOCK"
    if stock:
        try:
            v = desk.valuation(symbol)
            out |= {"pe": _clean(v["metrics"]["pe"], 1), "pb": _clean(v["metrics"]["pb"], 2), "ratioDate": v["asOf"]}
        except src.SourceError:
            out |= {"pe": None, "pb": None}
    try:
        bars = src.daily(symbol)
    except src.SourceError as exc:
        out["error"] = str(exc)
        bars = []
    if len(bars) > 20:
        close = pd.Series([b["c"] for b in bars], dtype=float)
        year = bars[-252:]
        out["tech"] = {"rsi": _clean(rsi(close).iloc[-1], 1), **{f"ma{n}": _clean(close.rolling(n).mean().iloc[-1]) for n in (20, 50, 200)},
                       "hi": max(b["h"] for b in year), "lo": min(b["l"] for b in year), "sessions": len(year),
                       "avgvol": _clean(sum(b["v"] for b in bars[-20:]) / 20, 0),
                       **{k: _clean((close.iloc[-1] / close.iloc[-1 - n] - 1) * 100, 1) if len(close) > n else None
                          for k, n in (("w", 5), ("m", RANGES["1M"] - 1), ("q", RANGES["3M"] - 1))}}
        if stock:
            out["foreign"] = {"labels": [f"{b['d'][8:]}/{b['d'][5:7]}" for b in bars[-20:]], "values": [b["f"] for b in bars[-20:]]}
    try:
        held = [a["quantity"] for p in src.portfolio_book()["portfolios"] for a in p["assets"] if a["symbol"] == symbol and a["quantity"] > 0]
        out["held"] = {"clients": len(held), "qty": sum(held), "value": round(sum(held) * q["c"] / 1e6, 3)}
        out["signals"] = [s for s in board.active() if s["symbol"] == symbol]
    except src.SourceError:
        pass
    return out


# ---------- danh mục ----------

def holdings(portfolio: dict, rows: dict) -> list[dict]:
    """Giá trị tính bằng tỷ đồng; giá và giá vốn là nghìn đồng một cổ phiếu. Cách tính theo `buildSummary` của website (portfolio.js)."""
    out, excel = [], (portfolio.get("source") or {}).get("kind") == "daily-excel"
    for a in portfolio["assets"]:
        q, qty, cost = rows.get(a["symbol"]), a.get("quantity") or 0, a.get("avgCost") or 0
        if qty <= 0:
            continue
        fixed = excel and cost >= 1000  # sổ Excel ghi giá vốn bằng đồng ở vài dòng
        cost = cost / 1000 if fixed else cost
        price, pct = (q["c"], round(q["pct"], 2)) if q else (0, 0)
        value = qty * price / 1e6
        out.append({"s": a["symbol"], "qty": qty, "cost": cost, "price": price, "pct": pct if q else None, "value": value,
                    "day": value * pct / 100, "pnl": value - qty * cost / 1e6, "fixed": fixed, "sector": a.get("sector") or ""})
    return sorted(out, key=lambda x: -x["value"])


def totals(items: list[dict]) -> dict:
    value, day, pnl = (sum(x[k] for x in items) for k in ("value", "day", "pnl"))
    spent = value - pnl
    return {"value": value, "day": day, "dayPct": day / (value - day) * 100 if value - day > 0 else 0,
            "pnl": pnl, "pnlPct": pnl / spent * 100 if spent > 0 else None}


def _quality(items: list[dict]) -> dict:
    """Chỗ số liệu của sổ đáng ngờ, để màn hình nói ra thay vì giấu trong tổng lãi lỗ."""
    return {"fixed": sorted({x["s"] for x in items if x["fixed"]}), "unpriced": sorted({x["s"] for x in items if not x["price"]}),
            "odd": sum(x["price"] > 0 and x["cost"] > 3 * x["price"] for x in items),
            "free": sorted({x["s"] for x in items if x["cost"] <= 0})}


def portfolios() -> dict:
    book, pack, icb = src.portfolio_book(), src.quotes(), src.sectors()
    people, total, by_symbol, by_sector = [], [], {}, {}
    for p in book["portfolios"]:
        items = holdings(p, pack["rows"])
        total += items
        people.append({"id": p["id"], "name": p["name"], "owner": p.get("owner") or "", "n": len(items), "symbols": [x["s"] for x in items], **totals(items)})
        for x in items:
            agg = by_symbol.setdefault(x["s"], {"s": x["s"], "value": 0, "clients": 0, "pct": x["pct"], "day": 0})
            agg["value"] += x["value"]
            agg["day"] += x["day"]
            agg["clients"] += 1
            name = x["sector"].capitalize() or icb.get(x["s"], "Khác")
            by_sector[name] = by_sector.get(name, 0) + x["value"]
    people.sort(key=lambda p: -p["value"])
    info = book.get("import") or {}
    return {"at": pack["at"], "bookDate": info.get("bookDate"), "total": totals(total) | {"clients": sum(p["n"] > 0 for p in people)},
            "people": people, "symbols": sorted(by_symbol.values(), key=lambda x: -x["value"])[:20],
            "sectors": sorted(({"name": k, "value": v} for k, v in by_sector.items()), key=lambda x: -x["value"])[:8],
            **_quality(total)}


def risk(value: pd.Series, index: pd.Series) -> dict:
    """Chỉ số rủi ro của chuỗi giá trị danh mục so với VN-Index, theo phiên."""
    r, m = value.pct_change(fill_method=None).dropna(), index.pct_change(fill_method=None)
    both = pd.concat([r, m], axis=1, keys=["p", "m"]).dropna()
    vol, tail = r.std(), np.sort(r.to_numpy())
    beta = both["p"].cov(both["m"]) / both["m"].var() if len(both) > 30 and both["m"].var() else None
    return {"vol": _clean(vol * math.sqrt(YEAR) * 100, 1), "sharpe": _clean((r.mean() - RF / YEAR) / vol * math.sqrt(YEAR)) if vol else None,
            "beta": _clean(beta), "maxdd": _clean((value / value.cummax() - 1).min() * 100, 1),
            "var95": _clean(-np.percentile(tail, 5) * 100, 2) if len(tail) >= 60 else None, "sessions": len(r)}


def portfolio(pid: str) -> dict:
    book, pack, icb = src.portfolio_book(), src.quotes(), src.sectors()
    p = next((p for p in book["portfolios"] if p["id"] == pid), None)
    if not p:
        raise src.SourceError("Không thấy danh mục này")
    items = holdings(p, pack["rows"])
    tot = totals(items)
    for x in items:
        x["weight"] = x["value"] / tot["value"] * 100 if tot["value"] else 0
        x["sector"] = x["sector"].capitalize() or icb.get(x["s"], "Khác")
    groups: dict[str, float] = {}
    for x in items:
        groups[x["sector"]] = groups.get(x["sector"], 0) + x["weight"]
    out = {"at": pack["at"], "bookDate": (book.get("import") or {}).get("bookDate"), "id": pid, "name": p["name"], "owner": p.get("owner") or "",
           "total": tot, "items": items, **_quality(items), "sectors": sorted(({"name": k, "weight": v} for k, v in groups.items()), key=lambda x: -x["weight"])}
    if items:
        try:
            out["history"] = _history(items, pack["rows"])
        except (src.SourceError, ValueError) as exc:
            out["historyError"] = str(exc)
    return out


def _history(items: list[dict], rows: dict) -> dict:
    """Giữ nguyên số cổ phiếu hiện tại rồi nhìn lại một năm. Mã thiếu lịch sử thì bỏ khỏi chuỗi và nêu tên."""
    items = [x for x in items if x["price"]]  # mã đã hết giá không nằm trong tổng thì cũng không nằm trong lịch sử, như website
    days, data = src.eod([x["s"] for x in items], 252)
    prices = pd.DataFrame({s: {d: v[0] for d, v in bars.items()} for s, bars in data.items()}).reindex(days).ffill()
    for s in prices:
        if s in rows:
            prices.loc[days[-1], s] = rows[s]["c"]
    short = [x["s"] for x in items if x["s"] not in prices or prices[x["s"]].isna().sum() > len(days) * .1]
    kept = {x["s"]: x["qty"] / 1e6 for x in items if x["s"] not in short}
    if not kept:
        raise ValueError("Các mã trong danh mục chưa đủ lịch sử giá")
    value = (prices[list(kept)] * pd.Series(kept)).dropna().sum(axis=1)
    bars = {int(b["d"].replace("-", "")): b["c"] for b in src.daily("VNINDEX")}
    index = pd.Series(bars).reindex(value.index).ffill()
    start = index.first_valid_index()
    value, index = value.loc[start:], index.loc[start:]
    step = max(1, len(value) // 120)
    pick = [*range(0, len(value) - 1, step), len(value) - 1]
    return {"labels": [f"{str(d)[6:]}/{str(d)[4:6]}/{str(d)[2:4]}" for d in value.index[pick]],
            "book": [_clean(x) for x in (value / value.iloc[0] * 100).iloc[pick]], "index": [_clean(x) for x in (index / index.iloc[0] * 100).iloc[pick]],
            "short": short, "risk": risk(value, index)}


# ---------- khuyến nghị ----------

def track(signal: dict, bars: list[dict], today: date) -> dict:
    """Theo dấu một khuyến nghị trên nến ngày đã điều chỉnh.

    Chỉ xét từ phiên SAU ngày phát hành. Nến ngày không cho biết thứ tự trong phiên, nên phiên khớp lệnh chưa xét
    chốt, và phiên chạm cả hai mức thì tính là dừng lỗ. Mức giá quy về cùng gốc điều chỉnh với chuỗi giá.
    """
    buy, day = signal["side"] == "BUY", signal["publishedAt"][:10]
    before = [b for b in bars if b["d"] <= day]
    factor = before[-1]["adj"] if before else 1
    entry, stop, target = (signal[k] / factor for k in ("entry", "stop", "target"))
    out = {"state": "wait", "entryDate": None, "exitDate": None, "ret": None, "factor": round(factor, 4), "bars": 0,
           "levels": {"entry": round(entry, 2), "stop": round(stop, 2), "target": round(target, 2)}}
    price = None
    for b in (b for b in bars if b["d"] > day):
        if not out["entryDate"]:
            if (b["l"] <= entry) if buy else (b["h"] >= entry):
                out.update(state="open", entryDate=b["d"])
                price = b["c"]
            continue
        out["bars"] += 1
        price = b["c"]
        if (b["l"] <= stop) if buy else (b["h"] >= stop):
            out.update(state="stop", exitDate=b["d"])
            price = stop
            break
        if (b["h"] >= target) if buy else (b["l"] <= target):
            out.update(state="target", exitDate=b["d"])
            price = target
            break
    if out["entryDate"]:
        out["ret"] = round((price / entry - 1) * (100 if buy else -100), 2)
    start, end = signal.get("windowStart"), signal.get("windowEnd") or signal.get("windowStart")
    out["window"] = None if not start else "before" if today.isoformat() < start else "in" if today.isoformat() <= end else "past"
    return out


def signals(shared_only: bool = False) -> dict:
    pack = src.quotes()
    out, errors = [], []
    for s in board.active(shared_only):
        row = {k: s.get(k) for k in ("signalId", "symbol", "side", "entry", "stop", "target", "riskReward", "thesis", "windowStart", "windowEnd",
                                     "windowNote", "publishedAt", "shared", "from")}
        q = pack["rows"].get(s["symbol"])
        row |= {"price": q["c"] if q else None, "pct": q["pct"] if q else None}
        try:
            row["track"] = track(s, src.daily(s["symbol"]), src.now().date())
        except src.SourceError as exc:
            errors.append(f"{s['symbol']}: {exc}")
        out.append(row)
    closed = [r["track"] for r in out if r.get("track") and r["track"]["state"] in ("stop", "target")]
    return {"at": pack["at"], "items": out, "errors": errors,
            "stats": {"total": len(out), "closed": len(closed), "win": sum(t["state"] == "target" for t in closed),
                      "open": sum(r.get("track", {}).get("state") == "open" for r in out), "wait": sum(r.get("track", {}).get("state") == "wait" for r in out),
                      "avg": _clean(sum(t["ret"] for t in closed) / len(closed)) if closed else None}}


# ---------- quét kỹ thuật ----------

SCANS = [("rsi_up", "RSI vượt lên 30", "up", "Vừa thoát vùng quá bán"), ("ma_up", "Giá cắt lên MA20", "up", "Đóng cửa vượt đường 20 phiên"),
         ("break_up", "Vượt đỉnh 20 phiên", "up", "Đóng cửa cao nhất 20 phiên"), ("vol", "Khối lượng đột biến", "", "Từ 2 lần trung bình 20 phiên"),
         ("rsi_low", "RSI dưới 30", "down", "Đang quá bán"), ("rsi_high", "RSI trên 70", "", "Đang quá mua"),
         ("ma_down", "Giá cắt xuống MA20", "down", "Đóng cửa thủng đường 20 phiên"), ("break_down", "Thủng đáy 20 phiên", "down", "Đóng cửa thấp nhất 20 phiên")]


def scan_frame(close: pd.DataFrame, volume: pd.DataFrame) -> dict[str, list[dict]]:
    """Mỗi điều kiện một danh sách mã, xếp theo giá trị giao dịch của phiên cuối."""
    strength, ma, avg = rsi(close), close.rolling(20).mean(), volume.shift(1).rolling(20).mean()
    hi, lo = close.shift(1).rolling(20).max(), close.shift(1).rolling(20).min()
    c, p, r, rp = close.iloc[-1], close.iloc[-2], strength.iloc[-1], strength.iloc[-2]
    ratio = volume.iloc[-1] / avg.iloc[-1]
    hits = {"rsi_up": (r >= 30) & (rp < 30), "ma_up": (c > ma.iloc[-1]) & (p <= ma.iloc[-2]), "break_up": c > hi.iloc[-1], "vol": ratio >= 2,
            "rsi_low": r < 30, "rsi_high": r > 70, "ma_down": (c < ma.iloc[-1]) & (p >= ma.iloc[-2]), "break_down": c < lo.iloc[-1]}
    value = c * volume.iloc[-1] / 1e6
    return {k: [{"s": s, "c": _clean(c[s]), "pct": _clean((c[s] / p[s] - 1) * 100), "rsi": _clean(r[s], 1), "vol": _clean(ratio[s], 1), "val": _clean(value[s], 1)}
                for s in value[mask].sort_values(ascending=False).index] for k, mask in hits.items()}


def scan() -> dict:
    def load() -> dict:
        pack = src.quotes()
        rows = pack["rows"]
        names = [s for s, q in rows.items() if q["t"] == "STOCK" and q["ex"] in ("HOSE", "HNX")]
        days, data = src.eod(names, 120)
        close = pd.DataFrame({s: {d: v[0] for d, v in b.items()} for s, b in data.items()}).reindex(days)
        volume = pd.DataFrame({s: {d: v[1] for d, v in b.items()} for s, b in data.items()}).reindex(days).fillna(0)
        # Bản ghi cuối trong kho EOD có thể chốt trước ATC, và trong phiên thì chưa có: lấy bảng giá DataPro đè lên phiên hiện tại.
        session = int(src.daily("VNINDEX")[-1]["d"].replace("-", ""))
        for frame, key in ((close, "c"), (volume, "v")):
            frame.loc[session] = pd.Series({s: rows[s][key] for s in frame.columns})
        close = close.sort_index().ffill()
        volume = volume.sort_index()
        value = (close * volume).iloc[-21:-1].mean() / 1e6
        keep = value[(value >= 5) & (close.iloc[-60:].notna().all())].index
        found = scan_frame(close[keep], volume[keep])
        return {"at": pack["at"], "session": str(session), "live": src.in_session(), "universe": len(keep),
                "groups": [{"id": k, "name": n, "tone": t, "hint": h, "items": found[k][:30], "count": len(found[k])} for k, n, t, h in SCANS]}
    return src.cache.get("scan", 300 if src.in_session() else 1800, load)
