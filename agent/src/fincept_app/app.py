"""Máy chủ FinceptTerminal: API cho Mini App, cầu sang QuantTrading, bot Telegram và đường hầm HTTPS.

Quyền: chủ app xem tất cả. Khách đã được duyệt chỉ xem thị trường, tin tức và danh mục của chính họ. Một đường API mới
mặc định chỉ dành cho chủ app (`guard`); muốn mở cho khách phải ghi rõ `member`. Mọi số liệu ra Internet đều qua lớp mã hoá `seal.py`.

Chạy: python -m src.fincept_app.app   (hoặc bấm đúp FinceptTerminal.bat)
"""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.fincept_app import analytics, sources
from src.fincept_app.access import Access, tg_user
from src.fincept_app.chat import Chats
from src.fincept_app.seal import Sealed
from src.gold_alert.telegram import TelegramError
from src.quant_app import app as quant
from src.quant_app import auth
from src.quant_app.runner import MAX_FILE_BYTES, BadRequest

PORT = 8830
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'none'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; connect-src 'self'; img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'none'; "
       "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org")


class Ask(BaseModel):
    text: str
    chat: str | None = None
    model: str = "sonnet"
    effort: str = "low"
    screen: str = ""


def signed(token: str, owner: int) -> str:
    """initData cho QuantTrading: cùng chủ, ký bằng token bot của app đó."""
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": owner})}
    return urlencode(fields | {"hash": auth.sign(fields, token)})


def create_app(chats: Chats, access: Access, token: str, owner: int, quant_token: str = "", telegram=None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def who(authorization: str = Header("")) -> int:
        """Id Telegram của người gọi: chủ app hoặc khách đang có quyền."""
        uid = auth.user_id(authorization.removeprefix("tma "), token)
        if uid is None:
            raise HTTPException(401, "Phiên đã hết hạn. Hãy đóng app rồi mở lại từ bot Telegram")
        if uid != owner and not access.allowed(uid):
            raise HTTPException(403, "Tài khoản Telegram này chưa được cấp quyền. Hãy dùng link mời do chuyên viên tư vấn gửi")
        return uid

    def check(uid: int = Depends(who)) -> None:
        if uid != owner:
            raise HTTPException(403, "Mục này chỉ dành cho chủ app")

    guard, member = [Depends(check)], [Depends(who)]

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        # File tĩnh được giữ lại nhưng luôn hỏi xem có bản mới; số liệu thì không lưu.
        response.headers["Cache-Control"] = "no-cache" if "/static/" in request.url.path else "no-store"
        return response

    @app.exception_handler(sources.SourceError)
    async def source_error(_, exc):
        return JSONResponse({"detail": str(exc)}, 503)

    @app.exception_handler(BadRequest)
    async def bad(_, exc):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/quant/")
    def quant_page():
        """Trang QuantTrading nguyên bản; chỉ thay SDK Telegram bằng cầu nối sang cửa sổ cha."""
        page = (quant.STATIC / "index.html").read_text("utf-8")
        page = page.replace("https://telegram.org/js/telegram-web-app.js", "/static/quant-shim.js")
        return HTMLResponse(page.replace("</head>", '<link rel="stylesheet" href="/static/quant.css">\n</head>'))

    app.mount("/quant/static", StaticFiles(directory=quant.STATIC))
    app.mount("/static", StaticFiles(directory=STATIC))

    # ---------- số liệu ----------

    @app.get("/api/overview", dependencies=member)
    def overview():
        return analytics.overview()

    @app.get("/api/outlook", dependencies=member)
    def outlook():
        b = sources.bulletin()
        return {"date": b["date"], "outlook": b.get("outlook"), "view": b.get("view")}

    @app.get("/api/symbols", dependencies=member)
    def symbols():
        return [[q["s"], q["n"]] for q in sources.quotes()["rows"].values() if q["t"] in ("STOCK", "ETF", "IDX", "DRVX") and q["ex"] != "INDUST"
                or q["s"].startswith("G-")]

    def known(symbol: str) -> str:
        if symbol not in sources.quotes()["rows"]:
            raise HTTPException(404, "Không có mã này")
        return symbol

    @app.get("/api/symbol/{symbol}")
    def symbol_page(symbol: str, uid: int = Depends(who)):
        page = analytics.symbol_page(known(symbol))
        if uid != owner:  # khách khác đang giữ gì là chuyện của riêng họ
            page.pop("held", None)
            page.pop("signals", None)
        return page

    @app.get("/api/chart/{symbol}", dependencies=member)
    def chart(symbol: str, span: str = "3M"):
        return analytics.chart(known(symbol), span)

    @app.get("/api/news", dependencies=member)
    def news():
        return sources.news()

    @app.get("/api/bulletin", dependencies=member)
    def bulletin(day: str | None = None):
        b = sources.bulletin(day)
        return {k: b.get(k) for k in ("date", "generatedAt", "table", "outlook", "view", "news", "calendar")} | {"days": sources.bulletin_days()[:30]}

    @app.get("/api/bulletin/{day}/html", dependencies=member)
    def bulletin_html(day: str):
        return {"html": sources.bulletin_html(day)}

    @app.get("/api/portfolios", dependencies=guard)
    def portfolios():
        return analytics.portfolios()

    @app.get("/api/portfolio/{pid}")
    def portfolio(pid: str, uid: int = Depends(who)):
        if uid != owner and pid not in access.allowed(uid):
            raise HTTPException(404, "Không thấy danh mục này")
        return analytics.portfolio(pid)

    # ---------- quyền xem ----------

    @app.get("/api/me")
    def me(uid: int = Depends(who)):
        if uid == owner:
            return {"role": "master", "pending": sum(g["status"] == "pending" for g in access.grants())}
        access.touch(uid)
        return {"role": "client", "portfolios": access.allowed(uid)}

    @app.get("/api/access", dependencies=guard)
    def list_access():
        return access.grants()

    @app.post("/api/access/invite/{pid}", dependencies=guard)
    def invite(pid: str):
        if not telegram or not telegram.username:
            raise BadRequest("Chưa nối được bot Telegram, thử lại sau ít giây")
        code, expires = access.invite(pid)
        return {"link": f"https://t.me/{telegram.username}?start={code}", "expires": expires}

    @app.post("/api/access/{gid}/approve", dependencies=guard)
    def approve(gid: str):
        grant = access.approve(gid)
        if telegram:
            telegram.welcome(grant)
        return access.grants()

    @app.post("/api/access/{gid}/revoke", dependencies=guard)
    def revoke(gid: str):
        grant = access.revoke(gid)
        if telegram and not access.allowed(grant["tg"]):
            telegram.hide_menu(grant["tg"])
        return access.grants()

    @app.get("/api/signals", dependencies=guard)
    def signals():
        return analytics.signals()

    @app.get("/api/scan", dependencies=guard)
    def scan():
        return analytics.scan()

    @app.get("/api/alerts", dependencies=guard)
    def alerts():
        return sources.god_eyes()

    # ---------- AI Chat: hỏi vòng thay cho SSE vì Cloudflare quick tunnel không chuyển SSE ----------

    def shown(chat: dict) -> dict:
        return {"id": chat["id"], "title": chat["title"], "messages": [
            {k: m.get(k) for k in ("role", "status", "error", "at", "steps", "model")}
            | ({"html": quant.MARKDOWN.render(m["text"])} if m["role"] == "claude" else {"text": m["text"]}) for m in chat["messages"]]}

    @app.get("/api/chats", dependencies=guard)
    def list_chats():
        return chats.list()

    @app.post("/api/chats", dependencies=guard)
    def ask(body: Ask):
        return shown(chats.send(body.chat, body.text, body.model, body.effort, body.screen))

    @app.get("/api/chats/{cid}", dependencies=guard)
    def get_chat(cid: str, last: bool = False):
        out = shown(chats.get(cid))
        if last:
            out["messages"] = out["messages"][-1:]
        return out

    @app.post("/api/chats/{cid}/stop", dependencies=guard)
    def stop_chat(cid: str):
        chats.stop(cid)
        return {}

    @app.post("/api/chats/{cid}/delete", dependencies=guard)
    def delete_chat(cid: str):
        chats.delete(cid)
        return {}

    # ---------- cầu sang QuantTrading: một engine duy nhất, hai app cùng thấy các phiên ----------

    client = httpx.AsyncClient(base_url=f"http://127.0.0.1:{quant.PORT}", timeout=90, trust_env=False)

    @app.api_route("/quant/api/{path:path}", methods=["GET", "POST"], dependencies=guard)
    async def quant_api(path: str, request: Request):
        if int(request.headers.get("content-length") or 0) > MAX_FILE_BYTES + 1024:
            raise HTTPException(413, "File quá lớn")
        if not re.fullmatch(r"[\w./-]+", path) or ".." in path:
            raise HTTPException(404, "Không có đường dẫn này")
        body = await request.body()
        try:
            res = await client.request(request.method, f"/api/{path}", params=dict(request.query_params), content=body,
                                       headers={"Authorization": "tma " + signed(quant_token, owner), "Content-Type": "application/json"})
        except httpx.HTTPError:
            raise HTTPException(503, "QuantTrading chưa chạy trên máy. Hãy mở QuantTrading.bat rồi thử lại") from None
        return Response(res.content, res.status_code, media_type=res.headers.get("content-type"))

    return app


class Telegram(quant.Telegram):
    NAME = "FinceptTerminal"
    HELLO = "Thị trường, tin tức, danh mục, tín hiệu, QuantTrading và AI Chat nằm trong app. Bấm nút bên dưới để mở."

    def __init__(self, token: str, owner: int, access: Access) -> None:
        super().__init__(token, owner)
        self.access, self.username, self.key = access, "", ""

    def link(self, query: str = "") -> str:
        """Khoá công khai đi cùng địa chỉ, qua Telegram, để app biết chắc đang nói chuyện với đúng máy này."""
        return f"{self.url}/?k={self.key}{query}"

    def set_menu(self) -> None:
        super().set_menu()
        self.username = self.username or self.bot.call("getMe")["username"]
        for uid in {g["tg"] for g in self.access.grants() if g["status"] == "active"}:
            self.client_menu(uid)

    def client_menu(self, uid: int) -> None:
        try:
            self.bot.call("setChatMenuButton", chat_id=uid, menu_button=json.dumps(
                {"type": "web_app", "text": "Danh mục", "web_app": {"url": self.link()}}))
        except TelegramError as exc:  # khách chặn bot: không được làm hỏng nút của chủ app
            print("Chưa gắn được nút cho một khách:", exc, flush=True)

    def hide_menu(self, uid: int) -> None:
        try:
            self.bot.call("setChatMenuButton", chat_id=uid, menu_button=json.dumps({"type": "commands"}))
        except TelegramError as exc:
            print("Chưa gỡ được nút của một khách:", exc, flush=True)

    def welcome(self, grant: dict) -> None:
        self.client_menu(grant["tg"])
        try:
            self.tell(grant["tg"], "Tài khoản đã được duyệt. Bấm nút bên dưới để xem danh mục của anh/chị.", markup=self.button("Mở danh mục"))
        except TelegramError as exc:
            print("Không báo được cho khách:", exc, flush=True)

    def tell(self, uid: int, text: str, markup: dict | None = None) -> None:
        """Nhắn cho khách. Phải luôn có markup: `Bot.send` mặc định gắn bàn phím của app cảnh báo vàng."""
        self.bot.send(uid, text, markup=markup or {"remove_keyboard": True}, attempts=2)

    def received(self, message: dict) -> None:
        try:
            self._received(message)
        except TelegramError:
            raise
        except Exception as exc:  # một tin nhắn lỗi không được làm chết vòng nhận tin
            print("Chưa xử lý được tin nhắn:", exc, flush=True)

    def _received(self, message: dict) -> None:
        if message.get("chat", {}).get("type") != "private":
            return  # nút mở app và danh mục không được xuất hiện trong nhóm chat
        uid = message["chat"]["id"]
        if uid == self.owner:
            return super().received(message)
        word = (message.get("text") or "").split()
        if len(word) == 2 and word[0] == "/start":
            grant = self.access.claim(word[1], uid, tg_user(message.get("from") or {}))
            if not grant:
                return self.tell(uid, "Link mời không đúng, đã dùng hoặc đã hết hạn. Anh/chị xin chuyên viên tư vấn một link mới giúp em.")
            self.tell(uid, "Đã nhận yêu cầu. Khi chuyên viên tư vấn duyệt, em sẽ nhắn anh/chị ở đây.")
            return self.bot.send(self.owner, "🔑 Có khách vừa mở link mời. Anh mở app để kiểm tra đúng người rồi duyệt.",
                                 markup=self.button("Xem và duyệt", "&access=1"))
        if self.access.allowed(uid) and self.url:
            self.client_menu(uid)
            return self.tell(uid, "Bấm nút bên dưới để xem danh mục của anh/chị.", markup=self.button("Mở danh mục"))
        self.tell(uid, "Đây là app riêng, cần link mời của chuyên viên tư vấn để sử dụng.")

    def answered(self, chat: dict, reply: dict) -> None:
        """Tin nhắn bot nằm lại trên máy chủ Telegram, nên không trích câu hỏi hay câu trả lời: trong đó có thể có dữ liệu khách."""
        text = "💬 Claude đã trả lời xong. Mở app để đọc." if reply["status"] == "done" else "⚠️ Claude chưa trả lời được. Mở app để xem lý do."
        try:
            self.bot.send(self.owner, text, markup=self.button("Mở câu trả lời", "&chat=" + chat["id"]))
        except TelegramError as exc:
            print("Không gửi được thông báo:", exc, flush=True)


def warm() -> None:
    """Nạp sẵn các màn hình nặng để lần mở đầu không phải đợi."""
    for name, load in (("bảng giá", analytics.overview), ("tin tức", sources.news), ("khuyến nghị", analytics.signals), ("quét kỹ thuật", analytics.scan)):
        try:
            load()
        except Exception as exc:
            print(f"Nạp sẵn {name} chưa được: {exc}", flush=True)


def main() -> None:
    load_dotenv(sources.AGENT_DIR / ".env")
    token = os.getenv("FINCEPT_TELEGRAM_TOKEN", "").strip()
    owner = (os.getenv("FINCEPT_OWNER_ID") or os.getenv("QUANT_OWNER_ID") or "").strip()
    if not token or not owner.isdigit():
        print("Thiếu FINCEPT_TELEGRAM_TOKEN hoặc FINCEPT_OWNER_ID trong agent/.env", flush=True)
        sys.exit(2)
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            print("FinceptTerminal đang chạy rồi", flush=True)
            sys.exit(2)
    quant.die_together()
    sources.DATA.mkdir(exist_ok=True)
    access = Access()
    telegram = Telegram(token, int(owner), access)
    chats = Chats(on_finish=telegram.answered)
    app = Sealed(create_app(chats, access, token, int(owner), os.getenv("QUANT_TELEGRAM_TOKEN", "").strip(), telegram))
    telegram.key = app.key
    fixed = os.getenv("FINCEPT_PUBLIC_URL", "").strip().rstrip("/")
    if fixed:
        threading.Thread(target=telegram.set_url, args=(fixed,), daemon=True).start()
    else:
        threading.Thread(target=quant.tunnel, args=(telegram.set_url, sources.DATA / "tunnel.log", PORT), daemon=True).start()
    threading.Thread(target=telegram.poll, daemon=True).start()
    threading.Thread(target=warm, daemon=True).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
    finally:
        chats.shutdown()


if __name__ == "__main__":
    main()
