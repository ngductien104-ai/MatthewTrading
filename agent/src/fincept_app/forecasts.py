"""Thẻ Dự Báo: khách hỏi về một mã rồi chọn Con người (chủ app vẽ lên biểu đồ và gửi lại) hoặc Quant AI (`quantcast.py` tự trả lời).
Chủ app có thêm AI Technical Agent: QuantTrading chạy hội đồng sáu agent, agent cuối vẽ dự báo (`panel.py`).

Mỗi câu hỏi một file. Câu trả lời giữ kèm nến lúc trả lời, nên hình vẽ luôn nằm đúng chỗ dù sau này giá được điều chỉnh vì cổ tức.
Hình vẽ lưu theo toạ độ (thứ tự nến, giá); thứ tự lớn hơn nến cuối là phần tương lai.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from src.fincept_app import bars15, panel, quantcast, sources
from src.quant_app import runner
from src.quant_app.runner import BadRequest, now

WAIT = {"quant": "Anh chị chờ em ít phút, em sẽ thực hiện phân tích đánh giá và gửi mình kết quả trong vài phút.",
        "human": "Xsigma đã nhận câu hỏi. Chuyên viên sẽ trực tiếp vẽ dự báo trên biểu đồ và gửi lại tại đây, bot Telegram sẽ báo khi có.",
        "tech": "AI Technical Agent đang làm việc: năm trường phái phân tích riêng, rồi một agent tổng hợp và vẽ biểu đồ. Thường mất 15–30 phút, anh đóng app cũng được, bot sẽ báo khi xong."}
A_DAY = {"quant": 30, "human": 10}  # của một khách
BARS, AHEAD, POINTS = {"1d": 260, "15m": 340}, 130, {"line": 2, "channel": 3, "support": 1, "resist": 1, "bars": 1}
WATCHING_S = 20
QUANT = runner.DATA  # nơi QuantTrading ghi các phiên


def rows(table: pd.DataFrame) -> list[list]:
    return table[["d", "o", "h", "l", "c", "v"]].values.tolist()


def bars(symbol: str, tf: str = "1d", more: int = 0) -> tuple[list[list], list[str] | None]:
    """Nến để vẽ, kèm các mốc giờ trong phiên nếu là khung 15 phút. `more`: lấy thêm nến cũ hơn."""
    if tf == "15m":
        table, marks = bars15.load(symbol, 60)
        return rows(table.iloc[-BARS[tf] - more:]), marks
    return [[b["d"], b["o"], b["h"], b["l"], b["c"], b["v"]] for b in sources.daily(symbol)[-BARS[tf] - more:]], None


def check(drawings: list[dict], count: int) -> None:
    for d in drawings:
        ok = len(d["p"]) == POINTS[d["t"]] and all(-count <= x <= count + AHEAD and y > 0 for x, y in d["p"])
        if not ok or d["t"] == "bars" and not 0 <= d["a"] < d["b"] < count:
            raise BadRequest("Có hình vẽ nằm ngoài biểu đồ, anh xoá hình đó rồi vẽ lại")


class Forecasts:
    """`on_event(kind, f)`: kind là "asked" (chủ app cần trả lời) hoặc "answered" (người hỏi có kết quả mà không đang xem).
    `quant(đường, nội dung)` gọi API của QuantTrading."""

    def __init__(self, folder: Path | None = None, on_event: Callable[[str, dict], None] = lambda kind, f: None,
                 quant: Callable[[str, dict], dict] | None = None) -> None:
        self.dir = (folder or sources.DATA) / "forecasts"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.quant = quant
        self.on_event, self.lock, self.looked = on_event, threading.RLock(), {}
        self.all: dict[str, dict] = {p.stem: json.loads(p.read_text("utf-8")) for p in sorted(self.dir.glob("*.json"))}
        for f in self.all.values():
            if f["mode"] == "quant" and f["status"] == "waiting":  # máy tắt giữa chừng
                f.update(status="failed", error="Máy chủ khởi động lại khi đang phân tích. Anh/chị gửi lại câu hỏi giúp em.")
                self._save(f)
            elif f["mode"] == "tech" and f["status"] == "waiting":  # hội đồng chạy bên QuantTrading nên vẫn còn
                threading.Thread(target=self._watch, args=(f,), daemon=True).start()

    def _save(self, f: dict) -> None:
        tmp = self.dir / f"{f['id']}.tmp"
        tmp.write_text(json.dumps(f, ensure_ascii=False), "utf-8")
        for i in range(5):
            try:
                tmp.replace(self.dir / f"{f['id']}.json")
                return
            except PermissionError:  # phần mềm diệt virus đang giữ file
                time.sleep(.1 * (i + 1))
        raise BadRequest("Máy chưa lưu được, thử lại giúp em")

    def _tell(self, kind: str, f: dict) -> None:
        threading.Thread(target=self.on_event, args=(kind, f), daemon=True).start()

    def ask(self, uid: int, who: str, symbol: str, h: int, mode: str, text: str, master: bool, model: str = "sonnet", tf: str = "1d") -> dict:
        text = text.strip()
        if h not in quantcast.HORIZONS.get(tf, {}) or mode not in WAIT or mode == "tech" and not master:
            raise BadRequest("Lựa chọn không đúng")
        if len(text) > 1000:
            raise BadRequest("Câu hỏi dài quá 1.000 ký tự")
        f = {"id": time.strftime("%Y%m%d%H%M%S") + secrets.token_hex(4), "tg": uid, "who": who, "symbol": symbol, "h": h, "tf": tf, "mode": mode, "text": text,
             "at": now(), "ts": time.time(), "status": "waiting", "seen": True, "mine": master}
        if mode == "tech":
            self._convene(f, model)
        with self.lock:
            today = sum(f["tg"] == uid and f["mode"] == mode and f["ts"] > time.time() - 86400 for f in self.all.values())
            if not master and today >= A_DAY[mode]:
                raise BadRequest(f"Mỗi ngày gửi được tối đa {A_DAY[mode]} câu cho mục này, anh/chị hỏi tiếp vào ngày mai giúp em")
            self.all[f["id"]] = f
            self._save(f)
        if mode == "tech":
            threading.Thread(target=self._watch, args=(f,), daemon=True).start()
        elif mode == "quant":
            threading.Thread(target=self._quant, args=(f,), daemon=True).start()
        elif not master:
            self._tell("asked", f)
        return f

    # ---------- hội đồng kĩ thuật ----------

    def _convene(self, f: dict, model: str) -> None:
        """Giao việc cho QuantTrading. Nến chụp lúc này là hệ toạ độ chung của agent và biểu đồ."""
        daily, folder = pd.DataFrame(sources.daily(f["symbol"], quantcast.HISTORY)), QUANT / "casts" / f["id"]
        if len(daily) < 60:
            raise BadRequest("Mã này chưa đủ 60 phiên giá để phân tích kĩ thuật")
        books = {"1d": (daily, "nến ngày"), "1w": (bars15.weekly(daily), "nến tuần")}
        table, marks, h = daily, None, f["h"]
        if f["tf"] == "15m":
            table, marks = bars15.load(f["symbol"])
            h *= len(marks)
            books = {"15m": (table, "nến 15 phút, giờ bắt đầu nến"), "1h": (bars15.hourly(table), "nến 1 giờ"), "1d": (daily, "nến ngày")}
        f["bars"], f["slots"] = rows(table.iloc[-BARS[f["tf"]]:]), marks
        folder.mkdir(parents=True)
        (folder / "bars.json").write_text(json.dumps({"symbol": f["symbol"], "h": h, "slots": marks, "bars": f["bars"]}), "utf-8")
        files = {}
        for k, (book, name) in books.items():
            book[["d", "o", "h", "l", "c", "v"]].to_csv(folder / f"gia_{k}.csv", index=False)
            files[f"gia_{k}.csv"] = f"{name}, {len(book)} nến từ {book.d.iloc[0]} tới {book.d.iloc[-1]}"
        place = folder.relative_to(runner.REPO).as_posix() if folder.is_relative_to(runner.REPO) else folder.as_posix()
        frame = "15 phút (M15), đối chiếu 1 giờ (H1) và ngày (D1)" if marks else "Daily (D1), đối chiếu Weekly (W1)"
        f["model"], f["run"] = model, self.quant("/api/runs", {
            "preset": panel.PRESET, "agent": None, "values": {"target": f["symbol"], "timeframe": frame}, "model": model, "effort": "high",
            "note": panel.brief(f["symbol"], h, f["text"], f["bars"], place, files, marks)})["id"]

    def _run(self, f: dict) -> dict:
        return json.loads((QUANT / "runs" / f["run"] / "run.json").read_text("utf-8"))

    def steps(self, f: dict) -> list[dict]:
        try:
            return [{"role": panel.ROLES.get(s["agent"], s["role"]), "status": s["status"], "log": s["log"][-1]["text"] if s["log"] else ""} for s in self._run(f)["steps"]]
        except (OSError, ValueError):
            return []

    def _watch(self, f: dict, pause: float = 5) -> None:
        missing = 0
        while True:
            try:
                run, missing = self._run(f), 0
            except (OSError, ValueError):  # đang được ghi, hoặc phiên đã bị xoá
                run, missing = {"status": "running"}, missing + 1
            if missing > 20:
                return self._answered(f, {"status": "failed", "error": "Không còn thấy phiên phân tích này trong QuantTrading."})
            if run["status"] != "running":
                break
            time.sleep(pause)
        if run["status"] != "done":
            bad = next((s for s in run["steps"] if s["status"] == "failed"), None) or next((s for s in run["steps"] if s["error"]), None)
            why = f"{panel.ROLES.get(bad['agent'], bad['role'])}: {bad['error']}" if bad else "Hội đồng dừng giữa chừng"
            return self._answered(f, {"status": "failed", "error": why[:400]})
        report = QUANT / "runs" / f["run"] / panel.LAST_STEP / "report.md"
        done = {"status": "done", "note": report.read_text("utf-8") if report.exists() else "", "drawings": [], "error": ""}
        try:
            done |= panel.load(QUANT / "casts" / f["id"])
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            print("Hội đồng kĩ thuật vẽ sai:", exc, flush=True)
            done["error"] = "Agent đã viết báo cáo nhưng hình vẽ không đạt kiểm tra, nên biểu đồ chỉ có nến."
        self._answered(f, done)

    def stop(self, f: dict) -> None:
        if f["mode"] == "tech" and f["status"] == "waiting":
            self.quant(f"/api/runs/{f['run']}/stop", {})

    def resume(self, f: dict) -> None:
        """Chạy tiếp từ bước hỏng; các agent đã xong không chạy lại."""
        if f["mode"] != "tech" or f["status"] != "failed":
            raise BadRequest("Dự báo này không cần chạy tiếp")
        self.quant(f"/api/runs/{f['run']}/resume", {})
        with self.lock:
            f.update(status="waiting", error="", seen=True)
            self._save(f)
        threading.Thread(target=self._watch, args=(f,), daemon=True).start()

    def _quant(self, f: dict) -> None:
        try:
            got = quantcast.forecast(f["symbol"], f["h"], f.get("tf", "1d"))
            done = {"status": "done", "bars": rows(got.pop("bars").iloc[-BARS[got["tf"]]:]), "slots": got.pop("slots"), "quant": got}
        except (BadRequest, sources.SourceError) as exc:
            done = {"status": "failed", "error": str(exc)}
        except Exception as exc:
            print("Quant AI lỗi:", repr(exc), flush=True)
            done = {"status": "failed", "error": "Quant AI chưa phân tích được mã này. Anh/chị thử lại, hoặc chọn Con người."}
        self._answered(f, done)

    def _answered(self, f: dict, done: dict) -> None:
        with self.lock:
            watching = time.time() - self.looked.get(f["id"], f["ts"] if f["mode"] == "quant" else 0) < WATCHING_S
            f.update(done, answered=now(), seen=False)
            self._save(f)
        if (not f["mine"] or f["mode"] == "tech") and not watching:
            self._tell("answered", f)

    def answer(self, fid: str, trend: str, note: str, first: str, last: str, drawings: list[dict]) -> dict:
        """Chủ app gửi dự báo, hoặc sửa bản đã gửi."""
        f = self.find(fid)
        if f["mode"] != "human":
            raise BadRequest("Câu này do máy trả lời")
        note = note.strip()
        if not note and not drawings:
            raise BadRequest("Anh vẽ ít nhất một hình hoặc viết nhận định trước khi gửi")
        kept, marks = f.get("bars") or [], f.get("slots")
        if not kept or kept[-1][0] != last:  # đang sửa bản cũ thì giữ nguyên nến cũ, hình vẽ mới không lệch
            kept, marks = bars(f["symbol"], f.get("tf", "1d"), 200)
            days = [b[0] for b in kept]
            if first not in days or last not in days:
                raise BadRequest("Biểu đồ đã cũ, anh mở lại câu hỏi này giúp em")
            kept = kept[days.index(first):days.index(last) + 1]  # đúng khung nến đã hiện lúc vẽ, dù từ đó tới giờ có thêm nến
        check(drawings, len(kept))
        self._answered(f, {"status": "done", "bars": kept, "slots": marks, "trend": trend, "note": note, "drawings": drawings})
        return f

    def find(self, fid: str, uid: int | None = None) -> dict:
        """`uid` là khách đang hỏi; None là chủ app."""
        f = self.all.get(fid) if re.fullmatch(r"[0-9a-f]{22}", fid) else None
        if not f or uid is not None and f["tg"] != uid:
            raise KeyError(fid)
        return f

    def look(self, f: dict, uid: int) -> None:
        """Người hỏi vừa mở câu này."""
        if f["tg"] != uid:
            return
        with self.lock:
            self.looked[f["id"]] = time.time()
            if not f["seen"] and f["status"] != "waiting":
                f["seen"] = True
                self._save(f)

    def listing(self, uid: int | None) -> list[dict]:
        rows = [f for f in list(self.all.values()) if uid is None or f["tg"] == uid]
        return sorted(rows, key=lambda f: f["id"], reverse=True)[:100]

    def waiting(self) -> int:
        return sum(f["status"] == "waiting" and f["mode"] == "human" and not f["mine"] for f in list(self.all.values()))

    def fresh(self, uid: int) -> int:
        return sum(f["tg"] == uid and not f["seen"] for f in list(self.all.values()))
