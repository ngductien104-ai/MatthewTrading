"""Khách mới và Xsigma Chat: link dùng thử, danh mục tự nhập, và phòng chat riêng của từng khách với chủ app."""

from __future__ import annotations

import base64
import io
import json
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from test_fincept_app import ANN, BOB, OWNER, TOKEN, FakeBot, let_in, world  # noqa: E402,F401

from src.fincept_app import app as fincept  # noqa: E402
from src.fincept_app import own, xchat  # noqa: E402
from src.fincept_app.chat import Chats  # noqa: E402
from src.quant_app import runner  # noqa: E402

REPORT = "# AAA\n\nBáo cáo thử.\n\n```chart\n{\"type\": \"bar\"}\n```\n\n<script>x</script>"


def guest(world, uid: int) -> dict:  # noqa: F811
    trial = world.access.set_trial(True)
    return world.access.claim(trial["code"], uid, f"Khách {uid}")


def test_trial_link_lets_many_in_at_once_and_shows_nobody_elses_book(world):  # noqa: F811
    first, second = guest(world, ANN), guest(world, BOB)
    assert first["status"] == second["status"] == "active" and guest(world, ANN)["id"] == first["id"]
    me = world(ANN, "/api/me").json()
    assert me["portfolios"] == [f"me-{ANN}"] and me["own"] == f"me-{ANN}" and me["noIps"] == []
    for path in (f"/api/portfolio/me-{BOB}", "/api/portfolio/p-ann", f"/api/desk/me-{BOB}"):
        assert world(ANN, path).status_code == 404, path
    assert world(ANN, f"/api/ips/me-{ANN}").status_code == 400
    assert world(ANN, "/api/clients").status_code == world(ANN, "/api/portfolios").status_code == 403


def test_trial_link_can_be_renewed_closed_and_a_revoked_guest_stays_out(world):  # noqa: F811
    old = world(OWNER, "/api/trial", "POST", json={"on": True}).json()["trial"]["link"].split("start=")[1]
    grant = world.access.claim(old, ANN, "A")
    new = world(OWNER, "/api/trial", "POST", json={"on": True, "renew": True}).json()["trial"]["link"].split("start=")[1]
    assert new != old and world.access.claim(old, BOB, "B") is None and world(ANN, "/api/me").status_code == 200
    world(OWNER, f"/api/access/{grant['id']}/revoke", "POST")
    assert world(ANN, "/api/me").status_code == 403 and world.access.claim(new, ANN, "A") is None
    world(OWNER, "/api/trial", "POST", json={"on": False})
    assert world.access.claim(new, BOB, "B") is None


def test_empty_trial_code_never_opens_the_door(world):  # noqa: F811
    assert world.access.claim("", ANN, "A") is None
    world.access.data["trial"] = {"code": "", "on": True}
    assert world.access.claim("", ANN, "A") is None


def test_guest_enters_own_portfolio(world):  # noqa: F811
    guest(world, ANN)
    empty = world(ANN, f"/api/portfolio/me-{ANN}").json()
    assert empty["items"] == [] and empty["self"] and empty["total"]["value"] == 0
    save = lambda uid, *rows: world(uid, "/api/own", "POST", json={"rows": [dict(zip(("symbol", "quantity", "cost"), r)) for r in rows]})  # noqa: E731
    got = save(ANN, (" aaa ", 1000, 10_000)).json()  # gõ giá vốn bằng đồng vẫn hiểu
    assert got["items"][0]["s"] == "AAA" and got["items"][0]["cost"] == 10 and got["total"]["value"] == 0.012 and got["total"]["pnl"] == pytest.approx(0.002)
    for bad in ([("ZZZ", 1, 1)], [("AAA", 0, 1)], [("AAA", 1.5, 1)], [("AAA", 1, 1), ("aaa", 2, 2)], [("AAA", 1, -5)]):
        assert save(ANN, *bad).status_code == 400, bad
    assert world(ANN, f"/api/portfolio/me-{ANN}").json()["items"][0]["qty"] == 1000  # nhập sai thì danh mục cũ còn nguyên
    assert world(OWNER, f"/api/portfolio/me-{ANN}").json()["total"]["value"] == 0.012
    book = world(ANN, f"/api/desk/me-{ANN}").json()["store"]["portfolios"]
    assert len(book) == 1 and book[0]["transactions"] == [] and book[0]["assets"][0]["avgCost"] == 10  # thiếu một mục là bàn Portfolio trống trơn
    assert world(OWNER, "/api/portfolios").json()["total"]["clients"] == 2  # sổ của chủ app không đổi
    let_in(world, BOB, "p-bob")
    assert save(BOB, ("AAA", 1, 1)).status_code == 404 and save(OWNER, ("AAA", 1, 1)).status_code == 404


def test_own_ids_are_strict():
    assert own.is_own("me-20") and not own.is_own("me-20/../x") and not own.is_own("p-ann") and own.find("p-ann") is None


# ---------- Xsigma Chat ----------

@pytest.fixture
def chat(world, tmp_path, monkeypatch):  # noqa: F811
    """`world` có hai khách, một báo cáo QuantTrading đã xong, và sổ ghi các lần bot nhắc."""
    monkeypatch.setattr(runner, "DATA", tmp_path / "quant")
    folder = tmp_path / "quant" / "runs" / "r1"
    (folder / "last").mkdir(parents=True)
    step = {"status": "done", "role": "Chủ tọa", "ended": "2026-12-24T10:00:00"}
    (folder / "run.json").write_text(json.dumps({"id": "r1", "title": "Hội đồng", "subject": "Có nên mua AAA?", "status": "done", "created": "2026-12-24T09:00:00", "ended": "2026-12-24T10:00:00",
                                                 "steps": [{"id": "first", "deps": [], **step}, {"id": "last", "deps": ["first"], **step}]}), "utf-8")
    (folder / "last" / "report.md").write_text(REPORT, "utf-8")
    world.told = []
    world.rooms = xchat.Rooms(tmp_path, on_message=lambda uid, side: world.told.append((uid, side)))
    world.client._transport.app = fincept.create_app(Chats(tmp_path), world.access, TOKEN, OWNER, "2:quant", FakeBot(), rooms=world.rooms)
    let_in(world, ANN, "p-ann")
    let_in(world, BOB, "p-bob")
    world.say = lambda uid, tg, text="", *items: world(uid, f"/api/xchat/{tg}", "POST", json={"text": text, "items": list(items)})
    return world


def told(world, n: int) -> list:  # noqa: F811
    for _ in range(50):
        if len(world.told) >= n:
            break
        time.sleep(.01)
    return world.told


def test_question_reaches_the_owner_and_the_answer_only_its_asker(chat):
    assert chat.say(ANN, ANN, "Nên giữ AAA không?").status_code == 200
    assert told(chat, 1) == [(ANN, "master")]
    first = chat(OWNER, "/api/inbox").json()[0]
    assert (first["tg"], first["unread"], first["last"], first["mine"]) == (ANN, 1, "Nên giữ AAA không?", False)
    assert chat(OWNER, "/api/pulse").json()["unread"] == 1
    room = chat(OWNER, f"/api/xchat/{ANN}").json()
    assert room["person"]["books"] == ["Khách A"] and room["messages"][0]["text"] == "Nên giữ AAA không?"
    assert chat(OWNER, "/api/pulse").json()["unread"] == 0
    chat.say(OWNER, ANN, "**Giữ**, dừng lỗ 10")
    assert chat(ANN, "/api/pulse").json()["unread"] == 1 and chat(BOB, "/api/pulse").json()["unread"] == 0
    got = chat(ANN, f"/api/xchat/{ANN}?after=1").json()
    assert "<strong>Giữ</strong>" in got["messages"][0]["html"] and got["person"] is None and got["seen"] == 2
    assert chat(ANN, "/api/pulse").json()["unread"] == 0
    assert chat(OWNER, f"/api/xchat/{ANN}").json()["seen"] == 2


def test_client_cannot_touch_another_room_or_the_inbox(chat):
    chat.say(BOB, BOB, "riêng của B")
    assert chat(ANN, f"/api/xchat/{BOB}").status_code == chat.say(ANN, BOB, "x").status_code == 404
    assert chat(ANN, f"/api/xchat/{BOB}/report/{'0' * 16}").status_code == 404
    for path in ("/api/inbox", "/api/reports", "/api/reports/r1/last", "/api/chats"):
        assert chat(ANN, path).status_code == 403, path
    assert chat(ANN, f"/api/xchat/{ANN}/recall/1", "POST").status_code == 403
    assert "riêng" not in chat(ANN, f"/api/xchat/{ANN}").text
    assert chat(OWNER, "/api/xchat/999").status_code == 404


def test_report_is_a_snapshot_only_its_client_can_read(chat, tmp_path):
    assert chat(OWNER, "/api/reports").json()[0] | {"at": ""} == {"run": "r1", "step": "last", "title": "Có nên mua AAA?", "by": "Hội đồng, Chủ tọa", "at": ""}
    item = {"kind": "report", "run": "r1", "step": "last"}
    assert chat.say(ANN, ANN, "x", item).status_code == 400  # khách không tự lấy báo cáo trong kho
    assert chat.say(OWNER, ANN, "", item).status_code == 200
    (tmp_path / "quant/runs/r1/last/report.md").write_text("đã sửa", "utf-8")
    sent = chat(ANN, f"/api/xchat/{ANN}").json()["messages"][0]["items"][0]
    page = chat(ANN, f"/api/xchat/{ANN}/report/{sent['id']}").json()
    assert "language-chart" in page["html"] and "<script>" not in page["html"] and page["title"] == "Có nên mua AAA?"
    assert set(sent) == {"kind", "id", "title", "by"}
    assert chat(BOB, f"/api/xchat/{BOB}/report/{sent['id']}").status_code == 400
    assert chat(ANN, f"/api/xchat/{ANN}/report/..%2F..%2Faccess").status_code in (400, 404)
    for bad in ({"run": "../r1", "step": "last"}, {"run": "r1", "step": "../last"}, {"run": "r1", "step": "first"}):
        assert chat.say(OWNER, ANN, "", {"kind": "report", **bad}).status_code == 400, bad


def test_owner_cannot_attach_someone_elses_portfolio_by_mistake(chat):
    assert chat.say(OWNER, ANN, "", {"kind": "book", "pid": "p-bob"}).status_code == 400
    assert chat.say(ANN, ANN, "", {"kind": "book", "pid": "p-bob"}).status_code == 400
    assert chat.say(ANN, ANN, "", {"kind": "book", "pid": "p-ann"}, {"kind": "chart", "symbol": " aaa "}).json()["messages"][0]["items"] == [{"kind": "book", "pid": "p-ann"}, {"kind": "chart", "symbol": "AAA"}]
    assert chat.say(ANN, ANN, "", {"kind": "chart", "symbol": "ZZZ"}).status_code == 404


def test_recall_wipes_the_text_and_the_report(chat, tmp_path):
    chat.say(OWNER, ANN, "nhầm khách", {"kind": "report", "run": "r1", "step": "last"})
    rid = chat(ANN, f"/api/xchat/{ANN}").json()["messages"][0]["items"][0]["id"]
    assert chat(OWNER, f"/api/xchat/{ANN}/recall/1", "POST").status_code == 200
    got = chat(ANN, f"/api/xchat/{ANN}?after=1").json()
    assert got["gone"] == [1] and chat(ANN, f"/api/xchat/{ANN}/report/{rid}").status_code == 400
    assert "nhầm" not in (tmp_path / "xchat" / f"{ANN}.json").read_text("utf-8")
    chat.say(ANN, ANN, "của khách")
    assert chat(OWNER, f"/api/xchat/{ANN}/recall/2", "POST").status_code == 400  # không xoá lời của khách


def shot(fmt="PNG", size=(40, 20), **kw) -> dict:
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, fmt, **kw)
    return {"kind": "image", "data": base64.b64encode(out.getvalue()).decode()}


def test_owner_sends_a_picture_only_that_client_can_open(chat, tmp_path):
    exif = Image.Exif()
    exif[0x010E] = "bi mat trong anh"
    assert chat.say(OWNER, ANN, "", shot("JPEG", exif=exif)).status_code == 200
    item = chat(ANN, f"/api/xchat/{ANN}").json()["messages"][0]["items"][0]
    assert set(item) == {"kind", "id", "w", "h"} and (item["w"], item["h"]) == (40, 20)
    got = chat(ANN, f"/api/xchat/{ANN}/image/{item['id']}")
    assert got.headers["content-type"] == "image/webp" and got.content[8:12] == b"WEBP" and b"bi mat" not in got.content
    assert chat(BOB, f"/api/xchat/{ANN}/image/{item['id']}").status_code == 404
    assert chat(BOB, f"/api/xchat/{BOB}/image/{item['id']}").status_code == 400
    assert chat(OWNER, "/api/inbox").json()[0]["last"] == "Ảnh"
    for bad in ({"data": "%%%"}, {"data": base64.b64encode(b"<svg onload=x>").decode()}, shot("GIF"), shot(size=(6000, 5000))):
        assert chat.say(OWNER, ANN, "", {"kind": "image"} | bad).status_code == 400
    assert chat.say(OWNER, ANN, "", *[shot()] * 6).status_code == 400
    chat(OWNER, f"/api/xchat/{ANN}/recall/1", "POST")
    assert not list((tmp_path / "xchat" / str(ANN)).glob("*.webp"))


def test_client_pictures_reach_only_the_owner_and_have_a_daily_limit(chat, monkeypatch):
    monkeypatch.setattr(xchat, "IMAGES_A_DAY", 3)
    item = chat.say(ANN, ANN, "xem giúp", shot(), shot()).json()["messages"][0]["items"][0]
    assert chat(OWNER, f"/api/xchat/{ANN}/image/{item['id']}").status_code == 200
    assert chat(BOB, f"/api/xchat/{ANN}/image/{item['id']}").status_code == 404
    assert chat.say(ANN, BOB, "", shot()).status_code == 404
    assert "tối đa 3 ảnh" in chat.say(ANN, ANN, "", shot(), shot()).text
    assert chat.say(ANN, ANN, "", shot()).status_code == 200 and chat.say(ANN, ANN, "chữ").status_code == 200
    assert chat.say(OWNER, ANN, "", shot(), shot()).status_code == 200  # giới hạn không tính cho chủ app


def test_reply_quotes_the_message_and_loses_it_on_recall(chat):
    def say(uid, text, reply):
        return chat(uid, f"/api/xchat/{ANN}", "POST", json={"text": text, "reply": reply})
    chat.say(ANN, ANN, "Tìm điểm mua an toàn cho AAA")
    assert say(OWNER, "**Chờ** vùng 10", 1).json()["messages"][-1]["re"] == {"n": 1, "from": "client", "line": "Tìm điểm mua an toàn cho AAA"}
    assert say(ANN, "vâng", 2).json()["messages"][-1]["re"]["line"] == "Chờ vùng 10"
    assert say(OWNER, "x", 99).status_code == 400
    chat(OWNER, f"/api/xchat/{ANN}/recall/2", "POST")
    assert "vùng 10" not in chat(ANN, f"/api/xchat/{ANN}").text and say(ANN, "x", 2).status_code == 400


def test_messages_are_limited_and_html_stays_text(chat):
    assert chat.say(ANN, ANN, "  ").status_code == chat.say(ANN, ANN, "a" * 4001).status_code == 400
    chat.say(OWNER, ANN, "<img src=x onerror=1>\n![a](http://x/y.png) [b](javascript:1)")
    html = chat(ANN, f"/api/xchat/{ANN}").json()["messages"][0]["html"]
    assert "<img" not in html and 'href="javascript' not in html
    assert [chat.say(ANN, ANN, "x").status_code for _ in range(11)] == [200] * 10 + [400]


def test_revoked_client_is_shut_out_but_the_owner_keeps_the_history(chat):
    chat.say(ANN, ANN, "chào")
    gid = next(g["id"] for g in chat.access.grants() if g["tg"] == ANN)
    chat(OWNER, f"/api/access/{gid}/revoke", "POST")
    assert chat(ANN, f"/api/xchat/{ANN}").status_code == chat.say(ANN, ANN, "x").status_code == 403
    assert chat(OWNER, f"/api/xchat/{ANN}").json()["person"]["closed"] and chat.say(OWNER, ANN, "x").status_code == 400


def test_bot_reminds_without_piling_up_or_leaking(chat, monkeypatch):
    chat.say(ANN, ANN, "một")
    chat.say(ANN, ANN, "hai")
    chat(OWNER, f"/api/xchat/{ANN}")
    chat.say(ANN, ANN, "ba")  # chủ app đang mở phòng
    time.sleep(.05)
    assert told(chat, 1) == [(ANN, "master")]
    chat.rooms.seen[ANN, "master"] = time.time() - 60
    chat.rooms.told[ANN, "master"] = time.time() - 120
    chat.say(ANN, ANN, "bốn")  # đã đọc rồi rời đi thì nhắc lại
    assert told(chat, 2) == [(ANN, "master")] * 2
    sent = []
    bot = fincept.Telegram.__new__(fincept.Telegram)
    bot.owner = OWNER
    bot.notify = lambda uid, *rest: sent.append((uid, " ".join(rest)))
    bot.xchat(ANN, "master")
    bot.xchat(ANN, "client")
    assert [uid for uid, _ in sent] == [OWNER, ANN] and not any(w in text for _, text in sent for w in ("một", "Khách A", "AAA"))


def test_rooms_survive_a_restart(chat, tmp_path):
    chat.say(ANN, ANN, "còn đây")
    again = xchat.Rooms(tmp_path)
    assert again.last(ANN)["text"] == "còn đây" and again.unread(ANN, "master") == 1
