"""Xsigma Chat: khách nhắn cho chủ app, chủ app tự trả lời và gửi kèm báo cáo, biểu đồ, danh mục.

Mỗi khách một phòng, một file. Không có AI nào tự trả lời ở đây. Báo cáo gửi đi là bản chụp lúc gửi, nên khách không chạm vào kho QuantTrading;
biểu đồ và danh mục chỉ lưu mã, app của người xem tự lấy số mới theo quyền của họ.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

from src.fincept_app import sources
from src.quant_app import runner
from src.quant_app.runner import BadRequest, now

LENGTH = {"client": 4000, "master": 40_000}  # chủ app dán được cả một bài phân tích
PER_MINUTE, MAX_ITEMS, PAGE = 10, 5, 200
WATCHING_S, REMIND_S = 20, 600


def _run(run_id: str) -> dict:
    path = runner.DATA / "runs" / run_id / "run.json"
    if not re.fullmatch(r"[\w-]+", run_id) or not path.exists():
        raise BadRequest("Không thấy phiên QuantTrading này")
    return json.loads(path.read_text("utf-8"))


def report(run_id: str, step_id: str) -> dict:
    """Một báo cáo đã xong trong kho QuantTrading."""
    run = _run(run_id)
    step = next((s for s in run["steps"] if s["id"] == step_id and s["status"] == "done"), None)
    path = runner.DATA / "runs" / run_id / step_id / "report.md"
    if not step or not path.exists():
        raise BadRequest("Báo cáo này chưa xong")
    return {"title": run["subject"] or run["title"], "by": step["role"], "at": step["ended"] or run["created"], "text": path.read_text("utf-8")}


def reports() -> list[dict]:
    """Báo cáo cuối của các phiên đã xong, mới nhất trước."""
    out = []
    for path in sorted((runner.DATA / "runs").glob("*/run.json"), reverse=True)[:40]:
        run = json.loads(path.read_text("utf-8"))
        if run["status"] == "done":
            step = runner.finals(run)[-1]
            out.append({"run": run["id"], "step": step["id"], "title": run["subject"] or run["title"], "by": f"{run['title']}, {step['role']}", "at": run["ended"] or run["created"]})
    return out


class Rooms:
    """`side` là "client" hoặc "master". `on_message(uid, side)` chạy khi người kia cần được nhắc."""

    def __init__(self, folder: Path | None = None, on_message: Callable[[int, str], None] = lambda uid, side: None) -> None:
        self.dir = (folder or sources.DATA) / "xchat"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.on_message, self.lock = on_message, threading.RLock()
        self.seen: dict[tuple[int, str], float] = {}
        self.told: dict[tuple[int, str], float] = {}
        self.rooms = {int(p.stem): json.loads(p.read_text("utf-8")) for p in self.dir.glob("*.json")}

    def _save(self, uid: int) -> None:
        tmp = self.dir / f"{uid}.tmp"
        tmp.write_text(json.dumps(self.rooms[uid], ensure_ascii=False), "utf-8")
        for i in range(5):
            try:
                tmp.replace(self.dir / f"{uid}.json")
                return
            except PermissionError:  # phần mềm diệt virus đang giữ file
                time.sleep(.1 * (i + 1))
        raise BadRequest("Máy chưa lưu được tin, thử lại giúp em")

    def _room(self, uid: int) -> dict:
        return self.rooms.get(uid) or {"who": "", "messages": [], "read": {"client": 0, "master": 0}}

    def unread(self, uid: int, side: str) -> int:
        room = self._room(uid)
        return sum(m["from"] != side and m["n"] > room["read"][side] and not m.get("gone") for m in room["messages"])

    def last(self, uid: int) -> dict | None:
        return next((m for m in reversed(self._room(uid)["messages"]) if not m.get("gone")), None)

    def read(self, uid: int, side: str, after: int = 0) -> dict:
        """Tin sau `after`. Mở phòng là đã đọc tới tin cuối."""
        with self.lock:
            room = self._room(uid)
            self.seen[uid, side] = time.time()
            top = room["messages"][-1]["n"] if room["messages"] else 0
            if room["read"][side] < top:
                room["read"][side] = top
                self._save(uid)
            other = "client" if side == "master" else "master"
            return {"messages": [m for m in room["messages"][-PAGE:] if m["n"] > after], "gone": [m["n"] for m in room["messages"] if m.get("gone")], "seen": room["read"][other]}

    def send(self, uid: int, side: str, who: str, text: str, items: list[dict]) -> None:
        text = text.strip()
        if not text and not items:
            raise BadRequest("Chưa có nội dung")
        if len(text) > LENGTH[side]:
            raise BadRequest(f"Tin dài quá {LENGTH[side]:,} ký tự, chia làm nhiều tin giúp em".replace(",", "."))
        if len(items) > MAX_ITEMS:
            raise BadRequest(f"Mỗi tin gửi kèm tối đa {MAX_ITEMS} mục")
        with self.lock:
            room = self.rooms.setdefault(uid, self._room(uid))
            if side == "client" and sum(m["from"] == side and m["ts"] > time.time() - 60 for m in room["messages"][-PER_MINUTE:]) >= PER_MINUTE:
                raise BadRequest("Anh/chị nhắn hơi nhanh, đợi một phút giúp em")
            room["who"] = who
            n = room["messages"][-1]["n"] + 1 if room["messages"] else 1
            room["messages"].append({"n": n, "from": side, "text": text, "at": now(), "ts": time.time(), "items": [self._keep(uid, x) for x in items]})
            room["read"][side] = n
            self._save(uid)
            other = "client" if side == "master" else "master"
            t, seen, told = time.time(), self.seen.get((uid, other), 0), self.told.get((uid, other), 0)
            remind = t - seen > WATCHING_S and (seen > told or t - told > REMIND_S)  # đang mở phòng thì khỏi nhắc; chưa đọc thì không nhắc dồn
            if remind:
                self.told[uid, other] = t
        if remind:
            threading.Thread(target=self.on_message, args=(uid, other), daemon=True).start()

    def _keep(self, uid: int, item: dict) -> dict:
        if item["kind"] != "report":
            return item
        rid = secrets.token_hex(8)
        folder = self.dir / str(uid)
        folder.mkdir(exist_ok=True)
        (folder / f"{rid}.json").write_text(json.dumps(item, ensure_ascii=False), "utf-8")
        return {"kind": "report", "id": rid, "title": item["title"], "by": item["by"]}

    def report(self, uid: int, rid: str) -> dict:
        path = self.dir / str(uid) / f"{rid}.json"
        if not re.fullmatch(r"[0-9a-f]{16}", rid) or not path.exists():
            raise BadRequest("Báo cáo này không còn nữa")
        return json.loads(path.read_text("utf-8"))

    def recall(self, uid: int, n: int) -> None:
        """Chủ app gửi nhầm: xoá hẳn nội dung và báo cáo kèm theo, chỉ để lại dấu đã thu hồi."""
        with self.lock:
            m = next((m for m in self._room(uid)["messages"] if m["n"] == n and m["from"] == "master"), None)
            if not m:
                raise BadRequest("Không thấy tin này")
            for x in m["items"]:
                if x["kind"] == "report":
                    (self.dir / str(uid) / f"{x['id']}.json").unlink(missing_ok=True)
            m.update(text="", items=[], gone=True)
            self._save(uid)
