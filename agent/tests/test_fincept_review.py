"""Sổ sự kiện: chọn báo cáo, kiểm mốc Claude rút ra, so giá và chỉ nhắn một lần."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime

import pytest

from src.fincept_app import review, sources

BORN = date(2026, 12, 1)
AT = datetime(2026, 12, 24, 15, 20, tzinfo=sources.VN)  # thứ Năm


def bar(d: str, c: float, lo: float | None = None, hi: float | None = None, adj: float = 1) -> dict:
    return {"d": d, "c": c, "l": lo or c, "h": hi or c, "adj": adj}


def price(**kw) -> dict:
    raw = {"symbol": "aaa", "event": "Cắt", "review": "Bán", "type": "price"} | kw
    return review.clean(raw, review.numbers("cắt 16.800 đồng, vùng 57,5–58,3, chỉ số 1.586"), "", BORN)


def test_numbers_not_in_the_report_are_dropped():
    assert price(op="<", high=16.8)["symbol"] == "AAA" and price(op="in", low=57.5, high=58.3) and price(op="<", high=1586)
    assert price(op="<", high=16.5) is None and price(op="in", low=58.3, high=57.5) is None
    assert price(op="<", low=16.8) is None and price(op="<", high="nhiều") is None and price(op="?", high=16.8) is None


def test_dates_the_report_does_not_spell_out_are_marked_as_guesses():
    def get(d, text):
        return review.clean({"symbol": "A", "event": "KQKD", "type": "date", "date": d}, set(), text, BORN)
    assert get("2027-01-21", "ĐHCĐ 21/01/2027")["assumed"] is False and get("2027-01-25", "cuối tháng 1")["assumed"] is True
    assert get("2026-11-30", "30/11") is None and get("cuối năm", "") is None


def test_only_the_conclusion_of_a_team_run_is_read():
    team = [f"10_CoPhieu/A/PTKT/A_{n}.md" for n in ("01_classic", "03_gann", "06_aggregator")]
    assert review.choose([*team, "20_Nganh/X/ghi_chu.md"]) == [team[2], "20_Nganh/X/ghi_chu.md"]


def test_price_rules(monkeypatch):
    rows = [bar("2026-12-01", 20), bar("2026-12-17", 17.0), bar("2026-12-18", 16.5), bar("2026-12-21", 17.0, 16.0, 17.5), bar("2026-12-23", 16.7), bar("2026-12-24", 16.6)]
    monkeypatch.setattr(sources, "daily", lambda s, n: rows)

    def when(at=AT, **kw):
        e = price(op="<", high=16.8) | kw
        b = review.reached(e, review.bars(e, BORN.isoformat(), at), at)
        return b and b["d"]
    assert when() == "2026-12-18" and when(closes=2) == "2026-12-24"
    assert when(high=17.0) == "2026-12-18"  # đúng bằng mốc chưa phải là dưới
    assert [b["d"] for b in review.bars(price(op="<", high=16.8), "2026-12-24", AT, True)] == ["2026-12-24"] and not review.bars(price(op="<", high=16.8), "2026-12-24", AT)
    assert when(closes=2, at=AT.replace(hour=11)) is None  # nến hôm nay chưa đóng
    assert when(basis="week") == "2026-12-18" and when(basis="week", **{"from": "2026-12-19"}) is None  # tuần này chưa hết
    assert when(basis="week", at=AT.replace(day=25), **{"from": "2026-12-19"}) == "2026-12-24"
    assert when(op="in", low=16.0, high=16.1) == "2026-12-21" and when(until="2026-12-17") is None


def test_levels_follow_a_split_unless_the_report_already_did(monkeypatch):
    """Chia đôi sau ngày báo cáo: giá điều chỉnh 10 là 20 trên thang cũ."""
    monkeypatch.setattr(sources, "daily", lambda s, n: [bar("2026-12-01", 10, adj=2), bar("2026-12-10", 10)])
    e = price(op="<", high=16.8)
    assert review.bars(e, "2026-12-01", AT)[0]["c"] == 20 and review.reached(e, review.bars(e, "2026-12-01", AT), AT) is None
    assert review.bars(e | {"after_ex": True}, "2026-12-01", AT)[0]["c"] == 10
    assert review.rule(e, 2) == "đóng dưới 8,4"


@pytest.fixture
def world(tmp_path, monkeypatch):
    vault, data, sent = tmp_path / "vault", tmp_path / "data", []
    for name in ("10_CoPhieu/A/A_BaoCao_2026-12-01.md", "45_QuantTrading/QT_2026-12-01_Hội đồng soát xét danh mục.md", "10_CoPhieu/A/A_cu.md"):
        (vault / name).parent.mkdir(parents=True, exist_ok=True)
        (vault / name).write_text("cắt 16,8; ĐHCĐ 26/12/2026", "utf-8")
    monkeypatch.setattr(review, "VAULT", vault)
    monkeypatch.setattr(sources, "DATA", data)
    monkeypatch.setattr(sources, "now", lambda: AT)
    monkeypatch.setattr(sources, "quotes", lambda: {"rows": {"AAA": {}}})
    monkeypatch.setattr(sources, "daily", lambda s, n: [bar("2026-12-24", 16.0)])
    monkeypatch.setattr(review.briefs, "claude", lambda *a: {"events": [
        {"symbol": "AAA", "event": "Cắt <lỗ>", "review": "Bán hết", "type": "price", "op": "<", "high": 16.8},
        {"symbol": "BTC", "event": "Thủng", "review": "Bán", "type": "price", "op": "<", "high": 16.8},
        {"symbol": "AAA", "event": "ĐHCĐ", "review": "Xem", "type": "date", "date": "2026-12-26"}]})
    monkeypatch.setattr(review, "Bot", lambda token: type("B", (), {"send": lambda self, uid, text, **kw: sent.append((uid, text))})())
    monkeypatch.setenv("FINCEPT_TELEGRAM_TOKEN", "x")
    monkeypatch.setenv("FINCEPT_OWNER_ID", "7")
    monkeypatch.setattr(sys, "argv", ["review"])
    data.mkdir()
    (data / "reviews.json").write_text(json.dumps({"files": {"10_CoPhieu/A/A_cu.md": {"sha": review.digest("10_CoPhieu/A/A_cu.md")}}, "told": {}, "failed": {}, "warned": ""}), "utf-8")
    return vault, data, sent


def test_owner_hears_once_and_client_reports_stay_on_the_machine(world):
    vault, data, sent = world
    before = {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()}
    review.main()
    review.main()
    assert len(sent) == 1 and sent[0][0] == 7
    text = sent[0][1]
    assert "Cắt &lt;lỗ&gt;" in text and "còn 2 ngày" in text and "🔒 2 mốc" in text and "soát xét" not in text
    ledger = (data / "so-su-kien.md").read_text("utf-8")
    assert "soát xét danh mục" in ledger and "không có giá để so" in ledger
    assert before == {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()}


def test_unsent_alerts_and_unread_reports_are_tried_again(world, monkeypatch):
    _, data, sent = world

    def broken(*a, **kw):
        raise review.TelegramError("mạng")
    good = review.Bot
    monkeypatch.setattr(review, "Bot", lambda token: type("B", (), {"send": broken})())
    review.main()
    assert json.loads((data / "reviews.json").read_text("utf-8"))["told"] == {}
    monkeypatch.setattr(review, "Bot", good)
    review.main()
    assert len(sent) == 1

    def fail(*a):
        raise sources.SourceError("Claude bận")
    monkeypatch.setattr(review.briefs, "claude", fail)
    (review.VAULT / "10_CoPhieu/A/A_BaoCao_2026-12-20.md").write_text("mới", "utf-8")
    monkeypatch.setattr(sources, "now", lambda: AT.replace(hour=20, minute=30))
    review.main()
    review.main()
    review.main()
    assert [t for _, t in sent[1:]] == ["⚠️ Sổ sự kiện: 1 báo cáo chưa rút được mốc."]
