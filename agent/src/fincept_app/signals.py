"""Khuyến nghị trong app: chủ app đăng thẳng ở đây, và khuyến nghị mới đăng trên website cũng tự hiện.

Khuyến nghị cũ của website (trước lần chạy đầu của module này) không hiện nữa; kho của website giữ nguyên. Mỗi khuyến nghị có
lựa chọn ai được xem: mặc định chỉ chủ app, bật thì khách cũng thấy.
"""

from __future__ import annotations

import json
import re
import secrets
import threading

from src.fincept_app import sources as src
from src.quant_app.runner import BadRequest

_lock = threading.RLock()


def _load() -> dict:
    path = src.DATA / "signals.json"
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    data = {"since": src.now().isoformat(timespec="seconds"), "own": [], "shared": [], "removed": []}
    _save(data)
    return data


def _save(data: dict) -> None:
    src.DATA.mkdir(exist_ok=True, parents=True)
    tmp = src.DATA / "signals.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(src.DATA / "signals.json")


def active(shared_only: bool = False) -> list[dict]:
    with _lock:
        data = _load()
    try:
        site = [s for s in src.published_signals() if s["publishedAt"] >= data["since"]]
    except (src.SourceError, src.sqlite3.Error):
        site = []
    rows = [s | {"from": "app"} for s in data["own"]] + [s | {"from": "website"} for s in site]
    rows = [s | {"shared": s["signalId"] in data["shared"]} for s in rows if s["signalId"] not in data["removed"]]
    return sorted((s for s in rows if s["shared"] or not shared_only), key=lambda s: s["publishedAt"], reverse=True)


def post(symbol: str, side: str, entry: float, stop: float, target: float, thesis: str, start: str, end: str, shared: bool) -> str:
    symbol = symbol.strip().upper()
    q = src.quotes()["rows"].get(symbol)
    if not q or q["t"] not in ("STOCK", "ETF"):
        raise BadRequest(f"Không có mã {symbol or 'này'} trong bảng giá")
    if side not in ("BUY", "SELL"):
        raise BadRequest("Chọn Mua hoặc Bán")
    if min(entry, stop, target) <= 0:
        raise BadRequest("Nhập đủ giá vào, dừng lỗ và mục tiêu")
    if not (stop < entry < target if side == "BUY" else target < entry < stop):
        raise BadRequest("Lệnh mua cần dừng lỗ < giá vào < mục tiêu" if side == "BUY" else "Lệnh bán cần mục tiêu < giá vào < dừng lỗ")
    if not .5 < entry / q["c"] < 2:  # hay gặp nhất: gõ 18500 thay vì 18,5
        raise BadRequest(f"Giá vào cách giá hiện tại ({q['c']:g}) quá xa. Giá tính bằng nghìn đồng")
    if any(d and not re.fullmatch(r"\d{4}-\d\d-\d\d", d) for d in (start, end)) or start and end and end < start:
        raise BadRequest("Khoảng thời gian không hợp lệ")
    signal = {"schema": "fincept-published-signal/v1", "signalId": "app-" + secrets.token_hex(8), "symbol": symbol, "side": side, "entry": entry, "stop": stop,
              "target": target, "riskReward": round(abs(target - entry) / abs(entry - stop), 4), "thesis": thesis.strip()[:1000], "windowStart": start or None,
              "windowEnd": end or None, "windowNote": "", "status": "PUBLISHED", "publishedAt": src.now().isoformat(timespec="seconds"), "source": "DataPro"}
    with _lock:
        data = _load()
        data["own"].append(signal)
        if shared:
            data["shared"].append(signal["signalId"])
        _save(data)
    return signal["signalId"]


def _change(sid: str, key: str, on: bool) -> None:
    with _lock:
        if sid not in {s["signalId"] for s in active()}:
            raise BadRequest("Không thấy khuyến nghị này")
        data = _load()
        data[key] = [x for x in data[key] if x != sid] + ([sid] if on else [])
        _save(data)


def share(sid: str, on: bool) -> None:
    _change(sid, "shared", on)


def remove(sid: str) -> None:
    """Gỡ khỏi app. Bản ghi vẫn nằm trong file để tra lại."""
    _change(sid, "removed", True)
