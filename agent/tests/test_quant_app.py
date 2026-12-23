"""QuantTrading Mini App: xác thực, ghép prompt, điều phối bước."""

import json
import re
import time
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from src.quant_app import auth, catalog, prompts, runner, vault, visuals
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
    assert len(routes) == 10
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


def ask(eng, question="HPG có nên mua không?", team=None, agents=(), values=None, files=()):
    return eng.ask(question, team, list(agents), values or {}, list(files), "sonnet", "low")


@pytest.mark.parametrize("name", catalog.preset_names())
def test_free_question_fills_every_preset(name):
    values = {"pack": "README.md"} if name.startswith("third_eyes") else {}
    clean = runner.clean_values(name, values, "HPG thế nào?")
    fields = catalog.describe(name)["fields"]
    assert all(clean[f["name"]] for f in fields if f["required"])
    assert all(clean[f["name"]] in {o["value"] for o in f["options"]} for f in fields if f["strict"])


def test_ask_team_puts_question_in_every_step(engine):
    run = wait(ask(engine, "Động lượng còn hiệu quả?", team="quant_strategy_desk"))
    assert run["status"] == "done" and len(engine.calls) == 4
    assert all("## Câu hỏi của người dùng\n\nĐộng lượng còn hiệu quả?" in c[2] for c in engine.calls)


def test_ask_several_agents_then_merges(engine):
    run = wait(ask(engine, agents=[("technical_analysis_panel", "ichimoku_analyst"), ("quant_strategy_desk", "screener")]))
    assert run["status"] == "done", run
    assert [s["kind"] for s in run["steps"]] == ["agent", "agent", "merge"]
    sid, system, task = engine.calls[-1]
    assert sid == "merge" and system.startswith(prompts.standards())
    assert task.count("KQ-a") == 2
    assert all("chạy độc lập" in c[2] for c in engine.calls[:2]) and "chạy độc lập" not in task


def test_ask_company_agent_among_others_keeps_phase0_gate(engine):
    engine.script["prep-facts"] = "FACTS: THIEU chưa có BCTC"
    run = wait(ask(engine, agents=[("fundamental_research_team", "financial_analyst"), ("quant_strategy_desk", "screener")]))
    states = {s["id"]: s["status"] for s in run["steps"]}
    assert run["status"] == "failed" and states["a1-financial_analyst"] == "waiting" and states["merge"] == "waiting"


def test_ask_not_about_a_company_passes_phase0(engine):
    engine.script["prep"] = "FACTS: KHONG_AP_DUNG"
    assert wait(ask(engine, "Ngành thép ra sao?", team="investment_committee"))["status"] == "done"


@pytest.mark.parametrize("bad", [
    {"question": "  "}, {"team": None}, {"agents": [("technical_analysis_panel", "ichimoku_analyst")]},
    {"team": None, "agents": [("technical_analysis_panel", "x"), ("quant_strategy_desk", "screener")]},
    {"team": None, "agents": [("quant_strategy_desk", str(i)) for i in range(5)]},
    {"files": ["../../x"]}, {"files": ["0" * 16]}, {"team": "../x"}])
def test_bad_asks(engine, bad):
    with pytest.raises(runner.BadRequest):
        ask(engine, **({"team": "quant_strategy_desk"} | bad))
    assert not engine.runs


def test_upload_then_ask_hands_file_to_agents(engine):
    client = TestClient(create_app(engine, TOKEN, OWNER))
    up = client.post("/api/files", params={"name": "../..\\Sao kê: Q3.PDF"}, content=b"%PDF", headers=head()).json()
    assert up["name"] == "Sao kê_ Q3.pdf" and up["size"] == 4
    body = {"question": "Đọc file này", "team": "quant_strategy_desk", "files": [up["id"]], "model": "haiku", "effort": "low"}
    run = wait(engine.runs[client.post("/api/ask", json=body, headers=head()).json()["id"]])
    path = engine.dir / run["id"] / "files" / "1-Sao kê_ Q3.pdf"
    assert path.read_bytes() == b"%PDF" and not list(engine.uploads.iterdir())
    assert all(path.as_posix() in c[2] for c in engine.calls)


def test_upload_limits(engine, monkeypatch):
    monkeypatch.setattr(runner, "MAX_FILE_BYTES", 10)
    client = TestClient(create_app(engine, TOKEN, OWNER))
    for name, content in (("a.exe", b"x"), (".pdf", b"x"), ("a.pdf", b"x" * 11), ("a.pdf", b"")):
        assert client.post("/api/files", params={"name": name}, content=content, headers=head()).status_code == 400, name
    assert not list(engine.uploads.iterdir())


@pytest.fixture
def obsidian(tmp_path):
    root = tmp_path / "vault"
    for path in ("10_CoPhieu/HPG/HPG_MOC.md", "10_CoPhieu/NganHang/TCB/TCB_MOC.md"):
        (root / path).parent.mkdir(parents=True)
        (root / path).write_text("# MOC", "utf-8")
    return root


def test_vault_saves_final_report_once_and_links_ticker(engine, obsidian):
    ask = 'hpg có nên mua? [[x]] | "thử"'
    run = wait(engine.ask(ask, None, [("quant_strategy_desk", a["id"]) for a in load_preset("quant_strategy_desk")["agents"][:2]],
                          {}, [], "sonnet", "low"))
    vault.archive(run, engine, obsidian)
    note = obsidian / run["vault"]
    text, moc = note.read_text("utf-8"), note.with_name("QuantTrading_MOC.md")
    assert "KQ-merge" in text and "KQ-a1" not in text and ask in text
    assert "[[HPG_MOC]]" in text and "TCB_MOC" not in text
    note.write_text("anh đã sửa", "utf-8")
    run["vault"] = ""  # như khi app tắt trước lúc ghi dấu đã lưu
    vault.archive(run, engine, obsidian)
    assert note.read_text("utf-8") == "anh đã sửa"
    assert moc.read_text("utf-8").count(f"[[{note.stem}]]") == 1 and "[[x]]" not in moc.read_text("utf-8")
    note.unlink()  # anh xoá note: khởi động lại không được tạo lại
    vault.archive(run, engine, obsidian)
    assert not note.exists()


def test_vault_lists_newest_first_and_skips_failed_runs(engine, obsidian):
    first, second = wait(start(engine)), wait(start(engine))
    engine.script["fail"] = [first["steps"][0]["id"]]
    failed = wait(start(engine))
    for run in (first, second, failed):
        vault.archive(run, engine, obsidian)
    assert not failed.get("vault")
    index = (obsidian / "45_QuantTrading/QuantTrading_MOC.md").read_text("utf-8")
    assert index.index(second["vault"][16:-3]) < index.index(first["vault"][16:-3])


def test_vault_error_keeps_run_and_is_retried(engine, obsidian, tmp_path):
    run = wait(start(engine))
    vault.archive(run, engine, tmp_path / "missing")
    assert run["status"] == "done" and "vault Obsidian" in run["vault_error"]
    detail = TestClient(create_app(engine, TOKEN, OWNER)).get(f"/api/runs/{run['id']}", headers=head()).json()
    assert detail["vault_error"] and detail["finals"] == [run["steps"][-1]["id"]]
    vault.archive(run, engine, obsidian)
    assert run["vault"] and "vault_error" not in run
    assert json.loads((engine.dir / run["id"] / "run.json").read_text("utf-8"))["vault"] == run["vault"]


def block(kind, value):
    return f"```{kind}\n{value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}\n```"


LINE = {"type": "line", "title": "T", "source": "DataPro", "labels": ["a", "b"], "series": [{"name": "S", "values": [1605.59, None]}]}
CANDLE = {"type": "candle", "title": "T", "source": "s", "labels": ["a"], "ohlc": [[2, 4, 1, 3]]}


def test_every_agent_prompt_explains_visuals():
    for text in (prompts.system_prompt("quant_strategy_desk", load_preset("quant_strategy_desk")["agents"][0]["id"], {}),
                 prompts.merge_system_prompt()):
        assert text.startswith(prompts.standards()) and "report-visuals/SKILL.md" in text
    assert "report-visuals" not in prompts.facts_system_prompt()


def test_skill_examples_pass_the_checker(tmp_path):
    text = (prompts.SKILLS / "report-visuals" / "SKILL.md").read_text("utf-8").replace("@gia_hpg.json", json.dumps(CANDLE))
    report = tmp_path / "a" / "report.md"
    report.parent.mkdir()
    report.write_text(text, "utf-8")
    assert len(visuals.BLOCK.findall(text)) == 3 and visuals.finish(report, tmp_path) == []


@pytest.mark.parametrize("kind, value, message", [
    ("chart", "{hỏng", "Expecting"),
    ("chart", '{"type":"line","x":NaN}', "null"),
    ("chart", LINE | {"type": "pie"}, "type"),
    ("chart", LINE | {"source": ""}, "source"),
    ("chart", LINE | {"labels": ["a"]}, "nhãn"),
    ("chart", LINE | {"series": [{"name": "S", "values": ["1", 2]}]}, "không phải số"),
    ("chart", LINE | {"series": [{"name": "S", "values": [10 ** 400, 2]}]}, "thứ 1"),
    ("chart", LINE | {"lines": [{"name": "x"}]}, "lines"),
    ("chart", CANDLE | {"ohlc": [[2, 1, 4, 3]]}, "thứ tự"),
    ("chart", {"type": "range", "title": "T", "source": "s", "rows": [{"name": "r", "low": 3, "mid": 2, "high": 4}]}, "low"),
    ("stats", [{"label": "x", "value": 5}], "dạng chữ"),
    ("stats", [], "danh sách"),
])
def test_bad_visual_is_reported_and_left_alone(tmp_path, kind, value, message):
    report = tmp_path / "a" / "report.md"
    report.parent.mkdir()
    text = "x\n\n" + block(kind, value) + "\n"
    report.write_text(text, "utf-8")
    errors = visuals.finish(report, tmp_path)
    assert len(errors) == 1 and message in errors[0]
    assert report.read_text("utf-8") == text and visuals.to_tables(text) == text


def test_chart_file_is_inlined_only_from_inside_the_run(engine):
    run = wait(start(engine))
    step = run["steps"][0]
    report = engine.report_path(run, step)
    (report.parent / "gia.json").write_text(json.dumps(LINE), "utf-8")
    (engine.dir / "ngoai.json").write_text(json.dumps(LINE), "utf-8")
    report.write_text(block("chart", "@gia.json") + "\n\n" + block("chart", "@../../ngoai.json"), "utf-8")
    errors = visuals.finish(report, engine.dir / run["id"])
    assert len(errors) == 1 and "ngoai.json" in errors[0]
    first = json.loads(visuals.BLOCK.search(report.read_text("utf-8"))[2])
    other = engine.report_path(run, run["steps"][1])
    other.write_text(block("chart", "@" + first["file"]), "utf-8")  # agent sau dùng lại hình
    assert visuals.finish(other, engine.dir / run["id"]) == []


def test_step_with_broken_chart_still_finishes_and_says_so(engine):
    engine.script["merge"] = "kết luận\n\n" + block("chart", "{hỏng")
    ids = [a["id"] for a in load_preset("quant_strategy_desk")["agents"][:2]]
    run = wait(engine.ask("thử hình", None, [("quant_strategy_desk", i) for i in ids], {}, [], "sonnet", "low"))
    assert run["status"] == "done" and "Hình trong báo cáo" in run["steps"][-1]["log"][-1]["text"]


def test_vault_note_gets_tables_instead_of_chart_json(engine, obsidian):
    run = wait(start(engine))
    engine.report_path(run, runner.finals(run)[-1]).write_text(
        block("stats", [{"label": "VN-Index", "value": "1.605,59", "delta": "-0,86%"}]) + "\n\n" + block("chart", LINE), "utf-8")
    vault.archive(run, engine, obsidian)
    text = (obsidian / run["vault"]).read_text("utf-8")
    assert "| VN-Index | 1.605,59 | -0,86% |" in text and "| a | 1.605,59 |" in text and "Nguồn: DataPro" in text and "```" not in text


@pytest.mark.parametrize("line, url", [
    ("INF |  https://a-b-c.trycloudflare.com   |", "https://a-b-c.trycloudflare.com"),
    ("INF |  https://a-b-c.z1.trycloudflare.com   |", "https://a-b-c.z1.trycloudflare.com"),
    ("ERR Post https://api.trycloudflare.com/tunnel", ""),
    ("INF Requesting new quick Tunnel on trycloudflare.com...", ""),
])
def test_tunnel_address_is_found_in_every_known_form(line, url):
    from src.quant_app.app import tunnel_url
    assert tunnel_url(line) == url


@pytest.mark.parametrize("seen,attached,closed", [
    ([False, False, True, False, True, False, False, False], 1, True),  # sống rồi chết hẳn
    ([False] * 50, 0, True),  # Cloudflare báo kết nối nhưng không tạo tên miền
    ([True, None, None, None, None, "tắt"], 1, False),  # mất mạng ở nhà thì giữ nguyên địa chỉ
])
def test_dead_tunnel_is_replaced(monkeypatch, seen, attached, closed):
    from src.quant_app import app

    left, calls = list(seen), []
    proc = type("P", (), {"done": False, "poll": lambda self: 0 if self.done or left[:1] == ["tắt"] else None, "terminate": lambda self: setattr(self, "done", True)})()
    monkeypatch.setattr(app, "reach", lambda url: left.pop(0))
    app.watch("https://x", proc, calls.append, grace=.05, pause=.01, every=.01)
    time.sleep(.05)
    assert (len(calls), proc.done) == (attached, closed)


@pytest.mark.parametrize("dns,page,expected", [
    ({"Status": 0, "Answer": [{"type": 1, "data": "104.16.0.1"}]}, 200, True),
    ({"Status": 0, "Answer": [{"type": 1, "data": "104.16.0.1"}]}, 530, False),
    ({"Status": 3}, 200, False),
    (None, 200, None),
])
def test_reach_asks_cloudflare_then_opens_the_page(monkeypatch, dns, page, expected):
    import httpx

    from src.quant_app import app

    def answer(request):
        if request.url.host == "cloudflare-dns.com":
            if dns is None:
                raise httpx.ConnectError("mất mạng")
            return httpx.Response(200, json=dns)
        assert request.url.host == "104.16.0.1" and request.headers["host"] == "a.trycloudflare.com"
        return httpx.Response(page)

    real = httpx.Client
    monkeypatch.setattr(app.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(answer), **kw))
    assert app.reach("https://a.trycloudflare.com") is expected
