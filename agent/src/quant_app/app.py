"""Máy chủ QuantTrading: API cho Mini App, bot Telegram và đường hầm HTTPS.

Chạy: python -m src.quant_app.app   (hoặc bấm đúp QuantTrading.bat)
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from pydantic import BaseModel

from src.gold_alert.telegram import Bot, TelegramError
from src.quant_app import auth, catalog, prompts, runner, vault

PORT = 8820
STATIC = Path(__file__).parent / "static"
# html=False: báo cáo có trích nội dung web, nên thẻ HTML trong đó chỉ là chữ.
MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"]).disable("image")
CSP = ("default-src 'none'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline' "
       "https://fonts.googleapis.com; font-src https://fonts.gstatic.com; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org")


class RunRequest(BaseModel):
    preset: str
    agent: str | None = None
    values: dict[str, str] = {}
    note: str = ""
    model: str
    effort: str


class AskRequest(BaseModel):
    question: str
    team: str | None = None
    agents: list[tuple[str, str]] = []
    values: dict[str, str] = {}
    files: list[str] = []
    model: str
    effort: str


def summary(run: dict) -> dict:
    steps = run["steps"]
    return {k: run[k] for k in ("id", "title", "agent_role", "subject", "model", "effort", "status", "created", "ended")} | {
        "done": sum(s["status"] == "done" for s in steps), "total": len(steps)}


def create_app(engine: runner.Engine, token: str, owner: int) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def check(authorization: str = Header("")) -> None:
        if auth.user_id(authorization.removeprefix("tma "), token) != owner:
            raise HTTPException(401, "Hãy mở app từ bot Telegram của anh")

    def find(run_id: str) -> dict:
        if run_id not in engine.runs:
            raise HTTPException(404, "Không có phiên này")
        return engine.runs[run_id]

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(runner.BadRequest)
    async def bad(_, exc):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC))
    guard = [Depends(check)]

    @app.get("/api/catalog", dependencies=guard)
    def get_catalog():
        return catalog.catalog()

    @app.get("/api/prompt/{preset}/{agent}", dependencies=guard)
    def get_prompt(preset: str, agent: str):
        if preset not in catalog.preset_names():
            raise HTTPException(404, "Không có nhóm agent này")
        try:
            return {"text": prompts.system_prompt(preset, agent, {})}
        except StopIteration:
            raise HTTPException(404, "Không có agent này") from None

    @app.get("/api/runs", dependencies=guard)
    def list_runs():
        runs = sorted(engine.runs.values(), key=lambda r: r["created"], reverse=True)
        return {"runs": [summary(r) for r in runs[:100]], "quota": engine.quota}

    @app.post("/api/runs", dependencies=guard)
    def start(body: RunRequest):
        return {"id": engine.create(**body.model_dump())["id"]}

    @app.post("/api/ask", dependencies=guard)
    def ask(body: AskRequest):
        return {"id": engine.ask(**body.model_dump())["id"]}

    @app.post("/api/files", dependencies=guard)
    async def upload(request: Request, name: str):
        fid, path = engine.upload_path(name)
        size = 0
        try:
            with open(path, "wb") as out:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > runner.MAX_FILE_BYTES:
                        raise runner.BadRequest(f"File lớn hơn {runner.MAX_FILE_BYTES >> 20} MB")
                    out.write(chunk)
            if not size:
                raise runner.BadRequest("File rỗng")
        except BaseException:  # quá cỡ hoặc rớt mạng giữa chừng: không để lại mảnh file
            shutil.rmtree(path.parent, ignore_errors=True)
            raise
        return {"id": fid, "name": path.name, "size": size}

    @app.get("/api/runs/{run_id}", dependencies=guard)
    def get_run(run_id: str):
        run = find(run_id)
        steps = [{k: s[k] for k in ("id", "role", "status", "log", "summary", "error", "started", "ended", "tokens", "deps")}
                 | {"report": engine.report_path(run, s).exists()} for s in run["steps"]]
        return summary(run) | {"steps": steps, "finals": [s["id"] for s in runner.finals(run)], "values": run["values"], "note": run["note"],
                               "question": run.get("question", ""), "files": run.get("files", []),
                               "vault": run.get("vault", ""), "vault_error": run.get("vault_error", ""),
                               "quota": engine.quota}

    @app.get("/api/runs/{run_id}/report/{step_id}", dependencies=guard)
    def get_report(run_id: str, step_id: str):
        run = find(run_id)
        step = next((s for s in run["steps"] if s["id"] == step_id), None)
        if not step or not engine.report_path(run, step).exists():
            raise HTTPException(404, "Chưa có báo cáo")
        return {"role": step["role"], "html": MARKDOWN.render(engine.report_path(run, step).read_text("utf-8"))}

    @app.post("/api/runs/{run_id}/stop", dependencies=guard)
    def stop(run_id: str):
        find(run_id)
        engine.stop(run_id)
        return {}

    @app.post("/api/runs/{run_id}/resume", dependencies=guard)
    def resume(run_id: str):
        find(run_id)
        engine.resume(run_id)
        return {}

    return app


class Telegram:
    """Nút menu mở Mini App, trả lời /start và báo khi phiên chạy xong."""

    NAME = "QuantTrading"
    HELLO = "Chọn nhóm agent, model và mức suy nghĩ trong app. Phiên chạy xong em sẽ báo ở đây."

    def __init__(self, token: str, owner: int) -> None:
        self.bot, self.owner, self.url = Bot(token), owner, ""

    def link(self, query: str = "") -> str:
        return self.url + "/" + query

    def button(self, text: str, query: str = "") -> dict:
        return {"inline_keyboard": [[{"text": text, "web_app": {"url": self.link(query)}}]]}

    def set_url(self, url: str) -> None:
        self.url = url
        for i in range(8):
            try:
                self.set_menu()
                return
            except TelegramError as exc:
                if "chat not found" in str(exc):
                    print("Anh hãy mở bot trên Telegram và bấm Start", flush=True)
                    return  # poll() gắn nút khi anh nhắn lần đầu
                print("Chưa gắn được nút menu:", exc, flush=True)
                time.sleep(min(60, 3 * 2 ** i))

    def set_menu(self) -> None:
        """Chỉ gắn cho chat của chủ app; người khác mở bot không thấy URL."""
        self.bot.call("setChatMenuButton", chat_id=self.owner, menu_button=json.dumps(
            {"type": "web_app", "text": self.NAME, "web_app": {"url": self.link()}}))

    def finished(self, run: dict) -> None:
        name = html.escape(" · ".join(filter(None, [run["title"], run["agent_role"], run["subject"]])))
        if run["status"] == "done":
            last = runner.finals(run)[-1]
            text = f"✅ <b>{name}</b>\n\n{html.escape(last['summary'][:900])}"
        else:
            bad = next((s for s in run["steps"] if s["status"] == "failed"), None)
            text = f"⚠️ <b>{name}</b> chưa xong\n\n{html.escape(bad['role'] + ': ' + bad['error'][:500]) if bad else ''}"
        try:
            self.bot.send(self.owner, text, markup=self.button("Mở kết quả", "?run=" + run["id"]))
        except TelegramError as exc:
            print("Không gửi được thông báo:", exc, flush=True)

    def received(self, message: dict) -> None:
        if message.get("chat", {}).get("id") == self.owner and self.url:
            self.set_menu()
            self.bot.send(self.owner, self.HELLO, markup=self.button("Mở " + self.NAME))

    def poll(self) -> None:
        offset = 0
        while True:
            try:
                for update in self.bot.updates(offset):
                    offset = update["update_id"] + 1
                    self.received(update.get("message", {}))
            except TelegramError as exc:
                print("Telegram:", exc, flush=True)
                time.sleep(5)


def tunnel_url(line: str) -> str:
    """Địa chỉ quick tunnel trong một dòng nhật ký: a-b-c.trycloudflare.com hoặc a-b-c.z1.trycloudflare.com."""
    found = re.search(r"https://(?!api\.)[a-z0-9.-]+\.trycloudflare\.com", line)
    return found[0] if found else ""


def reach(url: str) -> bool | None:
    """Địa chỉ có mở được từ Internet không; None là chính máy này đang mất mạng nên chưa kết luận được.

    Hỏi tên miền thẳng Cloudflare: DNS của nhà mạng còn nhớ kết quả "không tồn tại" nhiều phút sau khi tên miền mới lên.
    """
    host = url.removeprefix("https://")
    with httpx.Client(timeout=15) as web:
        try:
            found = web.get("https://cloudflare-dns.com/dns-query", params={"name": host, "type": "A"}, headers={"accept": "application/dns-json"}).json()
        except (httpx.HTTPError, ValueError):
            return None
        ip = next((a["data"] for a in found.get("Answer", []) if a["type"] == 1), None)
        if not ip:
            return False
        try:
            return web.get(f"https://{ip}/", headers={"Host": host}, extensions={"sni_hostname": host}).status_code == 200
        except httpx.HTTPError:
            return False


def watch(url: str, proc, on_url, grace: float = 240, pause: float = 5, every: float = 60) -> None:
    """Chỉ gắn nút khi địa chỉ thật sự mở được, rồi canh tiếp; địa chỉ chết thì tắt đường hầm để `tunnel` lập cái mới.

    Cloudflare đôi khi báo đã kết nối mà không tạo tên miền (gặp 23/12/2026), và sau khi máy ngủ dậy địa chỉ cũ có thể mất hẳn.
    """
    live, bad, end = False, 0, time.monotonic() + grace
    while proc.poll() is None:
        ok = reach(url)
        if ok and not live:
            live = True
            print("Mini App:", url, flush=True)
            threading.Thread(target=on_url, args=(url,), daemon=True).start()
        bad = bad + 1 if ok is False else 0
        if ok is False and (bad >= 3 if live else time.monotonic() > end):
            print("Địa chỉ không mở được, lập đường hầm mới", flush=True)
            proc.terminate()
            return
        time.sleep(every if live else pause)


def tunnel(on_url, log_path: Path, port: int = PORT) -> None:
    """Giữ một Cloudflare quick tunnel; URL đổi mỗi lần nối lại nên gắn lại nút menu."""
    exe = shutil.which("cloudflared")
    if not exe:
        sys.exit("Thiếu cloudflared")
    while True:
        proc = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                                stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8",
                                errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        url = ""
        with open(log_path, "w", encoding="utf-8") as log:
            for line in proc.stderr:
                log.write(line)
                log.flush()
                url = tunnel_url(line) or url
                if url and "Registered tunnel connection" in line:
                    threading.Thread(target=watch, args=(url, proc, on_url), daemon=True).start()
                    url = ""
        proc.wait()
        print("Đường hầm rớt, nối lại sau 10 giây", flush=True)
        time.sleep(10)


class Log:
    """Chép mọi dòng in ra cửa sổ vào file, kèm giờ, để còn xem lại lỗi sau khi app khởi động lại."""

    def __init__(self, screen, file) -> None:
        self.screen, self.file, self.fresh = screen, file, True

    def write(self, text: str) -> int:
        for line in text.splitlines(keepends=True):
            self.file.write((f"{time.strftime('%d/%m %H:%M:%S')} " if self.fresh else "") + line)
            self.fresh = line.endswith("\n")
        self.file.flush()
        return self.screen.write(text)

    def __getattr__(self, name: str):
        return getattr(self.screen, name)


def keep_log(path: Path, most: int = 2_000_000) -> None:
    """Nhật ký ở `path`; quá lớn thì lúc khởi động đổi tên thành .1 và ghi file mới."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > most:
        path.replace(path.with_suffix(".1.log"))
    file = open(path, "a", encoding="utf-8")
    sys.stdout, sys.stderr = Log(sys.stdout, file), Log(sys.stderr, file)
    print("Khởi động", flush=True)


def die_together() -> None:
    """Đóng cửa sổ là tắt luôn đường hầm và mọi agent đang chạy, không để sót tiến trình."""
    import win32api
    import win32job

    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
    job.Detach()  # giữ handle mở tới khi tiến trình này kết thúc


def main() -> None:
    load_dotenv(prompts.AGENT_DIR / ".env")
    token, owner = os.getenv("QUANT_TELEGRAM_TOKEN", "").strip(), os.getenv("QUANT_OWNER_ID", "").strip()
    if not token or not owner.isdigit():
        print("Thiếu QUANT_TELEGRAM_TOKEN hoặc QUANT_OWNER_ID trong agent/.env", flush=True)
        sys.exit(2)
    probe = socket.socket()
    if probe.connect_ex(("127.0.0.1", PORT)) == 0:
        print("QuantTrading đang chạy rồi", flush=True)
        sys.exit(2)
    probe.close()
    die_together()
    keep_log(runner.DATA / "app.log")

    telegram = Telegram(token, int(owner))
    engine = runner.Engine()

    def finished(run: dict) -> None:
        vault.archive(run, engine)
        telegram.finished(run)

    engine.on_finish = finished
    for run in sorted(engine.runs.values(), key=lambda r: r["created"]):  # phiên xong từ trước mà chưa lưu
        vault.archive(run, engine)
    fixed = os.getenv("QUANT_PUBLIC_URL", "").strip().rstrip("/")
    if fixed:
        threading.Thread(target=telegram.set_url, args=(fixed,), daemon=True).start()
    else:
        threading.Thread(target=tunnel, args=(telegram.set_url, runner.DATA / "tunnel.log"), daemon=True).start()
    threading.Thread(target=telegram.poll, daemon=True).start()
    try:
        uvicorn.run(create_app(engine, token, int(owner)), host="127.0.0.1", port=PORT, log_level="warning")
    finally:
        engine.shutdown()


if __name__ == "__main__":
    main()
