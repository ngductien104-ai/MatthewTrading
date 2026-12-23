"""Xác thực initData của Telegram Mini App.

App này điều khiển Claude có quyền chạy lệnh trên máy, và URL của nó nằm trên
Internet. Vì vậy mọi lệnh gọi API đều phải mang initData do Telegram ký bằng
token của bot, và người ký phải đúng là chủ app.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

MAX_AGE_S = 24 * 3600


def sign(fields: dict[str, str], token: str) -> str:
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()


def user_id(init_data: str, token: str, now: float | None = None) -> int | None:
    """Trả id người dùng nếu chữ ký đúng và còn hạn, ngược lại None."""
    try:
        fields = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        given = fields.pop("hash")
        if not hmac.compare_digest(sign(fields, token).encode(), given.encode()):
            return None
        age = (now or time.time()) - int(fields["auth_date"])
        if not -300 <= age <= MAX_AGE_S:
            return None
        return int(json.loads(fields["user"])["id"])
    except (KeyError, ValueError, TypeError):
        return None
