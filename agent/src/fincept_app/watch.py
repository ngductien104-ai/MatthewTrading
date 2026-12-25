"""Canh hai mini app và báo chủ app qua Telegram khi có thứ ngừng chạy. Windows Task Scheduler gọi 5 phút một lần.

Hỏng hai lượt liền mới báo, chạy lại thì báo thêm một tin. Máy tắt thì không ai gửi được tin; khi máy bật lại, tin báo máy đã nghỉ
từ lúc nào chỉ gửi nếu khoảng đó dính giờ giao dịch. Tin không chứa số liệu hay tên khách.

Chạy: python -m src.fincept_app.watch
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

from src.fincept_app import sources
from src.gold_alert.telegram import Bot, TelegramError

STATE = sources.DATA / "watch.json"
GAP = timedelta(minutes=15)


def answers(url: str, **kw) -> bool:
    try:
        with httpx.Client(timeout=15, trust_env=False) as web:
            return web.get(url, **kw).status_code == 200
    except httpx.HTTPError:
        return False


def outside(url: str) -> bool | None:
    """Mở địa chỉ công khai như khách mở; None là máy đang mất mạng. Hỏi tên miền ở ngoài vì trên máy này Tailscale trả địa chỉ nội bộ."""
    host = urlsplit(url).hostname
    try:
        found = httpx.get("https://cloudflare-dns.com/dns-query", params={"name": host, "type": "A"}, headers={"accept": "application/dns-json"}, timeout=15).json()
    except (httpx.HTTPError, ValueError):
        return None
    ip = next((a["data"] for a in found.get("Answer", []) if a["type"] == 1), None)
    return bool(ip) and answers(url.replace(host, ip, 1).rstrip("/") + "/", headers={"Host": urlsplit(url).netloc}, extensions={"sni_hostname": host})


def working(at: datetime) -> bool:
    return at.weekday() < 5 and (at.day, at.month) not in sources.HOLIDAYS and (8, 15) <= (at.hour, at.minute) < (15, 30)


def unlocked() -> bool:
    try:
        return sources.FINCEPT.exists()
    except OSError:
        return False


def look(at: datetime) -> dict[str, bool | None]:
    out = {"FinceptTerminal": answers("http://127.0.0.1:8830/"), "QuantTrading": answers("http://127.0.0.1:8820/"),
           "Ổ chứa sổ khách (thường do BitLocker chưa mở khoá)": unlocked()}
    for name, key in (("Đường vào FinceptTerminal từ Internet", "FINCEPT_PUBLIC_URL"), ("Đường vào QuantTrading từ Internet", "QUANT_PUBLIC_URL")):
        if url := os.getenv(key, "").strip():
            out[name] = outside(url)
    if working(at):
        out["DataPro (nguồn giá)"] = answers(sources.DATAPRO + "/api/ping")
    return out


def step(state: dict, seen: dict[str, bool | None], at: datetime) -> tuple[dict, list[str]]:
    """(trạng thái mới, các tin cần gửi)."""
    bad, told, news = dict(state.get("bad", {})), list(state.get("told", [])), []
    last = datetime.fromisoformat(state["at"]) if state.get("at") else at
    if at - last > GAP and any(working(last + timedelta(minutes=m)) for m in range(5, int((at - last).total_seconds() // 60), 5)):
        news.append(f"💤 Máy tắt hoặc ngủ từ {last:%H:%M %d/%m} đến {at:%H:%M %d/%m}. Trong lúc đó khách không vào được app.")
    for name, ok in seen.items():
        if ok is None:
            continue
        bad[name] = 0 if ok else bad.get(name, 0) + 1
        if bad[name] >= 2 and name not in told:
            told.append(name)
            news.append(f"🔴 {name} không dùng được. Anh kiểm tra máy tính giúp em.")
        elif ok and name in told:
            told.remove(name)
            news.append(f"🟢 {name} đã chạy lại.")
    return {"at": at.isoformat(timespec="seconds"), "bad": {k: v for k, v in bad.items() if v}, "told": told}, news


def main() -> None:
    load_dotenv(sources.AGENT_DIR / ".env")
    try:
        state = json.loads(STATE.read_text("utf-8"))
    except (OSError, ValueError):
        state = {}
    at = sources.now()
    state, news = step(state, look(at), at)
    if news:
        try:
            Bot(os.environ["FINCEPT_TELEGRAM_TOKEN"]).send(int(os.getenv("FINCEPT_OWNER_ID") or os.environ["QUANT_OWNER_ID"]), "\n".join(news), attempts=2, markup={"remove_keyboard": True})
        except TelegramError:
            return  # chưa gửi được thì chưa ghi, lượt sau báo lại
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), "utf-8")
    tmp.replace(STATE)


if __name__ == "__main__":
    main()
