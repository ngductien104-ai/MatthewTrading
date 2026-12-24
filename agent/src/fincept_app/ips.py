"""IPS trong app: bảng hỏi, hồ sơ rủi ro và cảnh báo.

Một kho duy nhất với website: câu hỏi, cách chấm và cách ghi đều gọi `server/ips.py` của website (hàm `save` có khoá liên tiến trình
và giữ lịch sử), nên hồ sơ khách điền ở đây hiện ngay trên website và ngược lại.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

from src.fincept_app import analytics, desk
from src.fincept_app import sources as src
from src.quant_app.runner import BadRequest


def site():
    """Module ips.py của website."""
    def load():
        spec = importlib.util.spec_from_file_location("fincept_site_ips", src.FINCEPT / "server/ips.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    return src.cache.get("ips-site", 86400, load)


def profiles() -> dict[str, dict]:
    return site().load(str(src.FINCEPT), src.TENANT)


def form() -> dict:
    """Câu hỏi cho màn hình điền. Không gửi điểm của từng đáp án để người trả lời không bị dẫn."""
    mod = site()
    return {"questions": [{"id": q, "text": text, "options": [[code, label] for code, label, _ in options]} for q, _, text, options in mod.QUESTIONS],
            "texts": [{"id": i, "text": text, "max": n} for i, text, n in mod.TEXT_FIELDS]}


def submit(pid: str, answers: dict, by: str, again: bool) -> dict:
    """Ghi bản trả lời. Khách chỉ gửi được một lần; chủ app được cập nhật lại."""
    mod, person = site(), desk.find(pid)
    if pid in profiles() and not again:
        raise BadRequest("Anh/chị đã gửi IPS rồi. Muốn sửa thì nhắn chuyên viên tư vấn")
    try:
        clean = mod.validate({"schema": mod.SCHEMA, "answers": answers})
        at = src.now().isoformat(timespec="seconds")
        parsed = {"name": person["name"], "owner": person.get("owner") or "", "answers": clean, "issuedAt": at, "submittedAt": at}
        return mod.save(str(src.FINCEPT), src.TENANT, parsed, by, person, "mini app")
    except ValueError as exc:
        raise BadRequest(str(exc)) from None


def _input(person: dict, profile: dict, rows: dict, icb: dict) -> dict:
    items = analytics.holdings(person, rows)
    total = analytics.totals(items)
    return {"id": person["id"], "profile": profile, "pnlPct": total["pnlPct"] or 0, "holdings": [
        {"symbol": x["s"], "quantity": x["qty"], "weight": x["value"] / total["value"] * 100 if total["value"] else 0,
         "sector": x["sector"] or icb.get(x["s"], "").upper(), "unrealizedPnlPct": (x["price"] / x["cost"] - 1) * 100 if x["cost"] else 0} for x in items]}


def checks() -> dict[str, dict]:
    """{danh mục: cảnh báo và chỉ số rủi ro} của mọi khách đã có IPS."""
    have, version = profiles(), src.book_version()

    def load() -> dict:
        rows, icb = src.quotes()["rows"], src.sectors()
        clients = [_input(p, have[p["id"]], rows, icb) for p in src.portfolio_book()["portfolios"] if p["id"] in have]
        if not clients:
            return {}
        closes = {}
        for s in {x["symbol"] for c in clients for x in c["holdings"]} | {"VNINDEX"}:
            try:
                closes[s] = desk.daily(s)["c"]
            except src.SourceError:
                pass  # thiếu lịch sử thì bộ kiểm tự bỏ nhóm cảnh báo cần chuỗi giá
        caps = [{"s": q["s"], "ty": "STOCK", "cap": q["so"] * q["c"]} for q in rows.values() if q["t"] == "STOCK"]
        node = shutil.which("node")
        if not node:
            raise src.SourceError("Máy chủ thiếu Node nên chưa tính được cảnh báo IPS")
        got = subprocess.run([node, str(Path(__file__).with_name("ips_check.js")), str(src.FINCEPT / "app/core")], capture_output=True, timeout=60,
                             input=json.dumps({"clients": clients, "caps": caps, "closes": closes, "rf": analytics.RF}).encode(),
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if got.returncode:
            raise src.SourceError("Bộ kiểm IPS báo lỗi: " + got.stderr.decode("utf-8", "replace").strip()[-200:])
        return json.loads(got.stdout)
    # Khoá theo sổ và lần nộp: vừa gửi IPS hay vừa nhập sổ mới thì không được thấy bản cũ.
    stamp = max((p.get("uploadedAt") or "" for p in have.values()), default="")
    return src.cache.get(f"ips:{version}:{len(have)}:{stamp}", 120, load)


LIMITS = [("maxStock", "Một mã nhiều nhất", "IPS-01", "%"), ("maxSector", "Một ngành nhiều nhất", "IPS-02", "%"), ("minPositions", "Số mã ít nhất", "IPS-03", " mã"),
          ("positionLoss", "Mã lỗ sâu nhất", "IPS-04", "%"), ("maxLoss", "Cả danh mục lỗ", "IPS-05", "%"), ("maxSmallCap", "Cổ phiếu vốn hoá nhỏ", "IPS-06", "%"),
          ("maxRiskScore", "Điểm rủi ro", "IPS-09", "/100"), ("maxVol", "Biến động một năm", "IPS-10", "%"), ("drawdown", "Sụt từ đỉnh", "IPS-11", "%"),
          ("maxBeta", "Beta so với VN-Index", "IPS-12", "")]


def view(pid: str, master: bool) -> dict:
    """Hồ sơ rủi ro của một khách: khẩu vị, hạn mức so với danh mục hiện tại và cảnh báo của riêng khách đó."""
    person, profile = desk.find(pid), profiles().get(pid)
    if not profile:
        return {"id": pid, "name": person["name"], "filled": False}
    r, got = profile["result"], checks()[pid]
    data = _input(person, profile, src.quotes()["rows"], src.sectors())
    held, m = data["holdings"], got["metrics"]
    groups: dict[str, float] = {}
    for x in held:
        if x["sector"]:
            groups[x["sector"]] = groups.get(x["sector"], 0) + x["weight"]
    big, sec = max(held, key=lambda x: x["weight"], default=None), max(groups.items(), key=lambda x: x[1], default=None)
    worst = min(held, key=lambda x: x["unrealizedPnlPct"], default=None)
    now = {"maxStock": big and (big["weight"], big["symbol"]), "maxSector": sec and (sec[1], sec[0].capitalize()), "minPositions": held and (len(held), ""),
           "positionLoss": worst and (max(0, -worst["unrealizedPnlPct"]), worst["symbol"]), "maxLoss": held and (max(0, -data["pnlPct"]), ""),
           "maxSmallCap": held and (got["small"], "")}
    if got["ready"]:
        now |= {"maxRiskScore": (m["riskScore"], ""), "maxVol": (m["volatility"], ""), "drawdown": (abs(m["maxDrawdown"]), ""),
                "maxBeta": m["beta"] is not None and (m["beta"], "")}
    limit = r["limits"] | got["risk"] | {"drawdown": r["limits"]["maxLoss"]}
    level = {}
    for a in got["alerts"]:
        level.setdefault(a["code"], a["level"])
    rules = [{"name": name, "limit": limit[k], "now": now[k][0] if now.get(k) else None, "what": now[k][1] if now.get(k) else "", "unit": unit,
              "least": k == "minPositions", "level": level.get(code)} for k, name, code, unit in LIMITS]
    a = profile["answers"]
    mod = site()
    said = [[mod.QMAP[q][2], mod._label(q, a[q])] for q in mod.QMAP if a.get(q)] + [[t, a[i]] for i, t, _ in mod.TEXT_FIELDS if a.get(i)]
    out = {"id": pid, "name": person["name"], "filled": True, "level": r["level"], "profile": r["profile"], "ability": r["ability"], "willingness": r["willingness"],
           "facts": [["Mục tiêu", r["objectiveLabel"]], ["Nắm giữ", r["horizonLabel"]], ["Lợi nhuận kỳ vọng", r["returnTargetLabel"]],
                     ["Có thể rút trong 12 tháng", r["liquidityLabel"]], ["Vay ký quỹ", f"Tối đa {r['limits']['maxMargin']}%" if r["limits"]["maxMargin"] else "Không dùng"],
                     ["Mã không muốn giữ", ", ".join(r["excluded"]) or "Không có"], ["Ràng buộc riêng", a.get("constraints") or "Không có"]],
           "rules": rules, "alerts": [{k: x[k] for k in ("code", "level", "title", "detail", "symbol")} for x in got["alerts"]],
           "said": said, "signer": a.get("signer"), "at": profile.get("submittedAt") or profile.get("uploadedAt")}
    if not master:  # câu cảnh báo của website viết cho người tư vấn; khách đọc thì gọi là anh/chị
        for x in out["alerts"]:
            x |= {k: x[k].replace("khách", "anh/chị") for k in ("title", "detail")}
    if master:  # lời nhắc viết cho người tư vấn, không phải cho khách
        out["notes"] = r.get("notes") or []
    return out


def queue() -> dict:
    """Hàng đợi cảnh báo của mọi khách. Chỉ dành cho chủ app."""
    have, got = profiles(), checks()
    book = src.portfolio_book()["portfolios"]
    people = [{"id": p["id"], "name": p["name"], "owner": p.get("owner") or "", "level": have[p["id"]]["result"]["level"], "profile": have[p["id"]]["result"]["profile"],
               "at": have[p["id"]].get("submittedAt") or have[p["id"]].get("uploadedAt"),
               "alerts": [{k: x[k] for k in ("code", "level", "title", "detail", "symbol")} for x in got[p["id"]]["alerts"]]} for p in book if p["id"] in got]
    people.sort(key=lambda p: (-sum(a["level"] == "HIGH" for a in p["alerts"]), -len(p["alerts"])))
    return {"people": people, "clients": len(book), "missing": [{"id": p["id"], "name": p["name"], "owner": p.get("owner") or ""} for p in book if p["id"] not in have]}
