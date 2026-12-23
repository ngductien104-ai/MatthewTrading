"""Lưu báo cáo cuối của phiên đã xong vào vault Obsidian của anh (vault không vào git)."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from src.quant_app import runner, visuals

VAULT = runner.REPO / "Obsidian" / "MatthewObsidian"
FOLDER = "45_QuantTrading"
HEADING = "## Các phiên"
MOC = f"""# 🤖 QuantTrading — MOC

> Báo cáo từ Mini App Telegram **QuantTrading**, app tự lưu khi phiên chạy xong. Liên kết tới [[Home]].
> Phiên hỏi về mã nào thì note có link tới MOC của mã đó: mở MOC của mã, xem Backlinks là thấy.

{HEADING}
"""
_lock = threading.Lock()


def _tickers(run: dict, vault: Path) -> list[str]:
    """Mã được nhắc trong đề bài và đã có MOC trong vault."""
    words = set(re.findall(r"\w+", " ".join([run["subject"], run.get("question", ""), run["note"],
                                             *run["values"].values()]).upper()))
    return sorted(p.stem for p in (vault / "10_CoPhieu").rglob("*_MOC.md") if p.stem.removesuffix("_MOC") in words)


def save(run: dict, engine: runner.Engine, vault: Path = VAULT) -> str:
    """Ghi note và một dòng trong MOC. Gọi lại nhiều lần không ghi trùng, không đè note anh đã sửa."""
    if not vault.is_dir():
        raise FileNotFoundError("không thấy vault Obsidian")
    title = re.sub(r'[\\/:*?"<>|#^\[\]]', " ", run["agent_role"] or run["title"])
    name = f"QT_{run['created'][:10]}_{' '.join(title.split())[:60].strip(' .')}_{run['id'][9:]}"
    ask = " ".join((run.get("question") or run["subject"] or run["title"]).split())
    links = _tickers(run, vault)
    parts = [(s["role"], visuals.to_tables(engine.report_path(run, s).read_text("utf-8")).strip()) for s in runner.finals(run)]
    body = parts[0][1] if len(parts) == 1 else "\n\n---\n\n".join(f"# {role}\n\n{text}" for role, text in parts)
    head = "\n".join(["---", "type: quanttrading", f"date: {run['created'][:10]}", f"model: {run['model']}",
                      f"effort: {run['effort']}", f"agents: {json.dumps([s['role'] for s in run['steps']], ensure_ascii=False)}",
                      f"run_id: {run['id']}", "tags: [quanttrading]", "---"])
    ref = " · ".join(f"[[{x}]]" for x in ["QuantTrading_MOC", *links])
    text = f"{head}\n\n> **Đề bài:** {ask}\n>\n> {ref}\n\n{body}\n"
    plain = re.sub(r"[\[\]|]", " ", ask)[:140]
    line = f"- {run['created'][:16].replace('T', ' ')} [[{name}]]: {plain}"
    with _lock:
        folder = vault / FOLDER
        folder.mkdir(exist_ok=True)
        note, moc = folder / f"{name}.md", folder / "QuantTrading_MOC.md"
        if not note.exists():
            note.write_text(text, "utf-8")
        index = moc.read_text("utf-8") if moc.exists() else MOC
        if f"[[{name}]]" not in index:
            if HEADING not in index:
                index = f"{index.rstrip()}\n\n{HEADING}\n"
            moc.write_text(index.replace(HEADING, f"{HEADING}\n{line}", 1), "utf-8")
    return f"{FOLDER}/{name}.md"


def archive(run: dict, engine: runner.Engine, vault: Path = VAULT) -> None:
    """Lưu nếu phiên xong mà chưa lưu. Lỗi vault không được làm hỏng phiên, chỉ ghi lại để app hiện ra."""
    if run["status"] != "done" or run.get("vault"):
        return
    try:
        run["vault"] = save(run, engine, vault)
        run.pop("vault_error", None)
    except Exception as exc:
        run["vault_error"] = f"{type(exc).__name__}: {exc}"[:300]
    engine.save(run)
