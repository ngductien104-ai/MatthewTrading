"""QuantTrading Mini App: xác thực, ghép prompt, điều phối bước."""

import json
import re
import time
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from src.quant_app import auth, catalog, prompts, runner
from src.quant_app.app import create_app
from src.swarm.presets import load_preset

TOKEN, OWNER = "123:test", 42


def init_data(user=OWNER, token=TOKEN, age=0):
    fields = {"auth_date": str(int(time.time() - age)), "query_id": "q", "user": json.dumps({"id": user})}
    return urlencode(fields | {"hash": auth.sign(fields, token)})


def head(**kw):
    return {"Authorization": "tma " + init_data(**kw)}


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """Thay tiến trình Claude bằng hàm ghi báo cáo; `script` quyết định bước nào lỗi."""
    eng = runner.Engine(data=tmp_path)
    eng.script, eng.calls, eng.finished = {}, [], []
    eng.on_finish = eng.finished.append

    def fake(run, step, system, task):
        eng.calls.append((step["id"], system, task))
        time.sleep(eng.script.get("sleep", 0))
        if step["id"] in eng.script.get("fail", ()):
            return "hết quota"
        eng.report_path(run, step).write_text(eng.script.get(step["id"], f"KQ-{step['id']}"), "utf-8")
        step["summary"] = "tóm tắt"
        return None

    monkeypatch.setattr(eng, "_claude", fake)
    return eng


def wait(run, timeout=15):
    end = time.time() + timeout
    while run["status"] == "running":
        assert time.time() < end, run
        time.sleep(0.05)
    return run


def start(eng, preset="quant_strategy_desk", agent=None, **values):
    return eng.create(preset, agent, values or {"market": "VN", "goal": "momentum"}, "", "sonnet", "low")


def test_init_data_rejects_forgery_expiry_and_garbage():
    assert auth.user_id(init_data(), TOKEN) == OWNER
    assert auth.user_id(init_data(token="999:other"), TOKEN) is None
    assert auth.user_id(init_data(age=auth.MAX_AGE_S + 60), TOKEN) is None
    assert auth.user_id(init_data().replace("42", "43"), TOKEN) is None
    for junk in ("", "hash=x", "abc", "hash=é&auth_date=1"):
        assert auth.user_id(junk, TOKEN) is None


def test_every_api_route_requires_owner(engine):
    app = create_app(engine, TOKEN, OWNER)
    client = TestClient(app)
    routes = [r for r in app.routes if getattr(r, "path", "").startswith("/api")]
    assert len(routes) == 8
    for r in routes:
        url = r.path.format(preset="p", agent="a", run_id="r", step_id="s")
        for method in r.methods:
            assert client.request(method, url, json={}).status_code == 401, r.path
            assert client.request(method, url, json={}, headers=head(user=7)).status_code == 401, r.path
    assert client.get("/api/catalog", headers=head()).status_code == 200


def test_every_agent_prompt_starts_with_standards_and_keeps_its_body():
    top = prompts.standards()
    count = 0
    for name in catalog.preset_names():
        for a in load_preset(name)["agents"]:
            text = prompts.system_prompt(name, a["id"], {"market": "TT-VN"})
            assert text.startswith(top)
            pieces = re.split(r"\{market\}|\{upstream_context\}", a["system_prompt"])
            assert a["role"] in text and all(p in text for p in pieces)
            assert "{upstream_context}" not in text
            count += 1
    assert count >= 151


def test_catalog_covers_every_preset_with_vietnamese_label():
    labelled = {n for g in catalog.GROUPS.values() for n in g}
    assert labelled == set(catalog.preset_names())
    for p in catalog.catalog()["presets"]:
        names = {f["name"] for f in p["fields"]} | catalog.AUTO_VARS.get(p["name"], set())
        assert names == {v["name"] for v in load_preset(p["name"])["variables"]}


def test_team_runs_in_order_and_passes_reports_down(engine):
    run = wait(start(engine))
    assert run["status"] == "done"
    order = [c[0] for c in engine.calls]
    assert set(order[:2]) == {"task-screen", "task-factor"} and order[2] == "task-backtest"
    task = engine.calls[2][2]
    assert "KQ-task-screen" in task and "KQ-task-factor" in task
    assert engine.finished == [run]


def test_depends_on_without_input_from_still_feeds_reports(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "REPO", tmp_path)
    (tmp_path / "pack.json").write_text("{}")
    wait(start(engine, "third_eyes_watch", pack="pack.json", goal="g"))
    assert "KQ-task_scout" in next(c[2] for c in engine.calls if c[0] == "task_macro")


def test_third_eyes_pack_must_be_inside_repo(engine):
    with pytest.raises(runner.BadRequest):
        start(engine, "third_eyes_watch", pack="../../.claude.json", goal="g")


def test_single_agent_runs_alone(engine):
    run = wait(start(engine, agent="risk_auditor"))
    assert len(engine.calls) == 1
    assert run["status"] == "done" and "chạy độc lập" in engine.calls[0][2]


def test_failure_blocks_downstream_then_resume_finishes(engine):
    engine.script["fail"] = {"task-factor"}
    run = wait(start(engine))
    states = {s["id"]: s["status"] for s in run["steps"]}
    assert run["status"] == "failed" and states["task-screen"] == "done" and states["task-backtest"] == "waiting"
    engine.script["fail"], engine.calls[:] = set(), []
    wait(engine.resume(run["id"]))
    assert run["status"] == "done"
    assert "task-screen" not in [c[0] for c in engine.calls]


def test_stop_then_resume(engine):
    engine.script["sleep"] = 0.6
    run = start(engine)
    time.sleep(0.3)
    engine.stop(run["id"])
    wait(run)
    assert run["status"] == "stopped" and not engine.finished
    engine.script["sleep"] = 0
    assert wait(engine.resume(run["id"]))["status"] == "done"


@pytest.mark.parametrize("verdict,status", [
    ("FACTS: _x_research/FACTS.md", "done"), ("**FACTS: `_x_research/FACTS.md`**", "done"),
    ("FACTS: THIEU chưa có thuyết minh", "failed"), ("FACTS: _x_research/KHONG.md", "failed"),
    ("FACTS: KHONG_AP_DUNG", "failed"), ("quên ghi", "failed")])
def test_phase0_gate(engine, tmp_path, monkeypatch, verdict, status):
    monkeypatch.setattr(runner, "REPO", tmp_path)
    (tmp_path / "_x_research").mkdir()
    (tmp_path / "_x_research" / "FACTS.md").write_text("số [gốc]", "utf-8")
    engine.script["prep"] = "Đã đọc\n\n" + verdict
    run = wait(start(engine, "investment_committee", target="HPG", market="VN"))
    assert run["status"] == status
    if status == "done":
        assert all("_x_research/FACTS.md" in c[2] for c in engine.calls[1:])
    else:
        assert len(engine.calls) == 1


def test_restart_marks_running_as_stopped(engine, tmp_path):
    run = wait(start(engine))
    run["status"] = run["steps"][-1]["status"] = "running"
    engine.save(run)
    again = runner.Engine(data=tmp_path).runs[run["id"]]
    assert again["status"] == "stopped" and again["steps"][-1]["status"] == "stopped"


def test_bad_requests(engine):
    client = TestClient(create_app(engine, TOKEN, OWNER))
    good = {"preset": "quant_strategy_desk", "values": {"market": "VN", "goal": "x"}, "model": "opus", "effort": "max"}
    for change in ({"preset": "../x"}, {"model": "gpt"}, {"effort": "ultra"}, {"agent": "nobody"}, {"values": {"market": "VN"}}):
        assert client.post("/api/runs", json=good | change, headers=head()).status_code == 400, change
    assert not engine.runs


def test_report_html_is_escaped(engine):
    run = wait(start(engine, agent="screener"))
    step = run["steps"][0]
    engine.report_path(run, step).write_text(
        "# A\n<script>alert(1)</script> [x](javascript:alert(1)) ![i](https://evil/x.png)\n\n|a|b|\n|-|-|\n|1|2|", "utf-8")
    client = TestClient(create_app(engine, TOKEN, OWNER))
    out = client.get(f"/api/runs/{run['id']}/report/{step['id']}", headers=head()).json()["html"]
    assert "<script" not in out and 'href="javascript' not in out and "<img" not in out and "<table>" in out


def test_child_env_hides_secrets(monkeypatch):
    monkeypatch.setenv("QUANT_TELEGRAM_TOKEN", "x")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "x")
    env = runner.child_env()
    assert "QUANT_TELEGRAM_TOKEN" not in env and "CLAUDE_CODE_SESSION_ID" not in env
