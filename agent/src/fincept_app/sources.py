"""Đọc dữ liệu cho FinceptTerminal: DataPro, kho của website Fincept (chỉ đọc) và RSS.

Website Fincept (VN Bridge, cổng 6390) đòi đăng nhập cho gần hết API. App này chạy cùng máy nên đọc thẳng
các kho file của nó ở chế độ chỉ đọc, không tạo phiên đăng nhập và không ghi gì vào đó.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import os
import re
import sqlite3
import threading
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[2]
REPO = AGENT_DIR.parent
DATA = AGENT_DIR / ".fincept_app"
FINCEPT = Path(os.getenv("FINCEPT_ROOT") or Path.home() / "AppData/Roaming/Open Design/namespaces/release-stable-win"
               "/data/projects/brand-fincept-5ec234")
TENANT = "tenant-fincept"
DATAPRO = os.getenv("DATAPRO_URL", "http://localhost:6789")
VN = timezone(timedelta(hours=7))
INDICES = {"VNINDEX": "VN-Index", "VN30INDEX": "VN30", "HNXINDEX": "HNX-Index", "UPCOMINDEX": "UPCoM", "VN30F1M": "VN30F1M"}
# Tên ICB cấp 2 đúng như website dùng: bảng hệ số vĩ mô của nó nhận ngành theo chữ trong tên.
SECTORS = {"0500": "Dầu khí", "1300": "Hóa chất", "1700": "Tài nguyên Cơ bản", "2300": "Xây dựng và Vật liệu", "2700": "Hàng & Dịch vụ Công nghiệp",
           "3300": "Ô tô và phụ tùng", "3500": "Thực phẩm và đồ uống", "3700": "Hàng cá nhân & Gia dụng", "4500": "Y tế", "5300": "Bán lẻ",
           "5500": "Truyền thông", "5700": "Du lịch và Giải trí", "6500": "Viễn thông", "7500": "Điện, nước & xăng dầu khí đốt", "8300": "Ngân hàng",
           "8500": "Bảo hiểm", "8600": "Bất động sản", "8700": "Dịch vụ tài chính", "9500": "Công nghệ Thông tin"}
WORLD = {"Chỉ số thế giới": {"G-SPX": "S&P 500", "G-IXIC": "Nasdaq", "G-DJI": "Dow Jones", "G-N225": "Nikkei 225", "G-HSI": "Hang Seng",
                             "G-SSEC": "Shanghai", "G-KS11": "KOSPI", "G-GDAXI": "DAX", "G-FTSE": "FTSE 100"},
         "Hàng hoá": {"G-XAUUSD": "Vàng", "G-XAGUSD": "Bạc", "G-OIL": "Dầu WTI", "G-BOIL": "Dầu Brent", "G-GAS": "Khí tự nhiên",
                      "G-COPPER": "Đồng", "G-RC": "Cà phê Robusta", "G-SUGAR": "Đường"},
         "Tiền tệ & crypto": {"G-USDVND": "USD/VND", "G-USDX": "DXY", "G-EURUSD": "EUR/USD", "G-USDJPY": "USD/JPY", "G-USDCNY": "USD/CNY",
                              "G-BTCUSD": "Bitcoin", "G-ETHUSD": "Ethereum"}}


class SourceError(RuntimeError):
    """Nguồn không trả số. Thông báo viết cho người dùng đọc."""


def now() -> datetime:
    return datetime.now(VN)


def locked(exc: BaseException) -> bool:
    """Ổ chứa dữ liệu website đang bị BitLocker khoá (FVE_E_LOCKED_VOLUME)."""
    return isinstance(exc, OSError) and (getattr(exc, "winerror", None) or 0) & 0xFFFFFFFF == 0x80310000


HOLIDAYS = {(1, 1), (30, 4), (1, 5), (2, 9)}  # nghỉ theo dương lịch; ngày nghỉ khác nhận ra khi bảng giá không có phiên mới


def in_session(at: datetime | None = None) -> bool:
    at = at or now()
    return at.weekday() < 5 and (at.day, at.month) not in HOLIDAYS and 9 <= at.hour < 15


def lunch(at: datetime | None = None) -> bool:
    """Nghỉ trưa 11:30 tới 13:00. Vẫn tính là trong phiên, để app tự cập nhật tiếp khi mở lại."""
    at = at or now()
    return in_session(at) and (11, 30) <= (at.hour, at.minute) < (13, 0)


def market_open() -> bool:
    """Đang trong phiên thật. Tết và ngày nghỉ bù không có trong `HOLIDAYS`: tới 9:30 mà VN-Index chưa có nến hôm nay là ngày nghỉ."""
    at = now()
    if not in_session(at) or (at.hour, at.minute) < (9, 30):
        return in_session(at)

    def load() -> bool:
        cache.forget("minute:VNINDEX")
        bars = intraday("VNINDEX")
        return bool(bars) and bars[-1]["day"] == at.date().isoformat()
    try:
        return cache.get(f"open:{at.date()}", 600, load)
    except SourceError:
        return True


# ---------- bộ nhớ đệm: có số cũ thì trả ngay rồi làm mới ở nền ----------

class Cache:
    def __init__(self) -> None:
        self.items: dict[str, tuple[float, object]] = {}
        self.locks: dict[str, threading.Lock] = {}
        self.guard = threading.Lock()

    def get(self, key: str, ttl: float, make: Callable):
        with self.guard:
            lock = self.locks.setdefault(key, threading.Lock())
            hit = self.items.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        if hit:
            if lock.acquire(blocking=False):
                threading.Thread(target=self._refresh, args=(key, make, lock), daemon=True).start()
            return hit[1]
        with lock:
            hit = self.items.get(key)
            if not hit:
                self.items[key] = hit = (time.time(), make())
            return hit[1]

    def forget(self, *keys: str) -> None:
        """Lần đọc sau phải lấy số mới, không trả số cũ."""
        for key in keys:
            self.items.pop(key, None)

    def _refresh(self, key: str, make: Callable, lock: threading.Lock) -> None:
        try:
            self.items[key] = (time.time(), make())
        except Exception as exc:  # giữ số cũ; tuổi của số hiện ở giao diện
            print(f"Làm mới {key.split(':')[0]} lỗi: {type(exc).__name__}", flush=True)
        finally:
            lock.release()


cache = Cache()


# ---------- DataPro ----------

_gate = threading.Lock()


def datapro(path: str, timeout: float = 30) -> list[dict]:
    """DataPro chỉ phục vụ một yêu cầu một lúc, và còn ứng dụng khác cùng hỏi: bận thì đợi rồi hỏi lại."""
    with _gate:
        for wait in (.5, 1, 1.5, 2, 3, 4, 0):
            try:
                with urllib.request.urlopen(DATAPRO + path, timeout=timeout) as res:
                    text = res.read().decode("utf-8", "replace")
            except OSError as exc:
                raise SourceError("Không nối được DataPro trên máy") from exc
            if not text.startswith("Server busy"):
                return list(csv.DictReader(io.StringIO(text)))
            time.sleep(wait)
    raise SourceError("DataPro đang bận, thử lại sau ít giây")


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _quote(r: dict) -> dict:
    ref, close, kind = _num(r["REF_PX"]), _num(r["CLOSE_PX"]), r["TYPE"]
    # GTGD: cổ phiếu và ETF là nghìn đồng, chỉ số là triệu đồng. Loại khác chưa kiểm được thang nên bỏ trống.
    scale = {"STOCK": 1e6, "ETF": 1e6, "IDX": 1e3}.get(kind)
    return {"s": r["SYMBOL"], "n": r["NAME"].strip(), "ex": {"HSX": "HOSE"}.get(r["EXCHANGE"], r["EXCHANGE"]), "t": kind,
            "ref": ref, "o": _num(r["OPEN_PX"]), "h": _num(r["HIGH_PX"]), "l": _num(r["LOW_PX"]), "c": close,
            "chg": round(close - ref, 4) if ref else 0, "pct": round((close / ref - 1) * 100, 2) if ref and close else 0,
            "v": _num(r["VOL"]), "val": round(_num(r["VAL"]) / scale, 3) if scale else None,
            "cap": round(_num(r["SHARES_OUT"]) * close / 1e6, 1), "so": _num(r["SHARES_OUT"]),
            "eps": _num(r["EPS"]), "bv": _num(r["BOOK_VALUE_PS"]), "roe": _num(r["RETURN_ON_EQUITY"]) * 100}


def _load_quotes() -> dict:
    rows = {q["s"]: q for q in map(_quote, datapro("/api/symbols", 60)) if q["c"]}
    if len(rows) < 500:
        raise SourceError("DataPro trả bảng giá thiếu")
    pack = {"at": now().isoformat(timespec="seconds"), "rows": rows}
    DATA.mkdir(exist_ok=True)
    tmp = DATA / f"quotes.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(pack, ensure_ascii=False), "utf-8")
    try:
        os.replace(tmp, DATA / "quotes.json")
    except PermissionError:
        tmp.unlink(missing_ok=True)
    return pack


def quotes() -> dict:
    """{'at': giờ lấy, 'rows': {mã: bảng giá}}. Khởi động lúc DataPro bận thì dùng bản lưu gần nhất."""
    def first() -> dict:
        saved = DATA / "quotes.json"
        if saved.exists() and time.time() - saved.stat().st_mtime < 60:
            return json.loads(saved.read_text("utf-8"))
        try:
            return _load_quotes()
        except SourceError:
            if saved.exists():
                return json.loads(saved.read_text("utf-8"))
            raise
    return cache.get("quotes", 12 if in_session() else 120, first)


def _day(r: dict) -> date:
    return datetime.fromtimestamp(int(r["TRADING_TIME"]), timezone.utc).date()


def daily(symbol: str, days: int = 420) -> list[dict]:
    """Nến ngày đã điều chỉnh, cũ tới mới. `adj` là hệ số điều chỉnh của phiên đó."""
    def load() -> list[dict]:
        since = int(datetime.now(timezone.utc).timestamp()) - days * 86400
        out = []
        for r in datapro(f"/api/data/daily/{symbol}/{since}/0/1"):
            if _num(r["CLOSE_PX"]):
                out.append({"d": _day(r).isoformat(), "o": _num(r["OPEN_PX"]), "h": _num(r["HIGH_PX"]), "l": _num(r["LOW_PX"]),
                            "c": _num(r["CLOSE_PX"]), "v": _num(r["VOL"]), "adj": _num(r["ADJ_RATE"]) or 1,
                            # khối ngoại: nghìn đồng, đổi ra tỷ
                            "f": round((_num(r["FRN_BUY_VAL"]) - _num(r["FRN_SELL_VAL"])) / 1e6, 3)})
        return out
    return cache.get(f"daily:{symbol}:{days}", 300 if in_session() else 1800, load)


def intraday(symbol: str) -> list[dict]:
    """Nến 5 phút của phiên gần nhất, giờ Việt Nam."""
    def load() -> list[dict]:
        shift = 7 * 3600 if symbol.startswith("G-") else 0  # sàn VN ghi sẵn giờ địa phương, nhóm GLOBE ghi UTC
        since = int(time.time()) - 6 * 86400
        rows = [(datetime.fromtimestamp(int(r["TRADING_TIME"]) + shift, timezone.utc), _num(r["CLOSE_PX"]))
                for r in datapro(f"/api/data/minute/{symbol}/{since}/0/1") if _num(r["CLOSE_PX"])]
        last = rows[-1][0].date() if rows else None
        return [{"d": t.strftime("%H:%M"), "c": c, "day": last.isoformat()} for t, c in rows if t.date() == last]
    return cache.get(f"minute:{symbol}", 60 if in_session() else 1800, load)


def sectors() -> dict[str, str]:
    def load() -> dict[str, str]:
        with open(AGENT_DIR / "data/vn_reference/icb_classification.csv", encoding="utf-8-sig") as fh:
            return {r["symbol"]: SECTORS.get(r["icb_code_lv2"].zfill(4), r["icb_name_lv2"]) for r in csv.DictReader(fh)}
    return cache.get("icb", 86400, load)


# ---------- kho của website Fincept, chỉ đọc ----------

def _db(rel: str) -> sqlite3.Connection:
    path = FINCEPT / rel
    if not path.exists():
        raise SourceError(f"Không thấy kho {Path(rel).name} của website Fincept")
    return sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)


def book_version() -> str:
    """Đổi ngay khi website ghi sổ mới (nhập Excel, sửa danh mục)."""
    try:
        with closing(_db(f"data/nexus/{TENANT}/events.sqlite3")) as db:
            if seq := db.execute("SELECT MAX(seq) FROM portfolio_outbox").fetchone()[0]:
                return f"o{seq}"
    except (SourceError, sqlite3.Error):
        pass
    path = FINCEPT / f"data/tenants/{TENANT}/portfolio-store.json"
    if not path.exists():
        raise SourceError("Không thấy sổ Portfolio của website Fincept")
    return f"f{path.stat().st_mtime_ns}"


_book: tuple[str, dict] = ("", {})


def portfolio_book() -> dict:
    """Sổ Portfolio của website, luôn là bản mới nhất: bản cuối trong outbox, không có thì file JSON."""
    global _book
    version = book_version()
    if _book[0] == version:
        return _book[1]
    if version[0] == "o":
        with closing(_db(f"data/nexus/{TENANT}/events.sqlite3")) as db:
            book = json.loads(db.execute("SELECT body FROM portfolio_outbox WHERE seq=?", (int(version[1:]),)).fetchone()[0])
    else:
        book = json.loads((FINCEPT / f"data/tenants/{TENANT}/portfolio-store.json").read_text("utf-8"))
    _book = (version, book)
    return book


def published_signals() -> list[dict]:
    def load() -> list[dict]:
        with closing(_db("data/auth/fincept-auth.sqlite3")) as db:
            rows = db.execute("SELECT value_json FROM tenant_state WHERE tenant_id=? AND namespace='trading-signals' "
                              "ORDER BY updated_at DESC", (TENANT,)).fetchall()
        return [json.loads(r[0]) for r in rows]
    return cache.get("signals", 30, load)


def god_eyes(days: int = 14, fresh: int = 10) -> dict:
    """Cảnh báo HIGH, MEDIUM gần đây. Số quan sát cũ hơn `fresh` ngày thì bỏ, vì nguồn vnstock của website đã ngừng."""
    def load() -> dict:
        at = datetime.now(timezone.utc)
        with closing(_db(f"data/god-eyes/{TENANT}/god_eyes.sqlite3")) as db:
            rows = db.execute("SELECT domain,severity,last_seen,payload FROM signals WHERE severity IN ('HIGH','MEDIUM') AND "
                              "state!='RETIRED' AND last_seen>? ORDER BY last_seen DESC LIMIT 800",
                              ((at - timedelta(days=days)).isoformat(),)).fetchall()
        out, seen, stale = [], set(), 0
        for domain, severity, last, raw in rows:
            p = json.loads(raw)
            key = p.get("entity"), p.get("indicator")
            if key in seen:
                continue
            seen.add(key)
            when = str(p.get("latestAt") or last)
            if when[:10] < (at - timedelta(days=fresh)).date().isoformat():
                stale += 1
                continue
            entity = str(p.get("entity") or "")
            out.append({"domain": domain, "severity": severity, "at": when, "symbol": entity if re.fullmatch(r"[A-Z0-9]{3}", entity) else "",
                        "title": str(p.get("indicator") or p.get("framework") or ""), "direction": p.get("direction") or "",
                        "summary": str(p.get("summary") or ""), "latest": p.get("latest"), "unit": p.get("unit") or ("%" if p.get("transform") == "pct" else ""),
                        "rule": p.get("rule") or "", "state": p.get("ruleState") or "", "source": p.get("source") or "Fincept"})
        return {"items": out[:80], "stale": stale}
    return cache.get("godeyes", 60, load)


def bulletin_days() -> list[str]:
    root = FINCEPT / f"data/news-bulletin/{TENANT}"
    return sorted((p.parent.name for p in root.glob("????-??-??/bulletin.json")), reverse=True)


def bulletin(day: str | None = None) -> dict:
    days = bulletin_days()
    if not days or (day and day not in days):
        raise SourceError("Chưa có bản tin cho ngày này")
    day = day or days[0]
    path = FINCEPT / f"data/news-bulletin/{TENANT}/{day}/bulletin.json"
    return cache.get(f"bulletin:{day}", 120, lambda: json.loads(path.read_text("utf-8")))


def market_view(day: str) -> dict | None:
    """Bài nhận định thị trường đăng đúng ngày `day`. Website lấy sẵn lúc 07:30; chưa có thì gọi chính hàm lấy bài của website."""
    def fits(v: dict | None) -> bool:
        return bool(v and v.get("paragraphs") and str(v.get("published"))[:10] == day and str(v.get("url")).startswith("https://"))
    try:
        kept = bulletin(day).get("view")
    except SourceError:
        kept = None
    if fits(kept):
        return kept
    spec = importlib.util.spec_from_file_location("fincept_market_view", FINCEPT / "server/market_view.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    got = mod.fetch()  # lỗi mạng thì trả {"error": ...}
    return got if fits(got) else None


def bulletin_html(day: str) -> str:
    if day not in bulletin_days():
        raise SourceError("Chưa có bản tin cho ngày này")
    return (FINCEPT / f"data/news-bulletin/{TENANT}/{day}/xsigma.html").read_text("utf-8")


def market_close() -> dict:
    """Bản chốt phiên gần nhất của website: khối ngoại theo mã và độ rộng."""
    files = sorted((FINCEPT / "data/market-close").glob("????-??-??.json"))
    return json.loads(files[-1].read_text("utf-8")) if files else {}


def eod(symbols: list[str], sessions: int = 260) -> tuple[list[int], dict[str, dict[int, tuple[float, float]]]]:
    """Giá đóng cửa điều chỉnh và khối lượng từ kho EOD của website: (các phiên, {mã: {phiên: (giá, KL)}})."""
    with closing(_db("data/market/eod.sqlite3")) as db:
        days = [r[0] for r in db.execute("SELECT d FROM bars WHERE symbol='FPT' ORDER BY d DESC LIMIT ?", (sessions,))][::-1]
        out: dict[str, dict[int, tuple[float, float]]] = {}
        for i in range(0, len(symbols), 500):
            part = symbols[i:i + 500]
            for s, d, c, v in db.execute(f"SELECT symbol,d,close,volume FROM bars WHERE d>=? AND symbol IN ({','.join('?' * len(part))})",
                                         (days[0], *part)):
                out.setdefault(s, {})[d] = (c, v)
    return days, out


# ---------- tin tức ----------

KINDS = {"nganh": "Thị trường", "doanh_nghiep": "Doanh nghiệp", "vi_mo": "Vĩ mô"}
# Viết hoa ba chữ nhưng trong tít báo hầu như không phải mã cổ phiếu.
NOT_TICKERS = {"CEO", "GDP", "CPI", "USD", "FDI", "ETF", "FED", "WTO", "IMF", "VND", "EUR", "BOT", "ODA", "TNT", "NĐT", "USA", "TPP", "AFC", "PMI", "OTC", "PCE"}


def tickers(text: str, known: set[str]) -> list[str]:
    text = re.sub(r"\bTP\.? ?HCM\b", "", text, flags=re.I)  # thành phố, không phải mã HCM
    return [t for t in dict.fromkeys(re.findall(r"(?<!\w)[A-Z][A-Z0-9]{2}(?!\w)", text)) if t in known and t not in NOT_TICKERS][:6]


def site_feeds() -> dict[str, dict]:
    """Các nguồn đang bật ở thẻ News của website: {địa chỉ: nguồn}."""
    path = FINCEPT / f"data/news-bulletin/{TENANT}/feeds.json"
    try:
        rows = json.loads(path.read_text("utf-8"))["feeds"]
    except (OSError, ValueError, KeyError):
        return {}
    return {f["url"]: f for f in rows if str(f.get("url", "")).startswith("https://")}


def news() -> dict:
    def load() -> dict:
        from vndata import news as feeds
        have = {f["url"] for f in feeds.VN_FEEDS.values()}
        site = {url: f for url, f in site_feeds().items() if url not in have}

        def one(ident: str) -> tuple[list[dict], str]:
            try:
                return feeds.rss([ident], hours=48, limit=40, timeout=12).to_dict("records"), ""
            except Exception as exc:
                return [], site[ident]["name"] if ident in site else ident
        with ThreadPoolExecutor(8) as pool:
            parts = list(pool.map(one, [*feeds.VN_FEEDS, *site]))
        try:
            known = {s for s, q in quotes()["rows"].items() if q["t"] == "STOCK"}
        except SourceError:
            known = set()
        items, seen = [], set()
        for r in (r for rows, _ in parts for r in rows):
            if r["link"] in seen or not r["link"].startswith(("http://", "https://")):
                continue
            seen.add(r["link"])
            if f := site.get(r["feed"]):
                r |= {"site": f["source"], "kind": {"ECO": "vi_mo", "EARN": "doanh_nghiep"}.get(f.get("category"), "nganh")}
            when = r["published_at"]
            ok = when is not None and when == when  # NaT không bằng chính nó
            items.append({"title": r["title"], "url": r["link"], "site": r["site"], "kind": KINDS.get(r["kind"], "Khác"),
                          "summary": re.sub(r"\s+", " ", r["summary"]).strip(), "at": when.astimezone(VN).isoformat(timespec="minutes") if ok else "",
                          "tickers": tickers(r["title"], known)})
        if not items:
            raise SourceError("Không báo nào trả tin")
        items.sort(key=lambda x: x["at"], reverse=True)
        return {"at": now().isoformat(timespec="seconds"), "items": items, "failed": [e for _, e in parts if e]}
    return cache.get("news", 60, load)  # app hỏi lại mỗi phút khi thẻ News đang mở
