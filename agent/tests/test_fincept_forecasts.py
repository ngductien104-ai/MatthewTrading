"""Thẻ Dự Báo: ai thấy câu hỏi nào, câu trả lời vẽ tay, và mô hình vùng giá trên giá giả."""

from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_fincept_app import ANN, BOB, OWNER, TOKEN, FakeBot, let_in, world  # noqa: E402,F401

from src.fincept_app import app as fincept  # noqa: E402
from src.fincept_app import bars15, forecasts, panel, plans, quantcast, sources  # noqa: E402
from src.fincept_app.chat import Chats  # noqa: E402
from src.quant_app.runner import BadRequest  # noqa: E402


def prices(n: int = 900, vol: float = .02, seed: int = 3) -> list[dict]:
    rng, day = np.random.default_rng(seed), date(2023, 1, 2)
    close = 20 * np.exp(np.cumsum(rng.normal(0, vol, n)))
    return [{"d": (day + timedelta(i)).isoformat(), "o": float(c), "h": float(c * (1 + vol / 2)), "l": float(c * (1 - vol / 2)), "c": float(c), "v": 1e6, "adj": 1, "f": 0} for i, c in enumerate(close)]


@pytest.fixture
def desk(world, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sources, "daily", lambda *a, **k: prices())
    world.told = []
    world.casts = forecasts.Forecasts(tmp_path, on_event=lambda kind, f: world.told.append((kind, f["tg"])))
    world.day = [date(2026, 12, 31)]
    world.plans = plans.Plans(tmp_path, today=lambda: world.day[0])
    world.bot, world.pro = FakeBot(), []
    world.bot.pro_asked = lambda: world.pro.append('asked')
    world.bot.pro_opened = lambda uid, until: world.pro.append((uid, until))
    world.client._transport.app = fincept.create_app(Chats(tmp_path), world.access, TOKEN, OWNER, "2:quant", world.bot, casts=world.casts, plans=world.plans)
    let_in(world, ANN, "p-ann")
    let_in(world, BOB, "p-bob")
    world.ask = lambda uid, mode, **kw: world(uid, "/api/casts", "POST", json={"symbol": "aaa", "h": 22, "mode": mode, "text": "AAA thế nào?"} | kw)
    return world


def until(check) -> bool:
    for _ in range(300):
        if check():
            return True
        time.sleep(.01)
    return False


def drawn(**kw) -> dict:
    return {"trend": "up", "note": "**Giữ nền** <b>x</b>", "first": prices()[-260]["d"], "last": prices()[-1]["d"], "drawings": [{"t": "support", "p": [[200, 18.5]]}, {"t": "bars", "p": [[262, 20]], "a": 10, "b": 40, "flip": True}]} | kw


def test_human_question_reaches_the_owner_and_the_drawing_only_its_asker(desk):
    fid = desk.ask(ANN, "human").json()["id"]
    assert until(lambda: desk.told == [("asked", ANN)])
    assert desk(OWNER, "/api/pulse").json()["casts"] == 1 and desk(OWNER, "/api/casts").json()[0]["who"]
    assert desk(BOB, "/api/casts").json() == [] and desk(BOB, f"/api/casts/{fid}").status_code == 404
    assert desk(99, "/api/casts").status_code == desk(99, "/api/bars/AAA").status_code == 403
    assert desk(ANN, f"/api/casts/{fid}/answer", "POST", json=drawn()).status_code == 403  # khách không tự trả lời được
    assert desk(OWNER, f"/api/casts/{fid}/answer", "POST", json=drawn()).status_code == 200
    assert until(lambda: ("answered", ANN) in desk.told)
    assert desk(ANN, "/api/pulse").json()["casts"] == 1 and desk(BOB, "/api/pulse").json()["casts"] == 0 and desk(OWNER, "/api/pulse").json()["casts"] == 0
    got = desk(ANN, f"/api/casts/{fid}").json()
    assert got["status"] == "done" and got["trend"] == "up" and len(got["bars"]) == 260 and got["drawings"][1]["flip"]
    assert "<strong>Giữ nền</strong>" in got["html"] and "<b>" not in got["html"] and not {"who", "note", "tg"} & set(got)
    assert desk(ANN, "/api/pulse").json()["casts"] == 0


def test_bad_drawings_are_refused_and_the_old_answer_stays(desk):
    fid = desk.ask(ANN, "human").json()["id"]
    send = lambda **kw: desk(OWNER, f"/api/casts/{fid}/answer", "POST", json=drawn(**kw)).status_code  # noqa: E731
    assert send(note="", drawings=[]) == 400 and send(last="2020-01-01") == 400
    assert send(drawings=[{"t": "line", "p": [[1, 2]]}]) == 400 and send(drawings=[{"t": "support", "p": [[9999, 2]]}]) == 400
    assert send(drawings=[{"t": "bars", "p": [[261, 20]], "a": 50, "b": 40}]) == 400 and send(drawings=[{"t": "script", "p": []}]) == 422
    assert desk(ANN, f"/api/casts/{fid}").json()["status"] == "waiting"
    assert send() == 200 and send(trend="down", drawings=[]) == 200  # sửa bản đã gửi
    assert desk(ANN, f"/api/casts/{fid}").json()["trend"] == "down"


def test_quant_ai_answers_by_itself_and_never_bothers_the_owner(desk):
    row = desk.ask(ANN, "quant").json()
    assert until(lambda: desk.casts.all[row["id"]]["status"] == "done")
    got = desk(ANN, f"/api/casts/{row['id']}").json()
    assert got["wait"].startswith("Anh chị chờ em ít phút") and len(got["quant"]["fan"]) == 22 and desk.told == []
    assert desk(OWNER, "/api/pulse").json()["casts"] == 0
    assert desk(OWNER, f"/api/casts/{row['id']}/answer", "POST", json=drawn()).status_code == 400
    assert desk.ask(ANN, "quant", symbol="ZZZ").status_code == 404 and desk.ask(ANN, "quant", h=7).status_code == 400 and desk.ask(ANN, "robot").status_code == 400


def test_daily_limit_is_per_client(desk, monkeypatch):
    monkeypatch.setitem(forecasts.A_DAY, "human", 2)
    assert [desk.ask(ANN, "human").status_code for _ in range(3)] == [200, 200, 400]
    assert desk.ask(BOB, "human").status_code == 200 and all(desk.ask(OWNER, "human").status_code == 200 for _ in range(3))


def test_new_listing_is_told_plainly_and_a_restart_leaves_nothing_hanging(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "daily", lambda *a, **k: prices(100))
    fid = desk.ask(ANN, "quant").json()["id"]
    assert until(lambda: desk.casts.all[fid]["status"] == "failed") and "100 phiên" in desk(ANN, f"/api/casts/{fid}").json()["error"]
    f = desk.casts.all[fid] | {"status": "waiting"}
    desk.casts._save(f)
    assert forecasts.Forecasts(tmp_path).all[fid]["status"] == "failed"


def test_range_widens_with_time_and_with_volatility(monkeypatch):
    calm, wild = prices(vol=.01), prices(vol=.03)
    monkeypatch.setattr(sources, "daily", lambda *a, **k: calm)
    a = quantcast.forecast("AAA", 22)
    monkeypatch.setattr(sources, "daily", lambda *a, **k: wild)
    b = quantcast.forecast("AAA", 22)
    width = lambda r, k: (r["fan"][k][4] - r["fan"][k][0]) / r["price"]  # noqa: E731
    assert width(a, 0) < width(a, 10) < width(a, 21) and width(b, 21) > 2 * width(a, 21)
    assert all(row == sorted(row) for row in a["fan"]) and len(quantcast.forecast("AAA", 66)["fan"]) == 66
    assert all(x["price"] > b["price"] for x in b["resist"]) and all(x["price"] < b["price"] for x in b["support"])
    assert all(5 <= x["touch"] <= 95 for x in b["resist"] + b["support"])
    with pytest.raises(BadRequest):
        quantcast.forecast("AAA", 7)


def test_range_holds_the_real_price_about_four_times_in_five(monkeypatch):
    """Giá giả đi ngẫu nhiên: dải 80% phải chứa giá thật quanh 80%."""
    monkeypatch.setattr(sources, "daily", lambda *a, **k: prices(4000))
    assert 74 <= quantcast.forecast("AAA", 5)["past"]["hit"] <= 88


# ---------- AI Technical Agent ----------

def sketch(kept: list[list], h: int = 22, **kw) -> dict:
    now, day = kept[-1][4], lambda k: panel.day_of(k, kept[-1][0])
    return {"trend": "down", "headline": "Giảm về hỗ trợ rồi hồi", "supports": [now * .95], "resistances": [now * 1.06],
            "scenarios": [{"name": "Kịch bản chính", "chance": 50, "path": [[day(8), now * 1.02], [day(h), now * .95]]},
                          {"name": "Hồi phục", "chance": 30, "path": [[day(5), now * .99], [day(h), now * 1.05]]}],
            "lines": [{"type": "trendline", "points": [[kept[-60][0], kept[-60][2]], [day(5), now]]},
                      {"type": "channel", "points": [[kept[-50][0], now], [kept[-5][0], now * 1.01], [kept[-20][0], now * 1.1]]}],
            "plan": [["Vùng mua", "quanh hỗ trợ"], ["Cắt lỗ", "dưới hỗ trợ 3%"]]} | kw


@pytest.fixture
def panelists(desk, tmp_path, monkeypatch):
    """QuantTrading giả: ghi run.json như thật, `finish` kết thúc phiên."""
    monkeypatch.setattr(forecasts, "QUANT", tmp_path / "quant")
    calls = []

    def write(whole: str, **last) -> None:
        folder = tmp_path / "quant/runs/r1"
        folder.mkdir(parents=True, exist_ok=True)
        steps = [{"id": "task-gann", "agent": "gann_analyst", "role": "Gann", "status": "done", "log": [], "error": ""},
                 {"id": panel.LAST_STEP, "agent": "signal_aggregator", "role": "Agg", "status": "running", "log": [{"t": "", "text": "Đọc bars.json"}], "error": ""} | last]
        (folder / "run.json").write_text(json.dumps({"status": whole, "steps": steps}), "utf-8")

    def quant(path: str, body: dict) -> dict:
        calls.append((path, body))
        write("running")
        return {"id": "r1"}

    def finish(fid: str, **kw) -> None:
        folder = tmp_path / "quant/casts" / fid
        kept = json.loads((folder / "bars.json").read_text("utf-8"))["bars"]
        (folder / "forecast.json").write_text(json.dumps(sketch(kept, **kw)), "utf-8")
        report = tmp_path / "quant/runs/r1" / panel.LAST_STEP / "report.md"
        report.parent.mkdir(exist_ok=True)
        report.write_text("**Đồng thuận yếu**", "utf-8")
        write("done", status="done")

    desk.casts.quant, desk.calls, desk.write, desk.finish = quant, calls, write, finish
    watch = forecasts.Forecasts._watch
    monkeypatch.setattr(forecasts.Forecasts, "_watch", lambda self, f: watch(self, f, .02))
    return desk


def test_technical_agent_is_the_owners_alone(panelists):
    assert panelists.ask(ANN, "tech").status_code == 403 and panelists.calls == []
    row = panelists.ask(OWNER, "tech", model="opus").json()
    path, body = panelists.calls[0]
    assert path == "/api/runs" and body["preset"] == panel.PRESET and body["model"] == "opus" and body["values"]["target"] == "AAA"
    assert "forecast.json" in body["note"] and len(body["note"]) <= 4000
    for method, tail in (("GET", ""), ("POST", "/stop"), ("POST", "/resume")):
        assert panelists(ANN, f"/api/casts/{row['id']}{tail}", method).status_code in (403, 404)
    page = panelists(OWNER, f"/api/casts/{row['id']}").json()
    assert page["status"] == "waiting" and [s["role"] for s in page["steps"]] == ["Gann: giá và thời gian", "Tổng hợp và vẽ biểu đồ"] and page["steps"][1]["log"]


def test_technical_agent_drawing_reaches_the_chart(panelists):
    fid = panelists.ask(OWNER, "tech").json()["id"]
    panelists.finish(fid)
    assert until(lambda: panelists.casts.all[fid]["status"] == "done")
    page = panelists(OWNER, f"/api/casts/{fid}").json()
    assert page["trend"] == "down" and [d["t"] for d in page["drawings"]] == ["path", "path", "support", "resist", "line", "channel"]
    main = page["drawings"][0]
    assert main["main"] and main["p"][0] == [259, page["bars"][-1][4]] and main["p"][-1][0] == 259 + 22 and "<strong>" in page["html"]
    assert until(lambda: ("answered", OWNER) in panelists.told)
    assert panelists(ANN, "/api/casts").json() == []


def test_wrong_drawing_keeps_the_report_and_says_so(panelists):
    fid = panelists.ask(OWNER, "tech").json()["id"]
    panelists.finish(fid, trend="up")
    assert until(lambda: panelists.casts.all[fid]["status"] == "done")
    page = panelists(OWNER, f"/api/casts/{fid}").json()
    assert page["drawings"] == [] and "không đạt" in page["error"] and page["html"]


def test_broken_run_can_be_resumed_and_survives_a_restart(panelists, tmp_path):
    fid = panelists.ask(OWNER, "tech").json()["id"]
    panelists.write("failed", status="failed", error="hết hạn mức")
    assert until(lambda: panelists.casts.all[fid]["status"] == "failed") and "hết hạn mức" in panelists.casts.all[fid]["error"]
    assert panelists(OWNER, f"/api/casts/{fid}/resume", "POST").status_code == 200 and panelists.calls[-1][0] == "/api/runs/r1/resume"
    again = forecasts.Forecasts(tmp_path)  # app khởi động lại khi hội đồng còn chạy
    assert again.all[fid]["status"] == "waiting"
    panelists.finish(fid)
    assert until(lambda: again.all[fid]["status"] == "done") and again.all[fid]["drawings"]


@pytest.mark.parametrize("wrong", [
    {"trend": "flat", "scenarios": []}, {"supports": [30_000]}, {"supports": [1e9]}, {"resistances": [1]}, {"plan": []}, {"headline": ""}, {"lines": [{"type": "circle"}]},
    {"lines": [{"type": "trendline", "points": [["1999-01-01", 20], ["2099-01-01", 20]]}]}, {"scenarios": "x"}, {"headline": 5}])
def test_panel_check_refuses_nonsense(wrong):
    kept = [[b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]] for b in prices()[-260:]]
    assert panel.read(json.dumps(sketch(kept)), kept, 22)["trend"] == "down"
    with pytest.raises((ValueError, TypeError)):
        panel.read(json.dumps(sketch(kept, **wrong)), kept, 22)


def test_future_days_skip_weekends_and_fixed_holidays():
    assert panel.day_of(5, "2026-12-25") == "2027-01-04" and panel.day_of(80, "2026-12-25 14:45", bars15.SLOTS["HOSE"]) == "2027-01-04 14:45"
    bars = [["2026-12-24", 1, 1, 1, 1, 1], ["2026-12-25", 1, 1, 1, 1, 1]]
    assert panel.place("2027-01-04", bars) == 6 and panel.place("2027-01-01", bars) == 5


def test_panel_path_cannot_jump_or_go_back_in_time():
    kept = [[b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]] for b in prices()[-260:]]
    good, now, day = sketch(kept), kept[-1][4], lambda k: panel.day_of(k, kept[-1][0])
    for path in ([[day(1), now * .5], [day(22), now * .95]], [[day(9), now], [day(3), now], [day(22), now * .95]], [[day(3), now], [day(60), now * .95]], [[kept[-9][0], now], [day(22), now * .95]]):
        good["scenarios"][0]["path"] = path
        with pytest.raises(ValueError):
            panel.read(json.dumps(good), kept, 22)


# ---------- miễn phí 1 tháng rồi Pro ----------

def test_free_month_starts_at_the_first_question_then_locks(desk):
    plan = lambda uid=ANN: desk(uid, "/api/plan").json()  # noqa: E731
    assert plan()["kind"] == "new"
    desk.day[0] = date(2027, 1, 31)  # vào app từ lâu nhưng chưa hỏi thì chưa tính
    assert desk.ask(ANN, "quant", symbol="ZZZ").status_code == 404 and plan()["kind"] == "new"
    fid = desk.ask(ANN, "quant").json()["id"]
    assert plan() | {"left": 0} == {"kind": "trial", "until": "2027-02-28", "left": 0, "asked": None, "was_pro": False}
    desk.day[0] = date(2027, 2, 28)
    assert desk.ask(ANN, "human").status_code == 200
    desk.day[0] = date(2027, 3, 1)
    for mode in ("human", "quant"):
        r = desk.ask(ANN, mode)
        assert r.status_code == 400 and "Pro" in r.json()["detail"]
    assert desk(ANN, f"/api/casts/{fid}").status_code == 200 and len(desk(ANN, "/api/casts").json()) == 2  # cái cũ vẫn xem được
    assert desk.ask(BOB, "human").status_code == 200 and desk.ask(OWNER, "quant").status_code == 200


def test_pro_is_opened_by_the_owner_only_and_adds_up(desk):
    desk.ask(ANN, "human")
    desk.day[0] = date(2027, 2, 10)
    assert desk(ANN, f"/api/clients/{ANN}/pro", "POST", json={"months": 12}).status_code == 403
    for _ in range(3):
        assert desk(ANN, "/api/plan/ask", "POST").json()["asked"]
    assert desk.pro == ["asked"]
    people = desk(OWNER, f"/api/clients/{ANN}/pro", "POST", json={"months": 1}).json()["people"]
    mine = next(p["plan"] for p in people if p["tg"] == ANN)
    assert mine["kind"] == "pro" and mine["until"] == "2027-03-10" and mine["asked"] is None and desk.pro[-1] == (ANN, "2027-03-10")
    assert desk.ask(ANN, "human").status_code == 200 and desk.ask(ANN, "tech").status_code == 403
    desk(OWNER, f"/api/clients/{ANN}/pro", "POST", json={"months": 3})
    assert desk(ANN, "/api/plan").json()["until"] == "2027-06-10"
    assert desk(OWNER, f"/api/clients/{ANN}/pro", "POST", json={"months": 5}).status_code == 400 and desk(OWNER, "/api/clients/12345/pro", "POST", json={"months": 1}).status_code == 400
    desk.day[0] = date(2027, 6, 11)
    assert desk(ANN, "/api/plan").json()["kind"] == "over" and desk.ask(ANN, "human").status_code == 400


def test_paid_month_follows_the_free_one_and_is_kept_on_disk(desk, tmp_path):
    desk.ask(ANN, "human")
    desk(OWNER, f"/api/clients/{ANN}/pro", "POST", json={"months": 1})
    again = plans.Plans(tmp_path, today=lambda: desk.day[0])
    assert again.state(ANN)["until"] == "2027-02-28"
    desk(OWNER, f"/api/clients/{ANN}/pro", "POST", json={"months": 0})
    assert desk(ANN, "/api/plan").json()["kind"] == "trial"
    for g in [g for g in desk.access.grants() if g["tg"] == ANN]:  # thu hồi rồi mời lại: không có thêm tháng miễn phí
        desk.access.revoke(g["id"])
    let_in(desk, ANN, "p-ann")
    desk.day[0] = date(2027, 3, 5)
    assert desk(ANN, "/api/plan").json()["kind"] == "over"


# ---------- khung 15 phút ----------

def fives(days: int = 120, end: date = date(2026, 12, 25), ends_only: bool = False, vol: float = .002, seed: int = 5) -> list[dict]:
    """Nến 5 phút thô kiểu DataPro; phiên đầu ngày biến động mạnh hơn. `ends_only`: nến 15 phút ghi theo giờ kết thúc."""
    rng, out, price = np.random.default_rng(seed), [], 20.0
    dates = [end - timedelta(k) for k in range(days * 2) if (end - timedelta(k)).weekday() < 5][:days][::-1]
    marks = [*range(555, 690, 5), *range(780, 870, 5), 885] if not ends_only else [*range(555, 691, 15), *range(795, 871, 15), 885]
    for d in dates:
        base = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
        for m in marks:
            was, price = price, price * float(np.exp(rng.normal(0, vol * (5 if m == 555 else 1))))
            out.append({"TRADING_TIME": str(base + m * 60), "OPEN_PX": was, "HIGH_PX": max(was, price) * 1.001, "LOW_PX": min(was, price) * .999, "CLOSE_PX": price, "VOL": 1e5})
    return out


@pytest.fixture
def quarter(panelists, monkeypatch):
    panelists.raw = fives()
    real = sources.quotes()["rows"]
    monkeypatch.setattr(sources, "quotes", lambda: {"at": "", "rows": {k: v | {"ex": "HOSE"} for k, v in real.items()}})
    monkeypatch.setattr(sources, "datapro", lambda path, *a: panelists.raw)
    monkeypatch.setattr(sources, "daily", lambda *a, **k: [b | {"d": (date(2026, 12, 25) - timedelta(899 - i)).isoformat()} for i, b in enumerate(prices())])
    monkeypatch.setattr(sources, "now", lambda: datetime(2026, 12, 26, 10, tzinfo=sources.VN))
    return panelists


def test_quarter_bars_are_regular_whatever_way_datapro_labels_them():
    marks = bars15.SLOTS["HOSE"]
    a = bars15.merge(fives(3), marks)
    b = bars15.merge(fives(3, ends_only=True), marks)
    assert list(a.d.str[11:]) == list(b.d.str[11:]) == marks * 3 and len(marks) == 16
    raw = fives(3)
    del raw[60:63]  # ba nến 5 phút không có giao dịch
    c = bars15.merge(raw, marks)
    assert len(c) == 48 and (c.v == 0).sum() <= 1 and (c.h >= c.l).all()
    assert a.o.iloc[0] == raw[0]["OPEN_PX"] and a.c.iloc[-1] == raw[-1]["CLOSE_PX"] and a.v.sum() == pytest.approx(1e5 * len(fives(3)))
    assert len(bars15.hourly(a)) == 3 * 5


def test_quarter_bars_drop_the_one_still_forming_and_refuse_late_data(quarter, monkeypatch):
    now = lambda *t: monkeypatch.setattr(sources, "now", lambda: datetime(2026, 12, *t, tzinfo=sources.VN))  # noqa: E731
    today = [r for r in quarter.raw if datetime.fromtimestamp(int(r["TRADING_TIME"]), timezone.utc).strftime("%d%H%M") <= "251010" or int(r["TRADING_TIME"]) < 1798156800]
    quarter.raw = today
    now(25, 10, 12)
    assert bars15.load("AAA")[0].d.iloc[-1] == "2026-12-25 09:45"
    now(25, 10, 16)
    assert bars15.load("AAA")[0].d.iloc[-1] == "2026-12-25 10:00"
    now(26, 10)
    quarter.raw = fives(end=date(2026, 12, 23))
    with pytest.raises(BadRequest, match="23/12.*25/12"):
        bars15.load("AAA")
    monkeypatch.setattr(sources, "quotes", lambda: {"rows": {"G-GOLD": {"ex": "GLOBE"}}})
    with pytest.raises(BadRequest, match="Việt Nam"):
        bars15.load("G-GOLD")


def test_quant_ai_on_quarter_bars(quarter):
    for h, n in ((1, 16), (5, 80)):
        fid = quarter.ask(ANN, "quant", tf="15m", h=h).json()["id"]
        assert until(lambda: quarter.casts.all[fid]["status"] != "waiting")
        page = quarter(ANN, f"/api/casts/{fid}").json()
        assert page["status"] == "done" and page["tf"] == "15m" and len(page["quant"]["fan"]) == n and len(page["bars"]) == 340 and page["slots"][0] == "09:15"
        width = [q[4] - q[0] for q in page["quant"]["fan"]]
        assert width == sorted(width) and width[0] > .3 * width[15]  # nến kế tiếp là đầu phiên, gồm khoảng hở qua đêm
    assert quarter.ask(ANN, "quant", tf="15m", h=22).status_code == 400 and quarter.ask(ANN, "quant", tf="1d", h=1).status_code == 400
    assert quarter.ask(ANN, "quant", tf="5m", h=1).status_code == 422
    assert quarter.ask(ANN, "tech", tf="15m", h=1).status_code == 403


def test_drawing_on_quarter_bars_stays_put_when_new_bars_arrive(quarter):
    full = quarter.raw
    quarter.raw = full[:-1]
    seen = quarter(OWNER, "/api/bars/AAA?tf=15m").json()
    fid = quarter.ask(ANN, "human", tf="15m", h=5).json()["id"]
    quarter.raw = full  # có thêm nến trong lúc vẽ
    body = drawn(first=seen["bars"][0][0], last=seen["bars"][-1][0], drawings=[{"t": "line", "p": [[300, 20], [400, 21]]}])
    assert quarter(OWNER, f"/api/casts/{fid}/answer", "POST", json=body).status_code == 200
    page = quarter(ANN, f"/api/casts/{fid}").json()
    assert page["bars"] == seen["bars"] and page["slots"] == seen["slots"] and len(quarter(OWNER, "/api/bars/AAA").json()["bars"]) == 260
    assert quarter(OWNER, f"/api/casts/{fid}/answer", "POST", json=body | {"first": "2020-01-01 09:15", "last": "2020-01-02 09:15"}).status_code == 400


def test_technical_agent_on_quarter_bars_shares_full_history(quarter, tmp_path):
    fid = quarter.ask(OWNER, "tech", tf="15m", h=5).json()["id"]
    note, folder = quarter.calls[0][1]["note"], tmp_path / "quant/casts" / fid
    assert len(note) <= 4000 and "M15" in quarter.calls[0][1]["values"]["timeframe"] and all(k in note for k in ("gia_15m.csv", "gia_1h.csv", "gia_1d.csv", "14:45"))
    assert len((folder / "gia_15m.csv").read_text().splitlines()) == 1 + 120 * 16 and len((folder / "gia_1d.csv").read_text().splitlines()) == 901
    kept = json.loads((folder / "bars.json").read_text("utf-8"))
    bars, marks, now = kept["bars"], kept["slots"], kept["bars"][-1][4]
    day = lambda k: panel.day_of(k, bars[-1][0], marks)  # noqa: E731
    assert day(1) == "2026-12-28 09:15" and day(16) == "2026-12-28 14:45" and day(17) == "2026-12-29 09:15" and kept["h"] == 80
    paths = [{"name": "A", "chance": 60, "path": [[day(10), now * .99], [day(80), now * .97]]}, {"name": "B", "chance": 30, "path": [[day(20), now], [day(80), now * 1.03]]}]
    good = {"trend": "down", "headline": "x", "scenarios": paths, "supports": [], "resistances": [], "plan": [["a", "b"]],
            "lines": [{"type": "trendline", "points": [[bars[5][0], now], [bars[300][0], now]]}]}
    (folder / "forecast.json").write_text(json.dumps(good), "utf-8")
    got = panel.load(folder)["drawings"]
    assert [p[0] for p in got[0]["p"]] == [339, 349, 419] and [p[0] for p in got[-1]["p"]] == [5, 300]
    for bad in ([[day(10), now * .5], [day(80), now * .97]], [["2026-12-28", now], [day(80), now * .97]], [[day(16), now], [day(17), now * .97]]):
        with pytest.raises(ValueError):
            panel.read(json.dumps(good | {"scenarios": [paths[0] | {"path": bad}, paths[1]]}), bars, 80, marks)
