"""Mã hoá đầu cuối giữa Mini App trên điện thoại và máy chủ này.

HTTPS qua Cloudflare được mở ra ở máy chủ của Cloudflare, nên ở đó danh mục khách và initData đọc được. Lớp này mã hoá
thêm một lần bên trong HTTPS: ECDH P-256, HKDF-SHA256, AES-256-GCM, mỗi chiều một khoá.

Khoá công khai của máy chủ đi theo địa chỉ trong nút của bot (`?k=`), tức là qua Telegram, không lấy từ đường hầm: nếu
lấy từ đường hầm thì bên đứng giữa đổi được khoá. Khoá riêng chỉ nằm trong bộ nhớ và thay mỗi lần app khởi động.

Gói đi: khoá công khai của app (65 byte), iv (12), dữ liệu mã hoá. Gói về: iv (12), dữ liệu mã hoá, gắn với iv của gói đi.
Bên trong: độ dài phần đầu (4 byte), phần đầu JSON, thân.
"""

from __future__ import annotations

import base64
import json
import os
from functools import lru_cache

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

INFO = b"fincept-v1"
MAX_BYTES = 26 * 1024 * 1024  # file đính kèm 25 MB cộng phần đầu
RAW = (serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def pack(head: dict, body: bytes) -> bytes:
    raw = json.dumps(head, ensure_ascii=False).encode()
    return len(raw).to_bytes(4, "big") + raw + body


def unpack(data: bytes) -> tuple[dict, bytes]:
    n = int.from_bytes(data[:4], "big")
    return json.loads(data[4:4 + n]), data[4 + n:]


def keys(private, peer: bytes, client: bytes, server: bytes) -> tuple[AESGCM, AESGCM]:
    """(khoá chiều đi, khoá chiều về)."""
    shared = private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), peer))
    raw = HKDF(hashes.SHA256(), 64, salt=None, info=INFO + client + server).derive(shared)
    return AESGCM(raw[:32]), AESGCM(raw[32:])


class Sealed:
    """Lớp ngoài cùng: trang tĩnh đi thẳng, mọi số liệu chỉ ra vào qua gói mã hoá ở `/box`."""

    def __init__(self, app) -> None:
        self.app, self.private = app, ec.generate_private_key(ec.SECP256R1())
        self.public = self.private.public_key().public_bytes(*RAW)
        self.key = base64.urlsafe_b64encode(self.public).rstrip(b"=").decode()
        self.inner = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://app", timeout=120)
        self.keys = lru_cache(maxsize=2000)(lambda client: keys(self.private, client, client, self.public))
        self.used: set[bytes] = set()  # gói POST đã nhận: gửi lại nguyên gói cũ thì bị từ chối

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] == "/box" and scope["method"] == "POST":
            return await (await self.open(Request(scope, receive)))(scope, receive, send)
        if "/api/" in scope["path"]:
            return await JSONResponse({"detail": "Không có đường dẫn này"}, 404)(scope, receive, send)
        await self.app(scope, receive, send)

    async def open(self, request: Request) -> Response:
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_BYTES:
                return JSONResponse({"detail": "File quá lớn"}, 413)
        client, iv, sealed = bytes(data[:65]), bytes(data[65:77]), bytes(data[77:])
        try:
            come, back = self.keys(client)
            head, body = unpack(come.decrypt(iv, sealed, None))
            method, path, auth = head["method"], head["path"], str(head["auth"])
        except (InvalidTag, ValueError, KeyError, TypeError):
            return JSONResponse({"detail": "App trên máy đã khởi động lại nên khoá đã đổi. Đóng cửa sổ này rồi mở lại bằng nút trong bot"}, 409)
        if method not in ("GET", "POST") or not path.startswith(("/api/", "/quant/api/")):
            return JSONResponse({"detail": "Không có đường dẫn này"}, 404)
        if method == "POST":
            if client + iv in self.used:
                return JSONResponse({"detail": "Gói này đã được xử lý"}, 409)
            self.used.add(client + iv)
        res = await self.inner.request(method, path, content=body, headers={"Authorization": auth, "Content-Type": "application/json"})
        if res.status_code in (401, 403):
            self.used.discard(client + iv)  # người lạ không làm đầy được bộ nhớ
        new = os.urandom(12)
        reply = pack({"status": res.status_code, "type": res.headers.get("content-type", "")}, res.content)
        return Response(new + back.encrypt(new, reply, iv), media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
