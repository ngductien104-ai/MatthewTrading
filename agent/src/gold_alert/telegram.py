"""Gọi Telegram Bot API. Không bao giờ để token lọt vào log."""

from __future__ import annotations

import json
import time

import requests

KEYBOARD = {
    "keyboard": [
        ["🔻 Canh RSI xuống 70", "🔺 Canh RSI lên 30"],
        ["📋 Đang canh", "📊 Trạng thái"],
        ["📜 Tín hiệu gần đây", "🔕 Tắt 1 giờ", "🔔 Bật lại"],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}


class TelegramError(RuntimeError):
    pass


class Bot:
    def __init__(self, token: str) -> None:
        self._base = f"https://api.telegram.org/bot{token}/"

    def call(self, method: str, http_timeout: float = 20, files: dict | None = None, **data):
        try:
            resp = requests.post(self._base + method, data=data, files=files, timeout=http_timeout)
            body = resp.json()
        except (requests.RequestException, ValueError) as exc:
            # Thông báo lỗi của requests chứa URL có token, nên chỉ giữ tên lỗi.
            raise TelegramError(f"{method}: {type(exc).__name__}") from None
        if not body.get("ok"):
            err = TelegramError(f"{method}: {body.get('error_code')} {body.get('description')}")
            err.retry_after = body.get("parameters", {}).get("retry_after")
            raise err
        return body["result"]

    def updates(self, offset: int) -> list[dict]:
        """Chờ tin nhắn mới tối đa 25 giây."""
        return self.call("getUpdates", 35, offset=offset, timeout=25)

    def send(self, chat_id: int, text: str, photo: bytes | None = None, attempts: int = 6,
             markup: dict | None = None) -> None:
        """Gửi tin, thử lại khi mạng rớt."""
        data = {"chat_id": chat_id, "parse_mode": "HTML", "reply_markup": json.dumps(markup or KEYBOARD)}
        for i in range(attempts):
            try:
                if photo:
                    self.call("sendPhoto", 40, files={"photo": ("gold.png", photo)}, caption=text, **data)
                else:
                    self.call("sendMessage", text=text, **data)
                return
            except TelegramError as exc:
                if i == attempts - 1:
                    raise
                time.sleep(getattr(exc, "retry_after", None) or 2 ** i)

    def edit(self, chat_id: int, message_id: int, text: str, markup: dict) -> None:
        """Thay nội dung tin có nút bấm, để cả quá trình chọn nằm gọn trong một tin."""
        self.call("editMessageText", chat_id=chat_id, message_id=message_id, text=text,
                  parse_mode="HTML", reply_markup=json.dumps(markup))
