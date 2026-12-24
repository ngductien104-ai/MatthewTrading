"""Bàn Portfolio của website trong mini app.

Màn hình và phép tính là chính mã nguồn của website, đọc tại chỗ từ thư mục của nó, chạy ở chế độ chỉ xem mà website đã có sẵn
cho file HTML gửi khách. Module này chỉ lo phần website lấy từ máy chủ: sổ của một khách, bảng giá, lịch sử giá, vĩ mô. IPS có màn hình riêng (ips.py).
"""

from __future__ import annotations

import csv
import importlib.util
import json
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from src.fincept_app import own
from src.fincept_app import sources as src

FILES = {f"app/{name}": "text/javascript" for name in (
    "core/feed.js", "core/ui.js", "core/chart.js", "core/portfolio-engine.js", "core/ips-engine.js", "core/etf-analytics-engine.js",
    "modules/portfolio-views.js", "modules/portfolio.js")}
FILES |= {"app/core/tokens.css": "text/css", "app/core/terminal.css": "text/css", "fonts/fonts.css": "text/css"}
FILES |= {f"fonts/ibm-plex-mono-{w}.woff2": "font/woff2" for w in (400, 600, 700)}
BARS = 1300  # website xin đúng ngần này phiên
NOTES = {"fvn.goals.v1", "fvn.customIndices.v1", "fvn.port.prefs.v1"}  # thứ người xem tự tạo; website để trong trình duyệt
MAX_NOTES = 200_000


def site_file(path: str) -> tuple[Path, str] | None:
    return (src.FINCEPT / path, FILES[path]) if path in FILES else None


def find(pid: str) -> dict:
    p = own.find(pid) or next((p for p in src.portfolio_book()["portfolios"] if p["id"] == pid), None)
    if not p:
        raise src.SourceError("Không thấy danh mục này")
    return p


def _row(q: dict) -> dict:
    """Bảng giá theo tên trường và cách làm tròn của website (pack_quote trong vn_bridge.py)."""
    c, ref = q["c"], q["ref"]
    return {"s": q["s"], "n": q["n"], "ex": {"HOSE": "HSX"}.get(q["ex"], q["ex"]), "ty": q["t"], "ref": ref, "o": q["o"], "h": q["h"], "l": q["l"], "c": c,
            "chg": round(c - ref, 2), "pct": round((c - ref) / ref * 100, 2) if ref else 0, "v": q["v"], "so": q["so"], "cap": round(q["so"] * c),
            "eps": q["eps"], "bvps": q["bv"], "pe": round(c / q["eps"], 2) if q["eps"] > 0 else 0, "pb": round(c / q["bv"], 2) if q["bv"] > 0 else 0,
            "roe": q["roe"] / 100}


def quotes(pid: str) -> list[dict]:
    rows = src.quotes()["rows"]
    return [_row(rows[s]) for s in sorted({a["symbol"] for a in find(pid)["assets"]} | {"VNINDEX"}) if s in rows]


def _histories(symbols: set[str]) -> dict:
    """Lịch sử gửi kèm lúc mở để không hiện số tính dở. Trục ngày trùng VN-Index thì bỏ, khung tự điền; mã kho không có thì khung hỏi sau."""
    try:
        index = daily("VNINDEX")
        have = {s: h for s in sorted(symbols - {"VNINDEX"}) if (h := _stored(s))}
    except (src.SourceError, sqlite3.Error):
        return {}
    return {"VNINDEX": index} | {s: h if h["t"] != index["t"] else {k: v for k, v in h.items() if k != "t"} for s, h in have.items()}


def bundle(pid: str) -> dict:
    """Mọi thứ khung cần để mở đúng một danh mục, không kèm tên hay số lượng khách khác."""
    pack, icb, person = src.quotes(), src.sectors(), find(pid)
    rows, want = pack["rows"], {a["symbol"] for a in person["assets"]} | {"VNINDEX"}
    # Tên tệp sổ tổng ở lại máy; loại nguồn thì cần để website quy đổi giá vốn.
    book = [{**person, "source": {"kind": (person.get("source") or {}).get("kind")}}]
    return {"store": {"schema": "fincept-portfolio/v1", "portfolios": book, "activeId": pid}, "sectors": {s: icb[s].upper() for s in want if s in icb},
            "snapshot": {"meta": {"generated": pack["at"], "source": "DataPro"}, "indices": [_row(rows["VNINDEX"])] if "VNINDEX" in rows else [],
                         "equities": [_row(rows[s]) for s in sorted(want) if s in rows and rows[s]["t"] != "ETF" and s != "VNINDEX"],
                         "etfs": [_row(q) for q in rows.values() if q["t"] == "ETF"], "derivatives": [], "warrants": [],
                         "history": _histories({a["symbol"] for a in person["assets"] if (a.get("quantity") or 0) > 0})}}


def _day(t: int) -> int:
    return int(time.strftime("%Y%m%d", time.gmtime(t + 7 * 3600)))


def _stored(symbol: str) -> dict | None:
    """Lịch sử từ kho EOD của website, phiên mới nhất lấy ở bảng giá. DataPro chỉ trả lời từng mã một nên danh mục 64 mã mất hơn nửa phút.

    Đo 23/12/2026 trên 50 mã: kho trùng DataPro mọi phiên trừ phiên đang chạy. Trả None khi kho thiếu phiên hoặc giá phiên trước
    lệch tham chiếu hôm nay (vừa chốt quyền, kho chưa điều chỉnh lại); khi đó hỏi thẳng DataPro.
    """
    pack = src.quotes()
    q = pack["rows"].get(symbol)
    if pack["at"][:10] != src.now().date().isoformat() or not q or not q["ref"] or not q["c"] or symbol == "VNINDEX":
        return None
    clock = {_day(t): t for t in daily("VNINDEX")["t"]}
    last, before = sorted(clock)[-1], sorted(clock)[-2]
    with closing(src._db("data/market/eod.sqlite3")) as db:
        bars = dict(db.execute("SELECT d,close FROM bars WHERE symbol=? AND close>0 ORDER BY d", (symbol,)))
    slack = .03 if q["ex"] == "UPCOM" else .002  # tham chiếu UPCOM là giá bình quân, không phải giá đóng cửa
    if before not in bars or abs(bars[before] / q["ref"] - 1) > slack:
        return None
    if q["v"] or last not in bars:
        bars[last] = q["c"]
    days = sorted(bars)[-BARS:]
    stamp = lambda d: clock.get(d) or int(datetime.strptime(str(d), "%Y%m%d").replace(tzinfo=timezone.utc).timestamp())  # noqa: E731
    return {"t": [stamp(d) for d in days], "c": [round(bars[d], 2) for d in days],
            "meta": {"source": "DataPro", "interval": "1d", "requestedBars": BARS, "returnedBars": len(days)}}


def daily(symbol: str) -> dict:
    """Nến ngày đúng như `daily()` của website: 1300 phiên cuối có giá, làm tròn 2 số lẻ. Chỉ gửi ngày và giá đóng cửa vì bộ tính chỉ dùng hai cột đó."""
    if kept := _stored(symbol):
        return kept

    def load() -> dict:
        since = int(time.time()) - 2000 * 86400  # dư 1300 phiên; mã nghỉ giao dịch lâu thì hỏi lại từ đầu
        rows = [r for r in src.datapro(f"/api/data/daily/{symbol}/{since}/0/1", 90) if src._num(r["CLOSE_PX"])]
        if len(rows) < BARS:
            rows = [r for r in src.datapro(f"/api/data/daily/{symbol}/0/0/1", 90) if src._num(r["CLOSE_PX"])]
        rows = rows[-BARS:]
        return {"t": [int(src._num(r["TRADING_TIME"])) for r in rows], "c": [round(src._num(r["CLOSE_PX"]), 2) for r in rows],
                "meta": {"source": "DataPro", "interval": "1d", "requestedBars": BARS, "returnedBars": len(rows)}}
    # Khoá theo ngày: bộ nhớ đệm trả bản cũ trong lúc nạp lại, mà bản hôm qua thì thiếu một phiên.
    return src.cache.get(f"desk:{symbol}:{src.now().date()}", 60, load)


def _ratios() -> dict[str, dict]:
    with open(src.AGENT_DIR / "data/vn_reference/valuation_ratios.csv", encoding="utf-8") as fh:
        return {r["symbol"]: r for r in csv.DictReader(fh)}


def valuation(symbol: str) -> dict:
    """P/E, P/B của VNDIRECT tại ngày chụp, nhân với mức giá đã đổi từ ngày đó (giá điều chỉnh nên chia tách không làm sai).

    Website lấy hai số này từ vnstock, nay đã ngừng. Không dùng EPS của DataPro: TCB ra P/E 4,7 trong khi VNDIRECT 7,2 (đo 23/12/2026).
    """
    r = src.cache.get("desk-ratios", 3600, _ratios).get(symbol)
    if not r:
        raise src.SourceError("VNDIRECT không có P/E, P/B của mã này")
    bars, day = daily(symbol), datetime.fromisoformat(r["report_date"]).replace(tzinfo=timezone.utc).timestamp() + 86400
    then = next((c for t, c in zip(reversed(bars["t"]), reversed(bars["c"])) if t < day), None)
    if not then:
        raise src.SourceError("Chưa đủ lịch sử giá")
    move = bars["c"][-1] / then
    return {"symbol": symbol, "asOf": r["report_date"], "source": "VNDIRECT", "metrics": {k: float(r[k]) * move if r[k] else None for k in ("pe", "pb")}}


def macro(series: str) -> dict:
    """Số vĩ mô website lưu từ công bố chính thức. Các chuỗi còn lại website lấy qua vnstock, nay đã ngừng."""
    def load() -> dict:
        spec = importlib.util.spec_from_file_location("fincept_macro_official", src.FINCEPT / "server/risk_macro_official.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.RELEASES
    rows = src.cache.get("desk-macro", 3600, load).get(series) or []
    if not rows:
        return {"status": "UNAVAILABLE", "data": [], "provenance": {}}
    last = rows[-1]
    return {"status": "OFFICIAL", "data": rows, "provenance": {"source": last["_official"]["source"], "asOf": last["publishedAt"], "freshness": "CÔNG BỐ " + last["publishedAt"]}}


# ---------- mục tiêu, chỉ số riêng, lựa chọn màn hình của từng người xem ----------

class Notes:
    """Lưu trên máy chủ app, không để lại gì trong điện thoại."""

    def __init__(self, folder: Path) -> None:
        self.path, self.lock = folder / "desk.sqlite3", threading.Lock()
        folder.mkdir(exist_ok=True, parents=True)
        with closing(self._db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS notes(uid INTEGER, pid TEXT, key TEXT, value TEXT, PRIMARY KEY(uid,pid,key))")

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def read(self, uid: int, pid: str) -> dict[str, str]:
        with closing(self._db()) as db:
            return dict(db.execute("SELECT key,value FROM notes WHERE uid=? AND pid=?", (uid, pid)))

    def write(self, uid: int, pid: str, key: str, value: str) -> bool:
        if key not in NOTES or len(value) > MAX_NOTES:
            return False
        with self.lock, closing(self._db()) as db, db:
            db.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?,?)", (uid, pid, key, value))
        return True
