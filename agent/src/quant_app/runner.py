"""Chạy một phiên phân tích: mỗi bước là một tiến trình `claude -p` riêng."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from src.quant_app import catalog, prompts
from src.swarm.presets import load_preset

REPO = prompts.REPO
DATA = prompts.AGENT_DIR / ".quant_app"
MODELS = {"opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PARALLEL = int(os.getenv("QUANT_PARALLEL", "2"))  # máy 8 GB RAM: 2 agent một lúc
STEP_TIMEOUT_S = 90 * 60
LOG_LINES = 40

# Connector không liên quan tới phân tích, và các lệnh không được tự chạy.
BLOCKED = ["Agent", "Bash(git commit:*)", "Bash(git push:*)", "PowerShell(git commit:*)", "PowerShell(git push:*)"] + [
    f"mcp__claude_ai_{n}" for n in ("Spotify", "Canva", "Google_Drive", "ElevenLabs", "invideo_Editor",
                                    "HyperFrames_by_HeyGen", "Claude_Docs")]


class BadRequest(ValueError):
    pass


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def child_env() -> dict[str, str]:
    """Môi trường cho Claude con: bỏ biến của phiên Claude cha và token của bot."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE", "ANTHROPIC_")) and "TELEGRAM_TOKEN" not in k}
    return env | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)


def describe_tool(name: str, args: dict) -> str | None:
    """Một dòng tiếng Việt cho người dùng thấy agent đang làm gì."""
    def tail(key: str) -> str:
        return Path(str(args.get(key, ""))).name
    if "FINFO_API__" in name:
        return "Lấy số VNDIRECT: " + name.split("FINFO_API__")[1].removeprefix("get_").replace("_", " ")
    if name.startswith("mcp__datapro__"):
        return f"Lấy dữ liệu DataPro {args.get('symbol') or args.get('symbols') or ''}".strip()
    if name in ("Bash", "PowerShell"):
        return "Chạy: " + str(args.get("description") or args.get("command", ""))[:110]
    if name == "Read":
        path = Path(str(args.get("file_path", "")))
        return f"Đọc skill {path.parent.name}" if path.name == "SKILL.md" else f"Đọc {path.name}"
    if name in ("Write", "Edit"):
        return f"Ghi {tail('file_path')}"
    if name == "WebSearch":
        return f"Tìm web: {args.get('query', '')}"[:120]
    if name == "WebFetch" or "firecrawl" in name:
        return f"Đọc web: {args.get('url') or args.get('query') or ''}"[:120]
    if name in ("Grep", "Glob"):
        return f"Tìm trong dự án: {args.get('pattern', '')}"[:120]
    return None


class Engine:
    def __init__(self, on_finish: Callable[[dict], None] = lambda run: None, data: Path = DATA) -> None:
        self.dir = data / "runs"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.on_finish = on_finish
        self.lock = threading.RLock()
        self.slots = threading.Semaphore(PARALLEL)
        self.procs: dict[tuple[str, str], subprocess.Popen] = {}
        self.stopping: set[str] = set()
        self.quota: dict = {}
        self.runs: dict[str, dict] = {}
        for path in self.dir.glob("*/run.json"):
            run = json.loads(path.read_text("utf-8"))
            if run["status"] == "running":  # app tắt giữa chừng
                self._interrupt(run, "App đã tắt khi đang chạy")
            self.runs[run["id"]] = run

    # ---------- tạo phiên ----------

    def create(self, preset: str, agent: str | None, values: dict, note: str, model: str, effort: str) -> dict:
        if preset not in catalog.preset_names():
            raise BadRequest("Không có nhóm agent này")
        if model not in MODELS or effort not in EFFORTS:
            raise BadRequest("Model hoặc mức suy nghĩ không hợp lệ")
        info, data = catalog.describe(preset), load_preset(preset)
        roles = {a["id"]: a["role"] for a in data["agents"]}
        if agent and agent not in roles:
            raise BadRequest("Không có agent này trong nhóm")
        clean = {}
        for f in info["fields"]:
            value = str(values.get(f["name"]) or "").strip()[:4000]
            if f["required"] and not value:
                raise BadRequest(f"Thiếu: {f['label']}")
            if value and f["strict"] and value not in {o["value"] for o in f["options"]}:
                raise BadRequest(f"Giá trị không hợp lệ: {f['label']}")
            clean[f["name"]] = value
        if preset.startswith("third_eyes"):
            pack = (REPO / clean["pack"]).resolve()
            if not pack.is_relative_to(REPO) or not pack.is_file():
                raise BadRequest("Không thấy file gói bằng chứng trong thư mục dự án")

        def step(sid: str, kind: str, agent_id: str, role: str, task: str, deps: list, inputs: dict) -> dict:
            return {"id": sid, "kind": kind, "agent": agent_id, "role": role, "task": task, "deps": deps,
                    "inputs": inputs, "status": "waiting", "log": [], "summary": "", "error": "",
                    "started": None, "ended": None, "tokens": 0}

        steps = []
        prep = {"facts": "Phase 0: bằng chứng gốc", "market": "Dựng gói dữ liệu phiên",
                "commodity": "Dựng gói dữ liệu hàng hoá"}.get(info["prep"])
        if prep:
            steps.append(step("prep", info["prep"], "", prep, "", [], {}))
        base = ["prep"] if prep else []
        tasks = catalog.tasks_of(data)
        if agent:
            task = next(t for t in tasks if t.agent_id == agent)
            steps.append(step(task.id, "agent", agent, roles[agent], task.prompt_template, base, {}))
        else:
            for t in tasks:
                inputs = t.input_from or {roles[u.agent_id]: u.id for u in tasks if u.id in t.depends_on}
                steps.append(step(t.id, "agent", t.agent_id, roles[t.agent_id], t.prompt_template,
                                  base + t.depends_on, inputs))
        subject = next((clean[k] for k in ("target", "company", "commodity", "question", "crisis", "portfolio", "goal",
                                           "sector", "market") if clean.get(k)), "")
        if preset == "commodity_research_team_VN":
            subject = next(o["label"] for o in catalog.commodity_options() if o["value"] == subject)
        run = {"id": f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}", "preset": preset, "title": info["title"],
               "agent": agent, "agent_role": roles.get(agent, ""), "subject": subject[:120], "values": clean,
               "note": note.strip()[:4000], "model": model, "effort": effort, "status": "running", "created": now(),
               "ended": None, "context": [], "steps": steps}
        with self.lock:
            self.runs[run["id"]] = run
            self.save(run)
        threading.Thread(target=self._drive, args=(run,), daemon=True).start()
        return run

    def resume(self, run_id: str) -> dict:
        with self.lock:
            run = self.runs[run_id]
            if run["status"] in ("running", "done"):
                raise BadRequest("Phiên này không cần chạy tiếp")
            for s in run["steps"]:
                if s["status"] != "done":
                    s.update(status="waiting", error="", log=[], started=None, ended=None)
            run.update(status="running", ended=None)
            self.stopping.discard(run_id)
            self.save(run)
        threading.Thread(target=self._drive, args=(run,), daemon=True).start()
        return run

    def stop(self, run_id: str) -> None:
        with self.lock:
            if self.runs[run_id]["status"] != "running":
                return
            self.stopping.add(run_id)
            procs = [p for (rid, _), p in self.procs.items() if rid == run_id]
        for proc in procs:
            kill_tree(proc)

    def shutdown(self) -> None:
        for proc in list(self.procs.values()):
            kill_tree(proc)

    # ---------- lưu ----------

    def step_dir(self, run: dict, step: dict) -> Path:
        return self.dir / run["id"] / step["id"]

    def report_path(self, run: dict, step: dict) -> Path:
        return self.step_dir(run, step) / "report.md"

    def save(self, run: dict) -> None:
        with self.lock:
            path = self.dir / run["id"] / "run.json"
            path.parent.mkdir(exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(run, ensure_ascii=False, indent=1), "utf-8")
            for i in range(5):
                try:
                    os.replace(tmp, path)
                    return
                except PermissionError:  # phần mềm diệt virus đang giữ file
                    time.sleep(0.1 * (i + 1))

    def _interrupt(self, run: dict, reason: str) -> None:
        for s in run["steps"]:
            if s["status"] in ("running", "queued"):
                s.update(status="stopped", error=reason, ended=now())
        run.update(status="stopped", ended=now())
        self.save(run)

    # ---------- điều phối ----------

    def _drive(self, run: dict) -> None:
        threads: list[threading.Thread] = []
        while run["id"] not in self.stopping:
            with self.lock:
                state = {s["id"]: s["status"] for s in run["steps"]}
                ready = [s for s in run["steps"] if s["status"] == "waiting"
                         and all(state[d] == "done" for d in s["deps"])]
                for s in ready:
                    s["status"] = "queued"
                if not ready and not any(v in ("queued", "running") for v in state.values()):
                    break
            for s in ready:
                t = threading.Thread(target=self._step, args=(run, s), daemon=True)
                t.start()
                threads.append(t)
            time.sleep(0.5)
        for t in threads:
            t.join()
        with self.lock:
            if run["id"] in self.stopping:
                self.stopping.discard(run["id"])
                self._interrupt(run, "Đã dừng theo yêu cầu")
                return
            run.update(status="done" if all(s["status"] == "done" for s in run["steps"]) else "failed", ended=now())
            self.save(run)
        self.on_finish(run)

    def _step(self, run: dict, step: dict) -> None:
        with self.slots:
            if run["id"] in self.stopping:
                return
            step.update(status="running", started=now())
            self.save(run)
            self.step_dir(run, step).mkdir(parents=True, exist_ok=True)
            try:
                error = {"agent": self._agent, "facts": self._facts, "market": self._market,
                         "commodity": self._commodity}[step["kind"]](run, step)
            except Exception as exc:  # một bước hỏng không được làm treo cả phiên
                error = f"{type(exc).__name__}: {exc}"
            if run["id"] in self.stopping:
                error = "Đã dừng theo yêu cầu"
            step.update(status="failed" if error else "done", error=error or "", ended=now())
            if run["id"] in self.stopping:
                step["status"] = "stopped"
            self.save(run)

    def _note(self, run: dict, step: dict, line: str) -> None:
        step["log"] = (step["log"] + [{"t": now(), "text": line}])[-LOG_LINES:]
        self.save(run)

    # ---------- các loại bước ----------

    def _values(self, run: dict) -> dict[str, str]:
        values = dict(run["values"])
        if run["preset"] == "commodity_research_team_VN":
            values["commodity"] = run["subject"]
        return values | run.get("auto", {})

    def _agent(self, run: dict, step: dict) -> str | None:
        by_id = {s["id"]: s for s in run["steps"]}
        upstream = [(key, self.report_path(run, by_id[sid])) for key, sid in step["inputs"].items()]
        values = self._values(run)
        return self._claude(
            run, step, prompts.system_prompt(run["preset"], step["agent"], values),
            prompts.task_prompt(step["task"], values, run["note"], upstream, run["context"],
                                self.report_path(run, step), bool(run["agent"])))

    def _facts(self, run: dict, step: dict) -> str | None:
        request = "\n".join([run["title"], *(f"{k}: {v}" for k, v in run["values"].items() if v), run["note"]]).strip()
        always = catalog.FACTS_PRESETS[run["preset"]]
        report = self.report_path(run, step)
        error = self._claude(run, step, prompts.facts_system_prompt(), prompts.task_prompt(
            prompts.facts_task(request, always), {}, "", [], [], report, False))
        if error:
            return error
        found = re.findall(r"^\W*FACTS:\s*(.+?)[\s`*]*$", report.read_text("utf-8"), re.M)
        verdict = found[-1].strip("`* ") if found else ""
        if verdict.startswith("KHONG_AP_DUNG") and not always:
            run["context"] = ["Phase 0: yêu cầu không nhắm vào doanh nghiệp cụ thể."]
            return None
        path = (REPO / verdict).resolve() if verdict and not verdict.startswith("THIEU") else None
        if path and path.is_relative_to(REPO) and path.is_file() and path.stat().st_size:
            run["context"] = [f"Sổ bằng chứng gốc: `{path.relative_to(REPO).as_posix()}`. Đọc hết trước khi viết. "
                              "Số của doanh nghiệp chỉ lấy từ sổ này; giá thị trường lấy từ DataPro."]
            return None
        return "Cổng chặn Phase 0: " + (verdict.removeprefix("THIEU").strip(" :-") or "chưa có FACTS.md")

    def _market(self, run: dict, step: dict) -> str | None:
        # Thư mục riêng, để không ghi đè bản tin tự động cùng ngày.
        pack, session = f"_market_{date.today():%Y%m%d}_app", run["values"]["session"]
        python = str(Path.home() / ".venv" / "Scripts" / "python.exe")
        error = self._command(run, step, [python, "agent/scripts/market_datapack.py", "--session", session, "--outdir", pack])
        if error:
            return error
        if self._command(run, step, [python, "agent/scripts/signal_tracker.py", "--outdir", pack]):
            self._note(run, step, "Sổ tín hiệu lỗi: thẻ tín hiệu sẽ trống")
        run["auto"] = {"pack": pack}
        run["context"] = [f"Gói dữ liệu `{pack}` đã dựng xong, không chạy lại market_datapack.py."]
        return None

    def _commodity(self, run: dict, step: dict) -> str | None:
        out = self.step_dir(run, step) / "pack"
        error = self._command(run, step, [str(REPO / ".venv/Scripts/python.exe"), "agent/scripts/commodity_datapack.py",
                                          run["values"]["commodity"], "--horizon", run["values"]["horizon"],
                                          "--outdir", str(out)])
        if error:
            return error
        proxies = json.loads((out / "datapack.json").read_text("utf-8")).get("vn_proxies") or []
        rel = out.relative_to(REPO).as_posix()
        run["auto"] = {"datapack_path": rel, "vn_proxies": ", ".join(proxies) or "không có mã đại diện"}
        run["context"] = [f"Gói dữ liệu `{rel}` (datapack.md, datapack.json) đã dựng xong."]
        return None

    # ---------- tiến trình con ----------

    def _spawn(self, run: dict, step: dict, args: list[str], **kw) -> subprocess.Popen:
        with self.lock:
            if run["id"] in self.stopping:
                raise RuntimeError("Đã dừng")
            proc = subprocess.Popen(args, cwd=REPO, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                                    errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **kw)
            self.procs[run["id"], step["id"]] = proc
        return proc

    def _command(self, run: dict, step: dict, args: list[str]) -> str | None:
        proc = self._spawn(run, step, args, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           env=child_env() | {"PYTHONPATH": str(prompts.AGENT_DIR)})
        timer = threading.Timer(20 * 60, kill_tree, [proc])
        timer.start()
        last = ""
        try:
            for line in proc.stdout:
                if line.strip():
                    last = line.strip()[:200]
                    self._note(run, step, last)
            return None if proc.wait() == 0 else last or f"Lệnh lỗi, mã {proc.returncode}"
        finally:
            timer.cancel()
            self.procs.pop((run["id"], step["id"]), None)

    def _claude(self, run: dict, step: dict, system: str, task: str) -> str | None:
        folder, report = self.step_dir(run, step), self.report_path(run, step)
        report.unlink(missing_ok=True)
        (folder / "system.md").write_text(system, "utf-8")
        (folder / "task.md").write_text(task, "utf-8")
        user = json.loads((Path.home() / ".claude.json").read_text("utf-8"))
        servers = {k: v for k, v in user.get("mcpServers", {}).items() if k == "datapro"}
        (folder / "mcp.json").write_text(json.dumps({"mcpServers": servers}), "utf-8")
        # Bỏ cấu hình cấp user để khỏi nạp plugin, hook: chúng tốn token mà agent không dùng.
        args = [shutil.which("claude") or "claude", "-p", "--model", MODELS[run["model"]], "--effort", run["effort"],
                "--output-format", "stream-json", "--verbose", "--permission-mode", "auto", "--permission-prompts", "none",
                "--setting-sources", "project,local", "--settings", '{"disableAllHooks": true}',
                "--disable-slash-commands", "--no-session-persistence", "--mcp-config", str(folder / "mcp.json"),
                "--append-system-prompt-file", str(folder / "system.md"), "--disallowedTools", ",".join(BLOCKED)]
        with open(folder / "stderr.log", "w", encoding="utf-8") as err:
            proc = self._spawn(run, step, args, stderr=err, stdin=subprocess.PIPE, env=child_env())
            timed_out = threading.Event()
            timer = threading.Timer(STEP_TIMEOUT_S, lambda: (timed_out.set(), kill_tree(proc)))
            timer.start()
            result: dict = {}
            try:
                proc.stdin.write(task)
                proc.stdin.close()
                for line in proc.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("type") == "result":
                        result = event
                    else:
                        self._event(run, step, event)
                proc.wait()
            finally:
                timer.cancel()
                self.procs.pop((run["id"], step["id"]), None)
        if timed_out.is_set():
            return f"Quá {STEP_TIMEOUT_S // 60} phút, đã dừng bước này"
        text = str(result.get("result") or "").strip()
        usage = result.get("usage") or {}
        step["tokens"] = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens"))
        if not result or result.get("is_error"):
            log = (folder / "stderr.log").read_text("utf-8", "replace").strip().splitlines()
            return (text or (log[-1] if log else "") or f"Claude dừng bất thường, mã {proc.returncode}")[:500]
        if not report.exists():
            if len(text) < 400:
                return "Agent kết thúc mà không ghi báo cáo. " + text[:300]
            report.write_text(text, "utf-8")
        step["summary"] = re.sub(r"[*`]", "", text)[:1200]  # hiện dạng chữ thường
        return None

    def _event(self, run: dict, step: dict, event: dict) -> None:
        if event.get("type") == "rate_limit_event":
            windows = event.get("rate_limit_info", {}).get("unifiedWindows") or {}
            self.quota = {k: {"used": w.get("utilization"), "resets": w.get("resetsAt")} for k, w in windows.items()}
        elif event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    line = describe_tool(block["name"], block.get("input") or {})
                    if line:
                        self._note(run, step, line)
