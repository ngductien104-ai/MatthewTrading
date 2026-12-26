"""Máy chủ FinceptTerminal: API cho Mini App, cầu sang QuantTrading, bot Telegram và đường hầm HTTPS.

Quyền: chủ app xem tất cả. Khách đã được duyệt chỉ xem thị trường, tin tức, bản tin chung, khuyến nghị được bật cho khách, danh mục và IPS của chính họ. Khách mới vào bằng link
dùng thử thì danh mục do họ tự nhập (own.py). Khách hỏi qua Xsigma Chat và chủ app tự trả lời (xchat.py). Một đường API mới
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
import traceback
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field

from src.fincept_app import analytics, briefs, desk, forecasts, ips, plans as plan_book, own as own_book, sources, xchat
from src.fincept_app import signals as board
from src.fincept_app.access import Access, tg_user
from src.fincept_app.chat import Chats
from src.fincept_app.seal import Sealed, load_key
from src.gold_alert.telegram import TelegramError
from src.quant_app import app as quant
from src.quant_app import auth
from src.quant_app.runner import MAX_FILE_BYTES, BadRequest

PORT = 8830
# Tin nhắn gõ tay: xuống dòng là xuống dòng, thẻ HTML chỉ là chữ.
TALK = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table", "strikethrough"]).disable("image")
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'none'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; connect-src 'self'; img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'none'; "
       "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org")


class Note(BaseModel):
    key: str
    value: str


class Signal(BaseModel):
    symbol: str
    side: str
    entry: float
    stop: float
    target: float
    thesis: str = ""
    start: str = ""
    end: str = ""
    shared: bool = False


class Shared(BaseModel):
    on: bool


class Answers(BaseModel):
    answers: dict[str, str | bool]


class Ask(BaseModel):
    text: str
    chat: str | None = None
    model: str = "sonnet"
    effort: str = "low"
    screen: str = ""


class Holding(BaseModel):
    symbol: str
    quantity: float
    cost: float


class Holdings(BaseModel):
    rows: list[Holding]


class Trial(BaseModel):
    on: bool
    renew: bool = False


class Item(BaseModel):
    kind: str  # chart, book, report, image
    symbol: str = ""
    pid: str = ""
    run: str = ""
    step: str = ""
    data: str = ""  # ảnh, base64


class Say(BaseModel):
    text: str = ""
    items: list[Item] = []
    reply: int = 0


Number = Annotated[float, Field(allow_inf_nan=False)]


class Drawing(BaseModel):
    t: Literal["line", "channel", "support", "resist", "bars"]
    p: list[tuple[Number, Number]] = Field(max_length=3)
    a: int = 0  # đoạn nến được chép, chỉ dùng cho "bars"
    b: int = 0
    kx: Number = Field(1, ge=.2, le=5)
    ky: Number = Field(1, ge=.05, le=8)
    flip: bool = False
    mirror: bool = False


class Cast(BaseModel):
    symbol: str
    h: int
    tf: Literal["1d", "15m"] = "1d"
    mode: str
    text: str = ""
    model: Literal["opus", "sonnet"] = "sonnet"


class Pro(BaseModel):
    months: int


class Drawn(BaseModel):
    trend: Literal["up", "flat", "down"]
    note: str = Field("", max_length=8000)
    first: str
    last: str
    drawings: list[Drawing] = Field([], max_length=40)


def signed(token: str, owner: int) -> str:
    """initData cho QuantTrading: cùng chủ, ký bằng token bot của app đó."""
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": owner})}
    return urlencode(fields | {"hash": auth.sign(fields, token)})


def to_quant(token: str, owner: int):
    """Gọi API QuantTrading trên cùng máy, thay mặt chủ app."""
    def call(path: str, body: dict) -> dict:
        try:
            r = httpx.post(f"http://127.0.0.1:{quant.PORT}{path}", json=body, timeout=30, trust_env=False, headers={"Authorization": "tma " + signed(token, owner)})
        except httpx.HTTPError:
            raise BadRequest("QuantTrading chưa chạy trên máy. Hãy mở QuantTrading.bat rồi thử lại") from None
        if r.status_code != 200:
            raise BadRequest(f"QuantTrading không nhận việc: {r.json().get('detail', r.status_code) if 'json' in r.headers.get('content-type', '') else r.status_code}")
        return r.json()
    return call


def create_app(chats: Chats, access: Access, token: str, owner: int, quant_token: str = "", telegram=None, clock: briefs.Clock | None = None,
               rooms: xchat.Rooms | None = None, casts: forecasts.Forecasts | None = None, plans: plan_book.Plans | None = None) -> FastAPI:
    plans = plans or plan_book.Plans(access.path.parent)
    rooms = rooms or xchat.Rooms(access.path.parent)
    casts = casts or forecasts.Forecasts(access.path.parent, quant=to_quant(quant_token, owner))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def who(authorization: str = Header("")) -> int:
        """Id Telegram của người gọi: chủ app hoặc khách đang có quyền."""
        uid = auth.user_id(authorization.removeprefix("tma "), token)
        if uid is None:
            raise HTTPException(401, "Phiên đã hết hạn. Hãy đóng app rồi mở lại từ bot Telegram")
        if uid != owner and not access.enters(uid):
            raise HTTPException(403, "Tài khoản Telegram này chưa được cấp quyền. Hãy dùng link mời do chuyên viên tư vấn gửi")
        return uid

    def check(uid: int = Depends(who)) -> None:
        if uid != owner:
            raise HTTPException(403, "Mục này chỉ dành cho chủ app")

    def client(uid: int = Depends(who)) -> int:
        if uid == owner:
            raise HTTPException(404, "Mục này dành cho khách")
        return uid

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

    @app.exception_handler(Exception)
    async def broken(request, exc):
        if sources.locked(exc):
            return JSONResponse({"detail": "Kho dữ liệu trên máy chủ đang khoá (BitLocker). Chủ app cần mở khoá ổ đĩa, sau đó bấm Thử lại."}, 503)
        print(f"Lỗi ở {request.method} {request.url.path}:", "".join(traceback.format_exception(exc)[-6:]), flush=True)
        return JSONResponse({"detail": "Máy chủ gặp lỗi, đã ghi vào nhật ký"}, 500)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/quant/")
    def quant_page():
        """Trang QuantTrading nguyên bản; chỉ thay SDK Telegram bằng cầu nối sang cửa sổ cha."""
        page = (quant.STATIC / "index.html").read_text("utf-8")
        page = page.replace("https://telegram.org/js/telegram-web-app.js", "/static/quant-shim.js")
        return HTMLResponse(page.replace("</head>", '<link rel="stylesheet" href="/static/quant.css">\n</head>'))

    @app.get("/desk/")
    def desk_page():
        """Bàn Portfolio: khung trống, chưa có số nào của khách."""
        return FileResponse(STATIC / "desk.html")

    @app.get("/desk/{path:path}")
    def desk_file(path: str):
        """Mã nguồn màn hình của website, đúng các file trong danh sách của `desk.FILES`."""
        found = desk.site_file(path)
        if not found or not found[0].exists():
            raise HTTPException(404, "Không có file này")
        return FileResponse(found[0], media_type=found[1])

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

    # ---------- bàn Portfolio của website ----------

    def own(pid: str, uid: int = Depends(who)) -> int:
        """Người gọi được xem danh mục này."""
        if uid != owner and pid not in access.allowed(uid):
            raise HTTPException(404, "Không thấy danh mục này")
        return uid

    notes = desk.Notes(access.path.parent)

    @app.get("/api/desk/{pid}")
    def desk_bundle(pid: str, uid: int = Depends(own)):
        return desk.bundle(pid) | {"notes": notes.read(uid, pid)}

    @app.get("/api/desk/{pid}/quotes")
    def desk_quotes(pid: str, uid: int = Depends(own)):
        return desk.quotes(pid)

    @app.post("/api/desk/{pid}/notes")
    def desk_note(pid: str, note: Note, uid: int = Depends(own)):
        if not notes.write(uid, pid, note.key, note.value):
            raise HTTPException(400, "Không lưu được mục này")
        return {"ok": True}

    @app.get("/api/market/daily/{symbol}", dependencies=member)
    def desk_daily(symbol: str):
        return desk.daily(known(symbol))

    @app.get("/api/market/valuation/{symbol}", dependencies=member)
    def desk_valuation(symbol: str):
        return desk.valuation(known(symbol))

    @app.get("/api/market/macro/{series}", dependencies=member)
    def desk_macro(series: str):
        return desk.macro(series)

    # ---------- quyền xem ----------

    @app.get("/api/me")
    def me(uid: int = Depends(who)):
        if uid == owner:
            return {"role": "master", "pending": sum(g["status"] == "pending" for g in access.grants())}
        access.touch(uid)
        mine, filled = access.allowed(uid), ips.profiles()
        return {"role": "client", "portfolios": mine, "noIps": [p for p in mine if p not in filled and not own_book.is_own(p)],
                "own": next((p for p in mine if own_book.is_own(p)), ""), "id": uid}

    @app.get("/api/pulse")
    def pulse(uid: int = Depends(who)):
        """App hỏi mỗi phút: có sổ mới, tín hiệu mới, bản tin mới hay tin nhắn mới không."""
        last = briefs.listing(uid == owner)[:1]
        return {"book": sources.book_version(), "signals": [s["signalId"] for s in board.active(uid != owner)], "brief": last[0]["id"] + last[0]["at"] if last else "",
                "unread": sum(p["unread"] > 0 for p in inbox()) if uid == owner else rooms.unread(uid, "client"),
                "casts": casts.waiting() if uid == owner else casts.fresh(uid)}

    # ---------- IPS: khách chỉ chạm được hồ sơ của mình, hàng đợi chung chỉ dành cho chủ app ----------

    @app.get("/api/ips-form", dependencies=member)
    def ips_form():
        return ips.form()

    @app.get("/api/ips-queue", dependencies=guard)
    def ips_queue():
        return ips.queue()

    def in_book(pid: str, uid: int = Depends(own)) -> int:
        if own_book.is_own(pid):
            raise BadRequest("Hồ sơ IPS chỉ có ở danh mục do chuyên viên tư vấn quản lý")
        return uid

    @app.get("/api/ips/{pid}")
    def ips_view(pid: str, uid: int = Depends(in_book)):
        return ips.view(pid, uid == owner)

    @app.post("/api/ips/{pid}")
    def ips_submit(pid: str, body: Answers, uid: int = Depends(in_book)):
        ips.submit(pid, body.answers, "chủ app" if uid == owner else "khách qua mini app", uid == owner)
        if uid != owner and telegram:
            telegram.ips_filled(pid)
        return ips.view(pid, uid == owner)

    # ---------- bản tin ----------

    @app.get("/api/briefs")
    def list_briefs(uid: int = Depends(who)):
        return briefs.listing(uid == owner)

    @app.get("/api/briefs/{bid}")
    def read_brief(bid: str, uid: int = Depends(who)):
        return briefs.read(bid, uid == owner)

    @app.post("/api/briefs/{kind}/make", dependencies=guard)
    def make_brief(kind: str):
        if kind not in briefs.KINDS or not clock:
            raise BadRequest("Không có loại bản tin này")
        threading.Thread(target=clock.run, args=(kind, False), daemon=True).start()
        return {}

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

    # ---------- khách mới: danh mục tự nhập, link dùng thử ----------

    @app.post("/api/own")
    def save_own(body: Holdings, uid: int = Depends(client)):
        if own_book.pid(uid) not in access.allowed(uid):
            raise HTTPException(404, "Tài khoản này không có danh mục tự nhập")
        own_book.save(uid, [r.model_dump() for r in body.rows])
        return analytics.portfolio(own_book.pid(uid))

    def clients() -> dict:
        people: dict[int, dict] = {}
        for g in access.grants():
            if g["status"] == "active":
                p = people.setdefault(g["tg"], {"tg": g["tg"], "who": g["who"], "seen": g["seen"], "books": [], "pids": [], "own": "", "plan": plans.state(g["tg"])})
                if own_book.is_own(g["pid"]):
                    p["own"], p["gid"], p["symbols"] = g["pid"], g["id"], len(own_book.find(g["pid"])["assets"])
                else:
                    p["books"].append(g["name"])
                p["pids"].append(g["pid"])
        trial, name = access.trial(), telegram.username if telegram else ""
        return {"people": sorted(people.values(), key=lambda p: (not p["own"], p["who"])),
                "trial": {"on": trial["on"], "link": f"https://t.me/{name}?start={trial['code']}" if name and trial["on"] else ""}}

    @app.get("/api/clients", dependencies=guard)
    def list_clients():
        return clients()

    @app.post("/api/clients/{tg}/pro", dependencies=guard)
    def set_pro(tg: int, body: Pro):
        if not access.enters(tg):
            raise BadRequest("Người này không còn trong app")
        state = plans.set_pro(tg, body.months)
        if telegram and body.months:
            telegram.pro_opened(tg, state["until"])
        return clients()

    @app.post("/api/trial", dependencies=guard)
    def set_trial(body: Trial):
        if body.on and not (telegram and telegram.username):
            raise BadRequest("Chưa nối được bot Telegram, thử lại sau ít giây")
        access.set_trial(body.on, body.renew)
        return clients()

    # ---------- Xsigma Chat: mỗi khách một phòng, chỉ khách đó và chủ app vào được ----------

    def inbox() -> list[dict]:
        people = {p["tg"]: p for p in clients()["people"] if access.enters(p["tg"])}
        for uid, room in list(rooms.rooms.items()):  # khách đã thu hồi quyền: vẫn đọc lại được những gì đã trao đổi
            people.setdefault(uid, {"tg": uid, "who": room["who"], "books": [], "pids": [], "own": "", "closed": True})
        out = []
        for uid, p in people.items():
            m = rooms.last(uid)
            out.append({k: p.get(k) for k in ("tg", "who", "books", "pids", "own", "closed")} | {
                "unread": rooms.unread(uid, "master"), "at": m["at"] if m else "", "last": xchat.line(m) if m else "", "mine": bool(m) and m["from"] == "master"})
        return sorted(sorted(out, key=lambda p: p["who"]), key=lambda p: (p["unread"] > 0, p["at"]), reverse=True)

    def side(tg: int, uid: int = Depends(who)) -> str:
        """Khách chỉ vào được phòng của mình; chủ app vào phòng của khách nào đang có quyền hoặc từng trao đổi."""
        if uid != owner and uid != tg or uid == owner and not (access.enters(tg) or tg in rooms.rooms):
            raise HTTPException(404, "Không thấy cuộc trò chuyện này")
        return "master" if uid == owner else "client"

    def room(tg: int, me: str, after: int) -> dict:
        got = rooms.read(tg, me, after)
        rows = [{k: m.get(k) for k in ("n", "from", "at", "items", "gone")} | ({"html": TALK.render(m["text"]) if m["text"] else ""} if m["from"] == "master" else {"text": m["text"]})
                | {"line": xchat.line(m), "re": rooms.quote(tg, m["re"]) if m.get("re") else None}
                for m in got["messages"]]
        head = next((p for p in inbox() if p["tg"] == tg), None) if me == "master" and not after else None
        return got | {"messages": rows, "person": head}

    def attach(x: Item, tg: int, me: str) -> dict:
        if x.kind == "chart":
            return {"kind": "chart", "symbol": known(x.symbol.strip().upper())}
        if x.kind == "book":
            if x.pid not in access.allowed(tg):  # kể cả chủ app cũng không gửi nhầm danh mục của người khác vào đây
                raise BadRequest("Danh mục này không phải của khách trong cuộc trò chuyện")
            return {"kind": "book", "pid": x.pid}
        if x.kind == "report" and me == "master":
            return {"kind": "report"} | xchat.report(x.run, x.step)
        if x.kind == "image":
            return xchat.picture(x.data)
        raise BadRequest("Không gửi kèm được mục này")

    def page(r: dict) -> dict:
        return {k: r[k] for k in ("title", "by", "at")} | {"html": quant.MARKDOWN.render(r["text"])}

    @app.get("/api/inbox", dependencies=guard)
    def list_rooms():
        return inbox()

    @app.get("/api/reports", dependencies=guard)
    def list_reports():
        return xchat.reports()

    @app.get("/api/reports/{run}/{step}", dependencies=guard)
    def preview_report(run: str, step: str):
        return page(xchat.report(run, step))

    @app.get("/api/xchat/{tg}")
    def read_room(tg: int, after: int = 0, me: str = Depends(side)):
        return room(tg, me, after)

    @app.post("/api/xchat/{tg}")
    def say(tg: int, body: Say, after: int = 0, me: str = Depends(side)):
        if not access.enters(tg):
            raise BadRequest("Khách này không còn quyền vào app nên không nhận được tin")
        name = next((g["who"] for g in access.grants() if g["tg"] == tg), "")
        if len(body.items) > xchat.MAX_ITEMS:  # chặn trước khi mở ảnh
            raise BadRequest(f"Mỗi tin gửi kèm tối đa {xchat.MAX_ITEMS} mục")
        if me == "client":
            rooms.allow_images(tg, sum(x.kind == "image" for x in body.items))
        rooms.send(tg, me, name, body.text, [attach(x, tg, me) for x in body.items], body.reply)
        return room(tg, me, after)

    @app.get("/api/xchat/{tg}/report/{rid}", dependencies=[Depends(side)])
    def read_report(tg: int, rid: str):
        return page(rooms.report(tg, rid))

    @app.get("/api/xchat/{tg}/image/{rid}", dependencies=[Depends(side)])
    def read_image(tg: int, rid: str):
        return Response(rooms.image(tg, rid), media_type="image/webp")

    @app.post("/api/xchat/{tg}/recall/{n}", dependencies=guard)
    def recall(tg: int, n: int):
        rooms.recall(tg, n)
        return {}

    # ---------- Dự Báo: khách chỉ thấy câu hỏi của mình, chỉ chủ app vẽ và gửi được ----------

    def cast_of(fid: str, uid: int = Depends(who)) -> dict:
        try:
            return casts.find(fid, None if uid == owner else uid)
        except KeyError:
            raise HTTPException(404, "Không thấy dự báo này") from None

    def cast_row(f: dict, uid: int) -> dict:
        return {k: f.get(k) for k in ("id", "symbol", "h", "mode", "text", "at", "answered", "status", "trend", "mine")} | {"tf": f.get("tf", "1d"),
            "fresh": f["tg"] == uid and not f["seen"]} | ({"who": f["who"]} if uid == owner else {})

    def cast_page(f: dict, uid: int) -> dict:
        page = cast_row(f, uid) | {k: f.get(k) for k in ("bars", "slots", "quant", "drawings", "error", "headline", "plan", "run", "model")}
        if f["mode"] == "tech":
            return page | {"wait": forecasts.WAIT["tech"], "steps": casts.steps(f) if f["status"] == "waiting" else [], "html": quant.MARKDOWN.render(f.get("note", ""))}
        return page | {"wait": forecasts.WAIT[f["mode"]], "html": TALK.render(f["note"]) if f.get("note") else ""} | ({"note": f.get("note", "")} if uid == owner else {})

    @app.get("/api/bars/{symbol}", dependencies=member)
    def cast_bars(symbol: str, tf: Literal["1d", "15m"] = "1d"):
        got, marks = forecasts.bars(known(symbol), tf)
        return {"bars": got, "slots": marks}

    @app.get("/api/plan")
    def my_plan(uid: int = Depends(who)):
        return {"kind": "owner"} if uid == owner else plans.state(uid)

    @app.post("/api/plan/ask")
    def ask_pro(uid: int = Depends(who)):
        if uid != owner and plans.ask(uid) and telegram:
            telegram.pro_asked()
        return my_plan(uid)

    @app.get("/api/casts")
    def list_casts(uid: int = Depends(who)):
        return [cast_row(f, uid) for f in casts.listing(None if uid == owner else uid)]

    @app.post("/api/casts")
    def ask_cast(body: Cast, uid: int = Depends(who)):
        if body.mode == "tech" and uid != owner:
            raise HTTPException(403, "AI Technical Agent chưa mở cho tài khoản khách")
        name = "" if uid == owner else next((g["who"] for g in access.grants() if g["tg"] == uid), "")
        if uid != owner:
            plans.check(uid)
        f = casts.ask(uid, name, known(body.symbol.strip().upper()), body.h, body.mode, body.text, uid == owner, body.model, body.tf)
        if uid != owner:
            plans.begin(uid)  # tháng miễn phí tính từ câu hỏi đầu tiên gửi được
        return cast_row(f, uid)

    @app.get("/api/casts/{fid}")
    def read_cast(f: dict = Depends(cast_of), uid: int = Depends(who)):
        page = cast_page(f, uid)
        casts.look(f, uid)
        return page

    @app.post("/api/casts/{fid}/stop", dependencies=guard)
    def stop_cast(f: dict = Depends(cast_of)):
        casts.stop(f)
        return {}

    @app.post("/api/casts/{fid}/resume", dependencies=guard)
    def resume_cast(f: dict = Depends(cast_of), uid: int = Depends(who)):
        casts.resume(f)
        return cast_row(f, uid)

    @app.post("/api/casts/{fid}/answer", dependencies=guard)
    def answer_cast(body: Drawn, f: dict = Depends(cast_of), uid: int = Depends(who)):
        return cast_page(casts.answer(f["id"], body.trend, body.note, body.first, body.last, [d.model_dump() for d in body.drawings]), uid)

    @app.get("/api/signals")
    def signals(uid: int = Depends(who)):
        return analytics.signals(shared_only=uid != owner)

    @app.post("/api/signals", dependencies=guard)
    def post_signal(b: Signal):
        board.post(b.symbol, b.side, b.entry, b.stop, b.target, b.thesis, b.start, b.end, b.shared)
        return analytics.signals()

    @app.post("/api/signals/{sid}/share", dependencies=guard)
    def share_signal(sid: str, body: Shared):
        board.share(sid, body.on)
        return analytics.signals()

    @app.post("/api/signals/{sid}/remove", dependencies=guard)
    def remove_signal(sid: str):
        board.remove(sid)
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
            | ({"html": quant.MARKDOWN.render(m["text"])} if m["role"] == "claude" else {}) | {"text": m["text"]} for m in chat["messages"]]}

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
            if grant["status"] == "active":  # link dùng thử: vào ngay, không có số liệu của ai để phải duyệt
                self.client_menu(uid)
                self.tell(uid, "Chào mừng anh/chị đến với FinceptTerminal: thị trường, tin tức, tín hiệu, danh mục do anh/chị tự nhập, và Xsigma Chat để hỏi chuyên viên tư vấn. Bấm nút bên dưới để mở.",
                          markup=self.button("Mở app"))
                return self.notify(self.owner, "🆕 Có khách mới vừa vào bằng link dùng thử.", "Xem khách", "&access=1")
            self.tell(uid, "Đã nhận yêu cầu. Khi chuyên viên tư vấn duyệt, em sẽ nhắn anh/chị ở đây.")
            return self.bot.send(self.owner, "🔑 Có khách vừa mở link mời. Anh mở app để kiểm tra đúng người rồi duyệt.",
                                 markup=self.button("Xem và duyệt", "&access=1"))
        if self.access.allowed(uid) and self.url:
            self.client_menu(uid)
            return self.tell(uid, "Anh/chị xem danh mục và nhắn câu hỏi cho chuyên viên trong mục Xsigma Chat của app. Bấm nút bên dưới để mở.", markup=self.button("Mở app"))
        self.tell(uid, "Đây là app riêng, cần link mời của chuyên viên tư vấn để sử dụng.")

    def notify(self, uid: int, text: str, label: str, query: str) -> None:
        try:
            self.bot.send(uid, text, markup=self.button(label, query), attempts=2)
        except TelegramError as exc:
            print("Không gửi được thông báo:", exc, flush=True)

    def ips_filled(self, pid: str) -> None:
        self.notify(self.owner, "📋 Có khách vừa gửi IPS. Mở app để xem hồ sơ rủi ro.", "Xem hồ sơ", "&ips=" + pid)

    def brief_ready(self, brief: dict) -> None:
        """Chỉ báo là đã có; nội dung đọc trong app. Bản tin sáng làm trước 25/12/2026 là bản riêng của chủ app nên không báo khách."""
        text = f"📰 {brief['title']} {brief['day'][8:]}/{brief['day'][5:7]} đã có."
        people = {g["tg"] for g in self.access.grants() if g["status"] == "active"} if brief["public"] else set()
        for uid in [self.owner, *(u for u in people if self.access.enters(u))]:
            self.notify(uid, text, "Đọc bản tin", "&brief=" + brief["id"])

    def xchat(self, uid: int, side: str) -> None:
        """Chỉ báo có tin mới; nội dung và tên khách đọc trong app."""
        if side == "master":
            self.notify(self.owner, "💬 Có khách vừa nhắn trong Xsigma Chat.", "Mở để trả lời", f"&xchat={uid}")
        else:
            self.notify(uid, "💬 Xsigma vừa trả lời anh/chị. Mở app để đọc.", "Mở Xsigma Chat", "&xchat=1")

    def pro_asked(self) -> None:
        self.notify(self.owner, "⭐ Có khách muốn nâng cấp Pro cho thẻ Dự Báo.", "Xem khách", "&access=1")

    def pro_opened(self, uid: int, until: str) -> None:
        self.notify(uid, f"⭐ Gói Pro của thẻ Dự Báo đã mở, dùng tới {until[8:]}/{until[5:7]}/{until[:4]}.", "Mở Dự báo", "")

    def cast(self, kind: str, f: dict) -> None:
        """Chỉ báo có việc; mã, câu hỏi và tên khách đọc trong app."""
        if kind == "asked":
            self.notify(self.owner, "📈 Có khách vừa nhờ anh dự báo giá.", "Mở để vẽ", "&cast=" + f["id"])
        elif f["mode"] == "tech":
            self.notify(self.owner, "📐 AI Technical Agent đã vẽ xong dự báo." if f["status"] == "done" else "⚠️ AI Technical Agent dừng giữa chừng.", "Xem dự báo", "&cast=" + f["id"])
        elif self.access.enters(f["tg"]):
            self.notify(f["tg"], "📈 Dự báo anh/chị yêu cầu đã có. Mở app để xem.", "Xem dự báo", "&cast=" + f["id"])

    def answered(self, chat: dict, reply: dict) -> None:
        """Tin nhắn bot nằm lại trên máy chủ Telegram, nên không trích câu hỏi hay câu trả lời: trong đó có thể có dữ liệu khách."""
        text = "💬 Claude đã trả lời xong. Mở app để đọc." if reply["status"] == "done" else "⚠️ Claude chưa trả lời được. Mở app để xem lý do."
        try:
            self.bot.send(self.owner, text, markup=self.button("Mở câu trả lời", "&chat=" + chat["id"]))
        except TelegramError as exc:
            print("Không gửi được thông báo:", exc, flush=True)


def warm() -> None:
    """Nạp sẵn các màn hình nặng để lần mở đầu không phải đợi."""
    for name, load in (("cảnh báo IPS", ips.checks), ("bảng giá", analytics.overview), ("tin tức", sources.news), ("khuyến nghị", analytics.signals), ("quét kỹ thuật", analytics.scan)):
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
    quant.keep_log(sources.DATA / "app.log")
    access = Access()
    telegram = Telegram(token, int(owner), access)
    chats = Chats(on_finish=telegram.answered)
    clock = briefs.Clock(telegram.brief_ready)
    app = Sealed(create_app(chats, access, token, int(owner), os.getenv("QUANT_TELEGRAM_TOKEN", "").strip(), telegram, clock, xchat.Rooms(on_message=telegram.xchat),
                            forecasts.Forecasts(on_event=telegram.cast, quant=to_quant(os.getenv("QUANT_TELEGRAM_TOKEN", "").strip(), int(owner)))), load_key(sources.DATA / "seal.key"))
    telegram.key = app.key
    fixed = os.getenv("FINCEPT_PUBLIC_URL", "").strip().rstrip("/")
    if fixed:
        threading.Thread(target=telegram.set_url, args=(fixed,), daemon=True).start()
    else:
        threading.Thread(target=quant.tunnel, args=(telegram.set_url, sources.DATA / "tunnel.log", PORT), daemon=True).start()
    threading.Thread(target=telegram.poll, daemon=True).start()
    threading.Thread(target=warm, daemon=True).start()
    threading.Thread(target=clock.forever, daemon=True).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
    finally:
        chats.shutdown()


if __name__ == "__main__":
    main()
