"""FinceptTerminal Mini App: ai xem được gì, và các phép tính trên dữ liệu giả."""

from __future__ import annotations

import json
import time
from datetime import date
from urllib.parse import urlencode

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from src.fincept_app import analytics, sources  # noqa: E402
from src.fincept_app import app as fincept  # noqa: E402
from src.fincept_app.access import Access  # noqa: E402
from src.fincept_app import seal  # noqa: E402
from src.fincept_app.chat import Chats, describe  # noqa: E402
from src.quant_app import auth  # noqa: E402

TOKEN, OWNER, ANN, BOB = "1:test", 1, 20, 30


def quote(s: str, c: float, ref: float) -> dict:
    return {"s": s, "n": s, "ex": "HOSE", "t": "STOCK", "ref": ref, "o": ref, "h": c, "l": c, "c": c, "chg": c - ref, "pct": (c / ref - 1) * 100,
            "v": 1000, "val": 1.0, "cap": 100.0, "so": 1e6, "eps": 1.0, "bv": 10.0, "roe": 10.0}


BOOK = {"import": {"bookDate": "2026-12-20"}, "portfolios": [
    {"id": "p-ann", "name": "Khách A", "owner": "***001", "assets": [{"symbol": "AAA", "quantity": 1000, "avgCost": 10, "marketPriceAtImport": 12}]},
    {"id": "p-bob", "name": "Khách B", "owner": "***002", "assets": [{"symbol": "AAA", "quantity": 500, "avgCost": 8000, "marketPriceAtImport": 12000}]}]}


class FakeBot:
    username = "bot_thu"

    def __init__(self):
        self.welcomed, self.hidden = [], []

    def welcome(self, grant):
        self.welcomed.append(grant["tg"])

    def hide_menu(self, uid):
        self.hidden.append(uid)


@pytest.fixture
def world(tmp_path, monkeypatch):
    book = json.loads(json.dumps(BOOK))
    monkeypatch.setattr(sources, "portfolio_book", lambda: book)
    monkeypatch.setattr(sources, "quotes", lambda: {"at": "2026-12-23T15:00:00+07:00", "rows": {"AAA": quote("AAA", 12, 11)}})
    monkeypatch.setattr(sources, "sectors", lambda: {"AAA": "Thép"})
    monkeypatch.setattr(sources, "daily", lambda *a, **k: [])
    monkeypatch.setattr(sources, "published_signals", lambda: [])
    monkeypatch.setattr(analytics, "_history", lambda *a: {})
    access, bot = Access(tmp_path), FakeBot()
    client = TestClient(fincept.create_app(Chats(tmp_path), access, TOKEN, OWNER, "2:quant", bot))

    def call(uid, path, method="GET", token=TOKEN, **kw):
        fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid})}
        return client.request(method, path, headers={"Authorization": "tma " + urlencode(fields | {"hash": auth.sign(fields, token)})}, **kw)

    call.access, call.bot, call.book, call.client = access, bot, book, client
    return call


def let_in(world, tg, pid):
    link = world(OWNER, f"/api/access/invite/{pid}", "POST").json()["link"]
    grant = world.access.claim(link.split("start=")[1], tg, "Tên Telegram")
    assert world(OWNER, f"/api/access/{grant['id']}/approve", "POST").status_code == 200
    return grant["id"]


def test_client_sees_only_own_portfolio(world):
    let_in(world, ANN, "p-ann")
    let_in(world, BOB, "p-bob")
    assert world(ANN, "/api/me").json() == {"role": "client", "portfolios": ["p-ann"]}
    assert world(ANN, "/api/portfolio/p-ann").json()["name"] == "Khách A"
    assert world(ANN, "/api/portfolio/p-bob").status_code == 404
    assert world(BOB, "/api/portfolio/p-ann").status_code == 404
    assert all(world(OWNER, f"/api/portfolio/{p}").status_code == 200 for p in ("p-ann", "p-bob"))
    assert "held" in world(OWNER, "/api/symbol/AAA").json()
    assert not {"held", "signals"} & set(world(ANN, "/api/symbol/AAA").json())


def test_every_route_is_closed_unless_opened_on_purpose(world):
    """Đường API mới mà quên phân quyền thì test này báo."""
    let_in(world, ANN, "p-ann")
    opened = {"/api/overview", "/api/outlook", "/api/symbols", "/api/symbol/{symbol}", "/api/chart/{symbol}", "/api/news", "/api/bulletin",
              "/api/bulletin/{day}/html", "/api/portfolio/{pid}", "/api/me"}
    seen = 0
    for route in world.client.app.routes:
        path = route.path
        if "/api/" not in path:
            continue
        url = path.replace("{path:path}", "catalog").replace("{pid}", "p-ann").replace("{cid}", "x").replace("{gid}", "x").replace("{symbol}", "AAA").replace("{day}", "2026-12-23")
        for method in route.methods - {"HEAD"}:
            seen += 1
            assert world.client.request(method, url).status_code == 401, path
            assert world(ANN, url, method, token="9:fake").status_code == 401, path
            assert world(99, url, method).status_code == 403, path
            if path not in opened:
                assert world(ANN, url, method).status_code == 403, path
    assert seen > 20


def test_invite_needs_approval_works_once_and_revokes_at_once(world):
    link = world(OWNER, "/api/access/invite/p-ann", "POST").json()["link"]
    code = link.split("start=")[1]
    assert code not in (world.access.path).read_text("utf-8")
    grant = world.access.claim(code, ANN, "A")
    assert world.access.claim(code, BOB, "B") is None
    assert world(ANN, "/api/me").status_code == 403  # mở link rồi nhưng chưa duyệt
    assert world(OWNER, "/api/me").json()["pending"] == 1
    world(OWNER, f"/api/access/{grant['id']}/approve", "POST")
    assert world(ANN, "/api/portfolio/p-ann").status_code == 200 and world.bot.welcomed == [ANN]
    world(OWNER, f"/api/access/{grant['id']}/revoke", "POST")
    assert world(ANN, "/api/portfolio/p-ann").status_code == 403 and world.bot.hidden == [ANN]


def test_new_invite_cancels_old_and_expired_fails(world, monkeypatch):
    old, _ = world.access.invite("p-ann")
    new, _ = world.access.invite("p-ann")
    assert world.access.claim(old, ANN, "A") is None
    later = time.time() + 8 * 24 * 3600
    monkeypatch.setattr("src.fincept_app.access.time.time", lambda: later)
    assert world.access.claim(new, ANN, "A") is None


def test_access_locks_when_book_id_points_to_someone_else(world):
    let_in(world, ANN, "p-ann")
    world.book["portfolios"][0]["name"] = "Người khác"
    assert world(ANN, "/api/portfolio/p-ann").status_code == 403


def test_cost_entered_in_dong_is_rescaled(world):
    item = world(OWNER, "/api/portfolio/p-bob").json()["items"][0]
    assert item["cost"] == 8 and item["fixed"] and item["pnl"] == pytest.approx(500 * (12 - 8) / 1e6)


def test_track_never_fills_on_publish_day_and_counts_stop_first():
    signal = {"side": "BUY", "publishedAt": "2026-01-05T10:00:00+07:00", "entry": 10, "stop": 9, "target": 12}
    bar = lambda d, h, l, c: {"d": d, "o": c, "h": h, "l": l, "c": c, "adj": 1}  # noqa: E731
    bars = [bar("2026-01-05", 11, 8, 10)]
    assert analytics.track(signal, bars, date(2026, 1, 6))["state"] == "wait"
    bars += [bar("2026-01-06", 10.5, 9.9, 10.2), bar("2026-01-07", 13, 8, 11)]
    done = analytics.track(signal, bars, date(2026, 1, 8))
    assert (done["state"], done["ret"]) == ("stop", -10)


def test_chat_steps_are_readable():
    assert describe("Bash", {"command": ".venv/Scripts/python.exe agent/src/fincept_app/query.py quote FPT"}) == "Xem mã FPT"


class SentBot:
    """Ghi lại mọi thứ sẽ rời máy sang Telegram."""

    def __init__(self):
        self.out = []

    def call(self, method, **data):
        self.out.append((method, data))
        return {"username": "bot_thu"}

    def send(self, chat, text, markup=None, **_):
        self.out.append(("send", {"chat": chat, "text": text, "markup": markup}))


def test_bot_lets_client_in_without_leaking_client_data(world):
    bot = fincept.Telegram.__new__(fincept.Telegram)
    bot.bot, bot.owner, bot.url, bot.access, bot.username, bot.key = SentBot(), OWNER, "https://x.test", world.access, "bot_thu", "KEY"
    code, _ = world.access.invite("p-ann")
    said = lambda uid, text, kind="private": bot.received({"chat": {"id": uid, "type": kind}, "from": {"first_name": "An"}, "text": text})  # noqa: E731
    said(ANN, "xin chào")
    said(ANN, "/start " + code)
    bot.welcome(world.access.approve(world.access.grants()[0]["id"]))
    said(ANN, "mở app")
    said(-5, "mở app", "group")
    bot.answered({"id": "c1", "title": "Khách A lỗ bao nhiêu?"}, {"status": "done", "text": "Khách A ***001 lỗ 5 tỷ", "error": ""})
    sent = [d for m, d in bot.bot.out if m == "send"]
    assert [d["chat"] for d in sent] == [ANN, ANN, OWNER, ANN, ANN, OWNER]
    assert all(d["markup"] for d in sent)  # thiếu markup thì Bot.send gắn bàn phím của app vàng
    everything = json.dumps(bot.bot.out, ensure_ascii=False)
    assert not [x for x in ("Khách A", "***001", "p-ann", "5 tỷ") if x in everything]
    assert "https://x.test/?k=KEY&access=1" in everything and "https://x.test/?k=KEY&chat=c1" in everything


@pytest.fixture
def box(world):
    app = seal.Sealed(world.client.app)
    mine = seal.ec.generate_private_key(seal.ec.SECP256R1())
    pub = mine.public_key().public_bytes(*seal.RAW)
    go, back = seal.keys(mine, app.public, pub, app.public)
    client = TestClient(app)

    def wrap(uid, path, method="GET", iv=None):
        fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid})}
        head = {"method": method, "path": path, "auth": "tma " + urlencode(fields | {"hash": auth.sign(fields, TOKEN)})}
        iv = iv or seal.os.urandom(12)
        return iv, pub + iv + go.encrypt(iv, seal.pack(head, b""), None)

    def read(iv, res):
        head, body = seal.unpack(back.decrypt(res.content[:12], res.content[12:], iv))
        return head["status"], json.loads(body)

    client.wrap, client.read = wrap, read
    return client


def test_wire_carries_only_ciphertext(box):
    iv, packet = box.wrap(OWNER, "/api/portfolio/p-ann")
    res = box.post("/box", content=packet)
    assert box.read(iv, res)[1]["name"] == "Khách A"
    for secret in ("Khách A", "***001", "AAA", "p-ann", "hash=", "/api/"):
        assert secret.encode() not in packet + res.content
    with pytest.raises(seal.InvalidTag):  # câu trả lời của gói này không ghép được cho gói khác
        box.read(b"0" * 12, res)


def test_data_never_leaves_unsealed_and_replay_fails(box):
    assert box.get("/api/portfolios").status_code == 404 and box.get("/quant/api/runs").status_code == 404
    assert box.get("/").status_code == 200
    _, packet = box.wrap(OWNER, "/api/access/invite/p-ann", "POST")
    assert box.post("/box", content=packet).status_code == 200
    assert box.post("/box", content=packet).status_code == 409
    assert box.post("/box", content=packet[:-1] + bytes([packet[-1] ^ 1])).status_code == 409
    iv, packet = box.wrap(99, "/api/portfolios")
    assert box.read(iv, box.post("/box", content=packet))[0] == 403
