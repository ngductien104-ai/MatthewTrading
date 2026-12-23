"""Tra cứu dữ liệu FinceptTerminal từ dòng lệnh. Claude trong thẻ AI Chat dùng công cụ này; chỉ đọc, không ghi.

    .venv/Scripts/python.exe agent/src/fincept_app/query.py <lệnh> [tham số]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.fincept_app import analytics, sources  # noqa: E402

HELP = """market                    chỉ số, độ rộng, ngành, mã kéo/đè chỉ số, khối ngoại, thế giới
quote MÃ [MÃ...]          giá, định giá, kỹ thuật, khối ngoại 20 phiên, khách đang giữ
history MÃ [1D|1M|3M|6M|1Y]  chuỗi giá OHLC, MA20, MA50
portfolios [từ khoá]      tổng sổ khách và danh sách khách (lọc theo tên, tài khoản, hoặc mã đang giữ)
client ID                 một danh mục: vị thế, lãi lỗ, tỷ trọng ngành, rủi ro
signals                   khuyến nghị đã phát hành và kết quả theo dõi
scan                      quét kỹ thuật toàn thị trường
alerts                    cảnh báo God Eyes còn mới
news [từ khoá]            tin 48 giờ qua từ RSS các báo
bulletin [YYYY-MM-DD]     bản tin ngày: nhận định, lịch kinh tế, tin chính
reports [từ khoá]         báo cáo QuantTrading đã chạy và đường dẫn file để Read"""


def reports(word: str) -> list[dict]:
    out = []
    for path in sorted((sources.AGENT_DIR / ".quant_app/runs").glob("*/run.json"), reverse=True):
        run = json.loads(path.read_text("utf-8"))
        text = f"{run['title']} {run['subject']} {run.get('question', '')}"
        if word.lower() in text.lower():
            files = [f.relative_to(sources.REPO).as_posix() for f in path.parent.glob("*/report.md")]
            out.append({"created": run["created"], "title": run["title"], "subject": run["subject"], "status": run["status"], "reports": files})
    return out[:15]


def find_people(word: str) -> dict:
    data = analytics.portfolios()
    if word:
        held = {p["id"] for p in sources.portfolio_book()["portfolios"] for a in p["assets"] if a["symbol"] == word.upper() and a["quantity"] > 0}
        data["people"] = [p for p in data["people"] if word.lower() in f"{p['name']} {p['owner']}".lower() or p["id"] in held]
    data["matched"], data["people"] = len(data["people"]), data["people"][:60]
    return data


def run(cmd: str, args: list[str]):
    word = " ".join(args)
    if cmd == "market":
        data = analytics.overview()
        for g in data["heat"]:
            g["items"] = g["items"][:4]
        return data
    if cmd == "quote" and args:
        return [analytics.symbol_page(s.upper()) for s in args[:8]]
    if cmd == "history" and args:
        return analytics.chart(args[0].upper(), args[1].upper() if len(args) > 1 else "3M")
    if cmd == "portfolios":
        return find_people(word)
    if cmd == "client" and args:
        data = analytics.portfolio(args[0])
        history = data.get("history") or {}
        for k in ("labels", "book", "index"):  # chuỗi vẽ hình: chỉ cần điểm đầu và cuối
            if k in history:
                history[k] = [history[k][0], history[k][-1]]
        return data
    if cmd == "signals":
        return analytics.signals()
    if cmd == "scan":
        return analytics.scan()
    if cmd == "alerts":
        return sources.god_eyes()
    if cmd == "news":
        data = sources.news()
        data["items"] = [n for n in data["items"] if re.search(re.escape(word), n["title"] + n["summary"], re.I)][:40]
        return data
    if cmd == "bulletin":
        data = sources.bulletin(args[0] if args else None)
        return {k: data.get(k) for k in ("date", "generatedAt", "outlook", "vnindex", "table", "view", "news", "calendar")}
    if cmd == "reports":
        return reports(word)
    raise SystemExit(HELP)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        raise SystemExit(HELP)
    try:
        print(json.dumps(run(sys.argv[1], sys.argv[2:]), ensure_ascii=False, separators=(",", ":")))
    except sources.SourceError as exc:
        raise SystemExit(f"LỖI NGUỒN: {exc}") from None
