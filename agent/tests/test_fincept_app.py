"""FinceptTerminal Mini App: ai xem được gì, và các phép tính trên dữ liệu giả."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from src.fincept_app import analytics, briefs, desk, ips, signals, sources  # noqa: E402
from src.fincept_app import app as fincept  # noqa: E402
from src.fincept_app.access import Access  # noqa: E402
from src.fincept_app import chat, guard, seal, watch  # noqa: E402
from src.fincept_app.chat import Chats, describe  # noqa: E402
from src.quant_app import auth  # noqa: E402

TOKEN, OWNER, ANN, BOB = "1:test", 1, 20, 30


def quote(s: str, c: float, ref: float) -> dict:
    return {"s": s, "n": s, "ex": "HOSE", "t": "STOCK", "ref": ref, "o": ref, "h": c, "l": c, "c": c, "chg": c - ref, "pct": (c / ref - 1) * 100,
            "v": 1000, "val": 1.0, "cap": 100.0, "so": 1e6, "eps": 1.0, "bv": 10.0, "roe": 10.0}


BOOK = {"import": {"bookDate": "2026-12-20"}, "portfolios": [
    {"id": "p-ann", "name": "Khách A", "owner": "***001", "assets": [{"symbol": "AAA", "quantity": 1000, "avgCost": 10, "marketPriceAtImport": 12}]},
    {"id": "p-bob", "name": "Khách B", "owner": "***002", "source": {"kind": "daily-excel", "file": "so-tong.xlsx"}, "assets": [{"symbol": "AAA", "quantity": 500, "avgCost": 8000, "marketPriceAtImport": 12000}]}]}


class FakeIps:
    """Thay server/ips.py của website: một câu hỏi, ghi vào bộ nhớ."""
    SCHEMA, TEXT_FIELDS = "thu/v1", [("signer", "Họ tên", 120)]
    QUESTIONS = [("goal", "g", "Mục tiêu?", [("a", "An toàn", 1), ("b", "Tăng trưởng", 5)])]

    def __init__(self):
        self.store = {}

    def load(self, root, tenant):
        return dict(self.store)

    def validate(self, payload):
        if payload["answers"].get("goal") not in ("a", "b"):
            raise ValueError("Còn câu chưa trả lời")
        return payload["answers"]

    def save(self, root, tenant, parsed, actor, person, file_name=""):
        self.store[person["id"]] = parsed | {"actor": actor}


class FakeBot:
    username = "bot_thu"

    def __init__(self):
        self.welcomed, self.hidden, self.filled = [], [], []

    def ips_filled(self, pid):
        self.filled.append(pid)

    def welcome(self, grant):
        self.welcomed.append(grant["tg"])

    def hide_menu(self, uid):
        self.hidden.append(uid)


@pytest.fixture
def world(tmp_path, monkeypatch):
    book = json.loads(json.dumps(BOOK))
    monkeypatch.setattr(sources, "portfolio_book", lambda: book)
    monkeypatch.setattr(sources, "book_version", lambda: "o1")
    monkeypatch.setattr(sources, "DATA", tmp_path)
    site = FakeIps()
    monkeypatch.setattr(ips, "site", lambda: site)
    monkeypatch.setattr(ips, "view", lambda pid, master: {"id": pid, "filled": pid in site.store})
    monkeypatch.setattr(sources, "quotes", lambda: {"at": "2026-12-23T15:00:00+07:00", "rows": {"AAA": quote("AAA", 12, 11)}})
    monkeypatch.setattr(sources, "sectors", lambda: {"AAA": "Thép"})
    monkeypatch.setattr(sources, "daily", lambda *a, **k: [])
    monkeypatch.setattr(sources, "published_signals", lambda: [])
    monkeypatch.setattr(analytics, "_history", lambda *a: {})
    monkeypatch.setattr(desk, "_histories", lambda symbols: {})
    access, bot = Access(tmp_path), FakeBot()
    client = TestClient(fincept.create_app(Chats(tmp_path), access, TOKEN, OWNER, "2:quant", bot))

    def call(uid, path, method="GET", token=TOKEN, **kw):
        fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid})}
        return client.request(method, path, headers={"Authorization": "tma " + urlencode(fields | {"hash": auth.sign(fields, token)})}, **kw)

    call.access, call.bot, call.book, call.client, call.ips = access, bot, book, client, site
    return call


def let_in(world, tg, pid):
    link = world(OWNER, f"/api/access/invite/{pid}", "POST").json()["link"]
    grant = world.access.claim(link.split("start=")[1], tg, "Tên Telegram")
    assert world(OWNER, f"/api/access/{grant['id']}/approve", "POST").status_code == 200
    return grant["id"]


def test_client_sees_only_own_portfolio(world):
    let_in(world, ANN, "p-ann")
    let_in(world, BOB, "p-bob")
    me = world(ANN, "/api/me").json()
    assert set(me) == {"role", "portfolios", "noIps", "own", "id"} and (me["role"], me["portfolios"], me["noIps"], me["own"]) == ("client", ["p-ann"], ["p-ann"], "")
    assert world(ANN, "/api/portfolio/p-ann").json()["name"] == "Khách A"
    assert world(ANN, "/api/portfolio/p-bob").status_code == 404
    assert world(BOB, "/api/portfolio/p-ann").status_code == 404
    assert all(world(OWNER, f"/api/portfolio/{p}").status_code == 200 for p in ("p-ann", "p-bob"))
    assert "held" in world(OWNER, "/api/symbol/AAA").json()
    assert not {"held", "signals"} & set(world(ANN, "/api/symbol/AAA").json())


def test_desk_gives_a_client_nothing_about_others(world):
    let_in(world, ANN, "p-ann")
    for path, method in (("", "GET"), ("/quotes", "GET"), ("/notes", "POST")):
        body = {"json": {"key": "fvn.goals.v1", "value": "[]"}} if method == "POST" else {}
        assert world(ANN, "/api/desk/p-bob" + path, method, **body).status_code == 404
        assert world(ANN, "/api/desk/p-ann" + path, method, **body).status_code == 200
    text = world(ANN, "/api/desk/p-ann").text
    assert "Khách A" in text and not any(x in text for x in ("Khách B", "p-bob", "***002", "so-tong"))
    assert "so-tong" not in world(OWNER, "/api/desk/p-bob").text


def test_desk_notes_are_kept_per_viewer(world):
    let_in(world, ANN, "p-ann")
    note = {"key": "fvn.goals.v1", "value": '[{"g":"nhà"}]'}
    assert world(ANN, "/api/desk/p-ann/notes", "POST", json=note).status_code == 200
    assert world(ANN, "/api/desk/p-ann").json()["notes"] == {note["key"]: note["value"]}
    assert world(OWNER, "/api/desk/p-ann").json()["notes"] == {}
    assert world(ANN, "/api/desk/p-ann/notes", "POST", json={"key": "fvn.portfolios.v1", "value": "{}"}).status_code == 400


def test_desk_serves_only_listed_website_files(world):
    for path in ("server/ips.py", "app/core/../../server/ips.py", "data/snapshot.json", "%2e%2e/%2e%2e/.env"):
        assert world.client.get("/desk/" + path).status_code == 404, path


def test_every_route_is_closed_unless_opened_on_purpose(world):
    """Đường API mới mà quên phân quyền thì test này báo."""
    let_in(world, ANN, "p-ann")
    opened = {"/api/overview", "/api/outlook", "/api/symbols", "/api/symbol/{symbol}", "/api/chart/{symbol}", "/api/news", "/api/bulletin",
              "/api/bulletin/{day}/html", "/api/portfolio/{pid}", "/api/me", "/api/desk/{pid}", "/api/desk/{pid}/quotes", "/api/desk/{pid}/notes",
              "/api/market/daily/{symbol}", "/api/market/valuation/{symbol}", "/api/market/macro/{series}", "/api/pulse",
              "/api/signals", "/api/briefs", "/api/briefs/{bid}", "/api/ips-form", "/api/ips/{pid}", "/api/own",
              "/api/xchat/{tg}", "/api/xchat/{tg}/report/{rid}", "/api/xchat/{tg}/image/{rid}",
              "/api/bars/{symbol}", "/api/casts", "/api/casts/{fid}", "/api/plan", "/api/plan/ask"}
    seen = 0
    for route in world.client.app.routes:
        path = route.path
        if "/api/" not in path:
            continue
        url = path.replace("{path:path}", "catalog").replace("{pid}", "p-ann").replace("{cid}", "x").replace("{gid}", "x").replace("{rid}", "x").replace("{tg}", "20").replace("{n}", "1").replace("{run}", "x").replace("{step}", "x").replace("{symbol}", "AAA").replace("{day}", "2026-12-23").replace("{series}", "cpi")
        for method in route.methods - {"HEAD"}:
            seen += 1
            assert world.client.request(method, url).status_code == 401, path
            assert world(ANN, url, method, token="9:fake").status_code == 401, path
            assert world(99, url, method).status_code == 403, path
            if path not in opened or path == "/api/signals" and method == "POST":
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


def test_new_book_shows_at_once_and_keeps_the_same_person(world):
    let_in(world, ANN, "p-ann")
    mine = world.book["portfolios"][0]
    mine["name"], mine["assets"][0]["quantity"] = "KHACH A", 3000  # sổ mới gõ tên không dấu
    assert world(ANN, "/api/portfolio/p-ann").json()["items"][0]["qty"] == 3000
    del world.book["portfolios"][0]  # bán hết, sổ mới không còn tên
    assert world(ANN, "/api/me").json()["portfolios"] == [] and world(ANN, "/api/portfolio/p-ann").status_code == 404


def test_book_version_follows_the_website_store(tmp_path, monkeypatch):
    import sqlite3
    folder = tmp_path / f"data/nexus/{sources.TENANT}"
    folder.mkdir(parents=True)
    monkeypatch.setattr(sources, "FINCEPT", tmp_path)
    monkeypatch.setattr(sources, "_db", lambda name: sqlite3.connect(tmp_path / name))
    monkeypatch.setattr(sources, "_book", ("", {}))
    db = sqlite3.connect(folder / "events.sqlite3")
    db.execute("CREATE TABLE portfolio_outbox(seq INTEGER PRIMARY KEY, body)")
    for n in (1, 2):
        db.execute("INSERT INTO portfolio_outbox VALUES(?,?)", (n, json.dumps({"portfolios": [n]})))
        db.commit()
        assert (sources.book_version(), sources.portfolio_book()["portfolios"]) == (f"o{n}", [n])
    db.close()


def test_client_fills_ips_once_and_only_their_own(world):
    let_in(world, ANN, "p-ann")
    good = {"json": {"answers": {"goal": "a", "confirm": True}}}
    assert world(ANN, "/api/ips-form").json()["questions"][0]["options"] == [["a", "An toàn"], ["b", "Tăng trưởng"]]  # không kèm điểm
    assert world(ANN, "/api/ips/p-ann", "POST", json={"answers": {}}).status_code == 400 and not world.ips.store
    assert world(ANN, "/api/ips/p-bob", "POST", **good).status_code == 404 and world(ANN, "/api/ips/p-bob").status_code == 404
    assert world(ANN, "/api/ips/p-ann", "POST", **good).status_code == 200
    assert world(ANN, "/api/me").json()["noIps"] == [] and world.bot.filled == ["p-ann"]
    assert world(ANN, "/api/ips/p-ann", "POST", **good).status_code == 400
    assert world(OWNER, "/api/ips/p-ann", "POST", **good).status_code == 200
    assert world(ANN, "/api/ips-queue").status_code == 403


def test_signals_start_fresh_and_reach_clients_only_when_shared(world, monkeypatch):
    old = {"signalId": "cu", "symbol": "AAA", "publishedAt": "2026-10-23T09:00:00+07:00"}
    monkeypatch.setattr(sources, "published_signals", lambda: [old])
    monkeypatch.setattr(analytics, "track", lambda *a: {"state": "wait"})
    let_in(world, ANN, "p-ann")
    assert world(OWNER, "/api/signals").json()["items"] == []
    new = {"symbol": "aaa", "side": "BUY", "entry": 12, "stop": 11, "target": 15}
    for bad in ({"stop": 13}, {"symbol": "ZZZ"}, {"entry": 12000, "target": 15000}, {"side": "SELL"}):
        assert world(OWNER, "/api/signals", "POST", json=new | bad).status_code == 400
    sid = world(OWNER, "/api/signals", "POST", json=new).json()["items"][0]["signalId"]
    assert world(ANN, "/api/signals").json()["items"] == []
    world(OWNER, f"/api/signals/{sid}/share", "POST", json={"on": True})
    assert [s["symbol"] for s in world(ANN, "/api/signals").json()["items"]] == ["AAA"]
    world(OWNER, f"/api/signals/{sid}/remove", "POST")
    assert world(OWNER, "/api/signals").json()["items"] == []


def test_site_signals_posted_after_the_start_join_in(world, monkeypatch):
    signals.active()
    later = sources.now().replace(year=2099).isoformat()
    monkeypatch.setattr(sources, "published_signals", lambda: [{"signalId": "web", "symbol": "AAA", "publishedAt": later}])
    assert [(s["signalId"], s["from"], s["shared"]) for s in signals.active()] == [("web", "website", False)]


def test_briefs_keep_client_parts_for_the_owner(world):
    let_in(world, ANN, "p-ann")
    base = {"day": "2026-12-24", "at": "2026-12-24T11:40:00+07:00", "title": "B", "lead": "l", "blocks": [], "private": [{"t": "calls", "x": "Khách B"}], "trouble": ["x"], "called": ["p-bob"], "total": 1}
    for kind in ("morning", "noon"):
        briefs.save(base | {"id": f"2026-12-24-{kind}", "kind": kind, "public": kind != "morning"})
    assert [b["kind"] for b in world(ANN, "/api/briefs").json()] == ["noon"]
    assert world(ANN, "/api/briefs/2026-12-24-morning").status_code == 400
    text = world(ANN, "/api/briefs/2026-12-24-noon").text
    assert not any(x in text for x in ("private", "called", "Khách B", "p-bob"))
    assert "Khách B" in world(OWNER, "/api/briefs/2026-12-24-morning").text


def test_brief_drops_sentences_with_numbers_not_in_the_data(monkeypatch):
    news = [{"kind": "k", "site": "S", "at": "2026-12-24T08:00+07:00", "title": "Tin A", "summary": "tăng 5%", "url": "https://a.vn", "tickers": []}]
    monkeypatch.setattr(briefs, "claude", lambda *a: {"lead": "VN-Index tăng 9,99%", "points": ["Tăng 1,20%", "Tăng 7,77%"], "watch": "sai kiểu",
                        "news": [{"ref": [1], "title": "A", "text": "tăng 5%", "why": "", "topic": "macro"}, {"ref": [9], "title": "bịa", "text": "", "why": ""}, {"ref": [1], "title": "A", "text": "tăng 6%", "why": ""}]})
    got = briefs.story("VN-Index +1,20%", news, "", 5)
    assert got["lead"] == "" and got["points"] == ["Tăng 1,20%"] and got["watch"] == [] and [n["text"] for n in got["news"]] == ["tăng 5%"]


def test_clock_runs_each_brief_once_on_trading_days(world):
    clock, day = briefs.Clock(print), sources.now().replace(year=2026, month=12, day=24, hour=8, minute=21)
    assert clock.due(day) == "morning" and clock.due(day) is None  # vừa thử xong, chưa tới lượt thử lại
    assert clock.due(day.replace(hour=11, minute=36)) == "noon"
    assert briefs.Clock(print).due(day.replace(day=26)) is None and briefs.Clock(print).due(day.replace(hour=7)) is None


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


def test_city_name_is_not_a_ticker():
    assert sources.tickers("TP.HCM đêm Noel, TP HCM mưa", {"HCM"}) == [] and sources.tickers("Mua HCM, FRT", {"HCM", "FRT"}) == ["HCM", "FRT"]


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
    bot.brief_ready({"id": "2026-12-24-noon", "title": "Bản tin trưa", "day": "2026-12-24", "public": True, "lead": "Khách A"})
    bot.brief_ready({"id": "2026-12-24-morning", "title": "Bản tin sáng", "day": "2026-12-24", "public": False, "lead": "Khách A"})
    assert [d["chat"] for m, d in bot.bot.out if m == "send"][6:] == [OWNER, ANN, OWNER]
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

    def wrap(uid, path, method="GET", iv=None, boot=app.boot):
        fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid})}
        head = {"method": method, "path": path, "boot": boot, "auth": "tma " + urlencode(fields | {"hash": auth.sign(fields, TOKEN)})}
        iv = iv or seal.os.urandom(12)
        return iv, pub + iv + go.encrypt(iv, seal.pack(head, b""), None)

    def read(iv, res):
        head, body = seal.unpack(back.decrypt(res.content[:12], res.content[12:], iv))
        return head["status"], json.loads(body)

    client.wrap, client.read, client.sealed = wrap, read, app
    client.open = lambda iv, res: back.decrypt(res.content[:12], res.content[12:], iv)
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


def test_desk_history_uses_store_only_when_it_agrees_with_reference(monkeypatch, tmp_path):
    import sqlite3
    t0 = 1766361600  # 22/12/2025, 0 giờ UTC
    index = {"t": [t0, t0 + 86400], "c": [1, 1]}
    q = quote("AAA", 12, 11)
    monkeypatch.setattr(sources, "quotes", lambda: {"at": sources.now().isoformat(), "rows": {"AAA": q}})
    monkeypatch.setattr(desk, "daily", lambda s: index)
    path = tmp_path / "eod.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE bars(symbol,d,close)")
        db.executemany("INSERT INTO bars VALUES('AAA',?,?)", [(20251222, 11), (20251223, 11.7)])
    monkeypatch.setattr(sources, "_db", lambda _: sqlite3.connect(path))
    assert desk._stored("AAA")["c"] == [11, 12] and desk._stored("AAA")["t"] == index["t"]
    q["ref"] = 10  # vừa chốt quyền: tham chiếu thấp hơn giá phiên trước trong kho
    assert desk._stored("AAA") is None


def test_lunch_break_is_not_shown_as_trading():
    at = lambda day, h, m: datetime(2026, 12, day, h, m, tzinfo=sources.VN)  # noqa: E731
    assert [sources.lunch(at(24, *t)) for t in ((11, 29), (11, 30), (12, 59), (13, 0))] == [False, True, True, False]
    assert sources.in_session(at(24, 12, 0)) and not sources.lunch(at(26, 12, 0))  # 26/12 là thứ Bảy


def test_button_survives_restart_but_old_write_does_not(box, world, tmp_path):
    first, again = seal.load_key(tmp_path / "seal.key"), seal.load_key(tmp_path / "seal.key")
    assert seal.Sealed(None, first).key == seal.Sealed(None, again).key
    assert first.private_numbers().private_value.to_bytes(32, "big") not in (tmp_path / "seal.key").read_bytes()
    (tmp_path / "seal.key").write_bytes(b"hong")
    assert seal.Sealed(None, seal.load_key(tmp_path / "seal.key")).key != seal.Sealed(None, first).key
    iv, packet = box.wrap(OWNER, "/api/access/invite/p-ann", "POST", boot="lan chay truoc")
    head, _ = seal.unpack(box.open(iv, box.post("/box", content=packet)))
    assert head == {"status": 425, "type": "", "boot": box.sealed.boot} and not box.sealed.used and not world.access.data["invites"]


def test_strangers_cannot_fill_memory_or_crash_the_box(box):
    for uid, path in ((99, "/api/own"), (OWNER, "/api/khong-co"), (99, "/api/me")):
        for _ in range(3):
            assert box.post("/box", content=box.wrap(uid, path, "POST")[1]).status_code == 200
    assert not box.sealed.used
    assert box.post("/box", content=box.wrap(OWNER, 5)[1]).status_code == 404


def test_holiday_is_not_shown_as_trading(monkeypatch):
    at = datetime(2027, 2, 8, 10, 0, tzinfo=sources.VN)  # thứ Hai trong Tết, không có trong HOLIDAYS
    assert not sources.in_session(datetime(2027, 1, 1, 10, 0, tzinfo=sources.VN))
    monkeypatch.setattr(sources, "now", lambda: at)
    for bars, live in (([], False), ([{"day": "2027-02-05"}], False), ([{"day": "2027-02-08"}], True)):
        monkeypatch.setattr(sources, "cache", sources.Cache())
        monkeypatch.setattr(sources, "intraday", lambda s, bars=bars: bars)
        assert sources.market_open() is live
    monkeypatch.setattr(sources, "now", lambda: at.replace(hour=9, minute=5))
    monkeypatch.setattr(sources, "intraday", lambda s: [])
    assert sources.market_open()  # đầu phiên chưa có nến là bình thường


def test_brief_never_uses_a_kept_price_board(monkeypatch):
    kept = sources.Cache()
    monkeypatch.setattr(sources, "cache", kept)
    old = (sources.now() - timedelta(minutes=10)).isoformat()
    kept.items["quotes"] = (time.time(), {"at": old, "rows": {}})
    seen = []
    monkeypatch.setattr(briefs.analytics, "overview", lambda: seen.append("quotes" in kept.items) or {"at": old})
    with pytest.raises(sources.SourceError, match="chưa đủ mới"):
        briefs.make("noon")
    assert seen == [False]


def test_chat_loses_the_web_once_it_has_seen_client_data(tmp_path):
    query = ".venv/Scripts/python.exe agent/src/fincept_app/query.py "
    calls = [("WebFetch", {"url": "https://x.test"}, 0), ("Bash", {"command": query + "quote FPT"}, 0), ("Read", {"file_path": str(guard.REPO / "agent/src/swarm/STANDARDS.md")}, 0),
             ("WebSearch", {"query": "FPT"}, 0), ("Bash", {"command": query + "client p-ann"}, 0), ("WebFetch", {"url": "https://x.test"}, 2), ("WebSearch", {"query": "FPT"}, 2)]
    mark = tmp_path / "c.private"
    for tool, args, code in calls:
        got = subprocess.run([sys.executable, guard.__file__, str(mark)], input=json.dumps({"tool_name": tool, "tool_input": args}).encode(), capture_output=True)
        assert got.returncode == code, (tool, got.stderr)
    assert subprocess.run([sys.executable, guard.__file__, str(mark)], input=b"hong", capture_output=True).returncode == 2
    for tool, args in (("Bash", {"command": query + "market && cat Database/x"}), ("Bash", {"command": query + "portfolios"}), ("Grep", {"pattern": "x"}), ("Glob", {"pattern": "C:/x/*"}),
                       ("Read", {"file_path": "agent/src/../../Database/x.csv"}), ("Read", {"file_path": str(guard.VAULT / "40_DanhMuc_GiaoDich/a.md")})):
        assert guard.private(tool, args), (tool, args)
    room = Chats(tmp_path)
    assert "WebFetch" in " ".join(room._args("s", False, "sonnet", "low", tmp_path / "moi"))
    assert "WebFetch" not in " ".join(room._args("s", True, "sonnet", "low", mark)) and "PreToolUse" in json.dumps(chat.settings(mark))


def test_watch_reports_once_and_only_when_it_matters():
    at = datetime(2026, 12, 24, 10, 0, tzinfo=sources.VN)
    five, state, sent = timedelta(minutes=5), {}, []
    for ok in (True, False, False, False, None, True, True):
        state, news = watch.step(state, {"DataPro": ok}, at)
        sent.append([n[0] for n in news])
        at += five
    assert sent == [[], [], ["🔴"], [], [], ["🟢"], []]
    night = {"at": "2026-12-24T22:00:00+07:00"}
    assert watch.step(night, {}, datetime(2026, 12, 25, 8, 0, tzinfo=sources.VN))[1] == []  # tắt qua đêm là bình thường
    assert "22:00 24/12 đến 10:00 25/12" in watch.step(night, {}, datetime(2026, 12, 25, 10, 0, tzinfo=sources.VN))[1][0]


def test_log_file_keeps_what_the_window_shows(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    fincept.quant.keep_log(tmp_path / "app.log")
    print("Lỗi thử")
    assert re.search(r"^\d\d/\d\d [\d:]{8} Lỗi thử$", (tmp_path / "app.log").read_text("utf-8"), re.M)


def test_locked_drive_is_named_instead_of_a_server_error(world, monkeypatch):
    def shut():
        raise OSError(22, "locked", "D:/x", -2144272384)
    monkeypatch.setattr(sources, "book_version", shut)
    monkeypatch.setattr(world.client._transport, "raise_server_exceptions", False)
    res = world(OWNER, "/api/pulse")
    assert res.status_code == 503 and "BitLocker" in res.json()["detail"]
    assert not sources.locked(FileNotFoundError(2, "x"))


def test_morning_brief_reaches_clients_without_the_owner_parts(world, monkeypatch):
    let_in(world, ANN, "p-ann")
    day = sources.now().date().isoformat()
    view = {"title": "Nhận định", "paragraphs": ["Bảo toàn vốn"], "url": "https://bao.vn/a", "source": "Báo", "published": day + "T06:40:00+07:00"}
    monkeypatch.setattr(sources, "bulletin", lambda d=None: {"view": view})
    monkeypatch.setattr(briefs.analytics, "overview", lambda: {"at": sources.now().isoformat()})
    monkeypatch.setattr(briefs, "fresh_news", lambda start: [])
    monkeypatch.setattr(briefs, "_overnight", lambda o: ("", [], "Mở đầu"))
    monkeypatch.setattr(briefs, "story", lambda *a: {"lead": "", "points": ["Điểm"], "news": [], "watch": []})
    monkeypatch.setattr(briefs, "near_signals", lambda: [{"s": "MAT"}])
    monkeypatch.setattr(briefs, "care", lambda *a: [{"id": "p-bob", "name": "Khách B"}])
    monkeypatch.setattr(briefs, "talk", lambda calls: None)
    monkeypatch.setattr(briefs, "held_news", lambda news: [{"s": "AAA", "clients": 2}])
    made = briefs.make("morning")
    briefs.save(made)
    got = world(ANN, "/api/briefs/" + made["id"])
    assert [b["t"] for b in got.json()["blocks"]] == ["text", "view"] and "Bảo toàn vốn" in got.text
    assert not [x for x in ("private", "trouble", "called", "Khách B", "p-bob", "MAT", "clients", "gọi trước", "đang giữ") if x in got.text]
    assert [b["t"] for b in world(OWNER, "/api/briefs/" + made["id"]).json()["private"]] == ["calls", "held", "near"]


def test_market_view_must_be_from_the_same_day(monkeypatch, tmp_path):
    old = {"title": "x", "paragraphs": ["a"], "url": "https://bao.vn/a", "source": "Báo", "published": "2026-12-24T06:40:00+07:00"}
    (tmp_path / "server").mkdir()
    (tmp_path / "server/market_view.py").write_text(f"def fetch():\n    return {old!r}\n", "utf-8")
    monkeypatch.setattr(sources, "FINCEPT", tmp_path)
    monkeypatch.setattr(sources, "bulletin", lambda d=None: {"view": None})
    assert sources.market_view("2026-12-24") == old and sources.market_view("2026-12-25") is None
