"""Danh mục khách mới tự nhập trong app.

Nằm riêng trong kho của app, không ghi vào sổ của website, nên không lẫn vào tổng của khách thật. Mã danh mục là `me-<id Telegram>`:
mỗi tài khoản Telegram đúng một danh mục, và chỉ người đó cùng chủ app mở được.
"""

from __future__ import annotations

import json
import re

from src.fincept_app import sources as src
from src.quant_app.runner import BadRequest

MAX_ROWS = 60


def pid(uid: int) -> str:
    return f"me-{uid}"


def is_own(ident: str) -> bool:
    return re.fullmatch(r"me-\d+", ident) is not None


def folder(uid: int | str):
    return src.DATA / "clients" / str(int(uid))


def find(ident: str) -> dict | None:
    """Danh mục tự nhập, cùng khuôn với một danh mục trong sổ. Chưa nhập gì thì là danh mục rỗng."""
    if not is_own(ident):
        return None
    path = folder(ident[3:]) / "portfolio.json"
    saved = json.loads(path.read_text("utf-8")) if path.exists() else {"assets": [], "updated": None}
    return {"id": ident, "name": "Danh mục của tôi", "owner": "", "currency": "VND", "source": {"kind": "self"}, "transactions": [],  # màn hình của website bỏ qua sổ không có mục giao dịch
            "createdAt": saved["updated"], "updatedAt": saved["updated"], **saved}


def save(uid: int, rows: list[dict]) -> dict:
    """Ghi đè cả danh mục. Giá vốn tính bằng nghìn đồng; gõ bằng đồng (từ 1.000 trở lên) thì tự đổi."""
    if len(rows) > MAX_ROWS:
        raise BadRequest(f"Tối đa {MAX_ROWS} mã")
    known, icb, assets = src.quotes()["rows"], src.sectors(), {}
    for r in rows:
        symbol, qty, cost = r["symbol"].strip().upper(), r["quantity"], r["cost"]
        q = known.get(symbol)
        if not q or q["t"] not in ("STOCK", "ETF"):
            raise BadRequest(f"Không có cổ phiếu hay ETF nào mã {symbol[:12] or '(để trống)'}")
        if symbol in assets:
            raise BadRequest(f"Mã {symbol} bị nhập hai lần, hãy gộp lại một dòng")
        if not 0 < qty <= 1e9 or qty != int(qty):
            raise BadRequest(f"Số lượng của {symbol} chưa đúng")
        cost = cost / 1000 if cost >= 1000 else cost
        if not 0 <= cost < 1000:
            raise BadRequest(f"Giá vốn của {symbol} chưa đúng. Tính bằng nghìn đồng, ví dụ 25,5")
        assets[symbol] = {"symbol": symbol, "quantity": int(qty), "avgCost": round(cost, 4), "sector": icb.get(symbol, "")}
    path = folder(uid) / "portfolio.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"assets": list(assets.values()), "updated": src.now().isoformat(timespec="seconds")}, ensure_ascii=False), "utf-8")
    tmp.replace(path)
    return find(pid(uid))
