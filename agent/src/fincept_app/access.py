"""Quyền xem danh mục của khách: link mời một lần, chủ app duyệt, thu hồi có hiệu lực ngay.

Mỗi quyền nối một tài khoản Telegram với một danh mục. Link mời có thể bị chuyển tiếp nhầm người, nên mở link
mới chỉ là yêu cầu; danh mục chỉ hiện sau khi chủ app thấy tên Telegram và duyệt.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
import unicodedata
from pathlib import Path

from src.fincept_app import sources
from src.quant_app.runner import BadRequest, now

INVITE_S = 7 * 24 * 3600


def tg_user(user: dict) -> str:
    name = " ".join(filter(None, [user.get("first_name"), user.get("last_name")])) or "Không tên"
    return (name + (f" (@{user['username']})" if user.get("username") else ""))[:120]


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _plain(text: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFD", text.lower().replace("đ", "d")) if not unicodedata.combining(c)).split())


def _same(grant: dict, person: dict) -> bool:
    """Cùng một người: trùng số tài khoản và trùng tên. Tên chỉ khác dấu hay hoa thường vẫn tính là trùng, vì sổ mới có thể gõ khác."""
    return grant["account"].strip() == person["account"].strip() and _plain(grant["name"]) == _plain(person["name"])


class Access:
    def __init__(self, folder: Path | None = None) -> None:
        self.path = (folder or sources.DATA) / "access.json"
        self.lock = threading.RLock()
        self.data = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {"invites": {}, "grants": []}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(self.path)

    def _book(self) -> dict[str, dict]:
        return {p["id"]: {"name": p["name"], "account": p.get("owner") or ""} for p in sources.portfolio_book()["portfolios"]}

    def invite(self, pid: str) -> tuple[str, str]:
        """Mã mời dùng một lần, hạn 7 ngày. Chỉ lưu mã băm; tạo mã mới thì mã cũ của danh mục đó hết hiệu lực."""
        person = self._book().get(pid)
        if not person:
            raise BadRequest("Không thấy danh mục này")
        code, expires = secrets.token_urlsafe(24), time.time() + INVITE_S
        with self.lock:
            self.data["invites"] = {k: v for k, v in self.data["invites"].items() if v["pid"] != pid and v["expires"] > time.time()}
            self.data["invites"][_hash(code)] = {"pid": pid, "expires": expires, **person}
            self._save()
        return code, time.strftime("%d/%m/%Y", time.localtime(expires))

    def claim(self, code: str, tg: int, who: str) -> dict | None:
        with self.lock:
            invite = self.data["invites"].pop(_hash(code), None)
            if not invite or invite["expires"] < time.time():
                return None
            self.data["grants"] = [g for g in self.data["grants"] if not (g["tg"] == tg and g["pid"] == invite["pid"])]
            grant = {"id": secrets.token_hex(6), "tg": tg, "who": who, "pid": invite["pid"], "name": invite["name"], "account": invite["account"],
                     "status": "pending", "at": now(), "seen": None}
            self.data["grants"].append(grant)
            self._save()
            return grant

    def _find(self, gid: str) -> dict:
        grant = next((g for g in self.data["grants"] if g["id"] == gid), None)
        if not grant:
            raise BadRequest("Yêu cầu này không còn nữa")
        return grant

    def approve(self, gid: str) -> dict:
        with self.lock:
            grant = self._find(gid)
            grant.update(status="active", at=now())
            self._save()
            return grant

    def revoke(self, gid: str) -> dict:
        with self.lock:
            grant = self._find(gid)
            self.data["grants"].remove(grant)
            self._save()
            return grant

    def grants(self) -> list[dict]:
        return sorted((dict(g) for g in self.data["grants"]), key=lambda g: (g["status"] != "pending", g["name"]))

    def allowed(self, tg: int) -> list[str]:
        """Danh mục khách được xem. Sổ nhập lại mà mã danh mục trỏ sang người khác thì khoá, không đoán."""
        mine = self._active(tg)
        if not mine:
            return []
        book = self._book()
        return [g["pid"] for g in mine if g["pid"] in book and _same(g, book[g["pid"]])]

    def _active(self, tg: int) -> list[dict]:
        return [g for g in self.data["grants"] if g["tg"] == tg and g["status"] == "active"]

    def enters(self, tg: int) -> bool:
        """Được vào app. Khách bán hết nên vắng mặt trong sổ mới thì vẫn vào, chỉ không có danh mục nào để xem."""
        book = self._book()
        return any(g["pid"] not in book or _same(g, book[g["pid"]]) for g in self._active(tg))

    def touch(self, tg: int) -> None:
        with self.lock:
            for g in self.data["grants"]:
                if g["tg"] == tg:
                    g["seen"] = now()
            self._save()
