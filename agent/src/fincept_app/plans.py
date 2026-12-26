"""Gói dùng thẻ Dự Báo của khách: miễn phí 1 tháng kể từ câu hỏi đầu tiên, sau đó cần gói Pro do chủ app bật tay.

App không thu tiền. Lưu theo tài khoản Telegram, tách khỏi quyền vào app, nên thu hồi rồi mời lại không được thêm một tháng miễn phí.
"""

from __future__ import annotations

import calendar
import json
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path

from src.fincept_app import sources
from src.quant_app.runner import BadRequest, now

MONTHS = (1, 3, 6, 12)


def later(day: date, months: int) -> date:
    y, m = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(y, m + 1, min(day.day, calendar.monthrange(y, m + 1)[1]))


class Plans:
    def __init__(self, folder: Path | None = None, today: Callable[[], date] = date.today) -> None:
        self.path, self.today, self.lock = (folder or sources.DATA) / "plans.json", today, threading.RLock()
        self.data: dict[str, dict] = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}

    def _put(self, tg: int, **values) -> None:
        self.data[str(tg)] = self.data.get(str(tg), {}) | values
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1), "utf-8")
        tmp.replace(self.path)

    def state(self, tg: int) -> dict:
        """kind: new (chưa hỏi câu nào), trial, pro, over. `until` là ngày cuối còn dùng được."""
        row, today = self.data.get(str(tg), {}), self.today()
        free = later(date.fromisoformat(row["start"]), 1) if row.get("start") else None
        paid = date.fromisoformat(row["pro"]) if row.get("pro") else None
        if paid and paid >= today:
            kind, until = "pro", paid
        elif not free:
            kind, until = "new", None
        else:
            kind, until = "trial" if free >= today else "over", max(free, paid or free)
        return {"kind": kind, "until": until and until.isoformat(), "left": max(0, (until - today).days) if until else None,
                "asked": row.get("asked"), "was_pro": bool(paid)}

    def check(self, tg: int) -> None:
        s = self.state(tg)
        if s["kind"] == "over":
            raise BadRequest(("Gói Pro" if s["was_pro"] else "Tháng dùng thử miễn phí") + " đã hết. Anh/chị nâng cấp Pro để tiếp tục dùng Dự báo.")

    def begin(self, tg: int) -> None:
        with self.lock:
            if not self.data.get(str(tg), {}).get("start"):
                self._put(tg, start=self.today().isoformat())

    def ask(self, tg: int) -> bool:
        """Khách xin nâng cấp. True nếu cần báo chủ app: mỗi ngày báo một lần."""
        with self.lock:
            fresh = (self.data.get(str(tg), {}).get("asked") or "")[:10] != self.today().isoformat()
            if fresh:
                self._put(tg, asked=self.today().isoformat() + now()[10:])
            return fresh

    def set_pro(self, tg: int, months: int) -> dict:
        """Cộng thêm số tháng, nối sau phần còn lại (kể cả tháng miễn phí). 0 là tắt Pro ngay."""
        if months not in (0, *MONTHS):
            raise BadRequest("Số tháng không hợp lệ")
        with self.lock:
            if months:
                self.begin(tg)
                s = self.state(tg)
                base = date.fromisoformat(s["until"]) if s["kind"] in ("trial", "pro") else self.today()
                self._put(tg, pro=later(base, months).isoformat(), asked=None)
            else:
                self._put(tg, pro=None)
            return self.state(tg)
