"""Danh mục nhóm agent cho giao diện: tên tiếng Việt, nhóm việc, ô nhập liệu.

Nội dung agent luôn đọc trực tiếp từ YAML preset. File này chỉ thêm nhãn hiển
thị; preset mới chưa có nhãn vẫn hiện, nằm ở nhóm "Khác" với tiêu đề gốc.
"""

from __future__ import annotations

from functools import lru_cache

from src.swarm.presets import PRESETS_DIR, load_preset
from src.swarm.task_store import topological_layers
from src.swarm.models import SwarmTask

GROUPS = {
    "Cổ phiếu": {
        "fundamental_research_team": ("Phân tích cơ bản chuyên sâu", "Tài chính, định giá, chất lượng; phản biện chéo rồi ra báo cáo"),
        "investment_committee": ("Hội đồng đầu tư", "Phe mua và phe bán tranh biện, soát rủi ro, PM chốt"),
        "value_investing_committee_VN": ("Hội đồng đầu tư giá trị", "Buffett, Munger, Đoàn Vĩnh Bình, Lý Lục cùng soi một doanh nghiệp"),
        "equity_research_team": ("Nhóm nghiên cứu cổ phiếu", "Từ vĩ mô đến ngành đến cổ phiếu"),
        "earnings_research_desk": ("Bàn mùa kết quả kinh doanh", "Chất lượng lợi nhuận, kỳ vọng, phản ứng giá quanh KQKD"),
        "technical_analysis_panel": ("Hội đồng phân tích kỹ thuật", "TA cổ điển, Ichimoku, Gann, Elliott, SMC và trọng tài"),
        "event_driven_task_force": ("Đội săn sự kiện", "Quét sự kiện, đo tác động, dựng chiến lược"),
    },
    "Thị trường": {
        "vn_market_daily_brief": ("Bản tin thị trường hằng ngày", "Diễn biến, dòng tiền, ngành, tin tức, dựng dashboard"),
        "macro_strategy_forum": ("Diễn đàn chiến lược vĩ mô", "Toàn cầu, Việt Nam, chính sách và chiến lược gia trưởng"),
        "macro_rates_fx_desk": ("Bàn lãi suất, tỷ giá", "Đường cong lợi suất, USD/VND, lạm phát, phân bổ"),
        "sector_rotation_team": ("Xoay vòng ngành", "Chu kỳ, sức khoẻ ngành, dòng tiền"),
        "sentiment_intelligence_team": ("Tình báo tâm lý", "Tin tức, mạng xã hội, dòng tiền"),
        "social_alpha_team": ("Alpha mạng xã hội", "Diễn đàn, KOL, phát hiện đội lái"),
        "geopolitical_war_room": ("Phòng tác chiến địa chính trị", "Khủng hoảng, năng lượng, chuỗi cung ứng"),
    },
    "Định lượng": {
        "quant_strategy_desk": ("Bàn chiến lược định lượng", "Sàng lọc, nhân tố, backtest, soát rủi ro"),
        "factor_research_committee": ("Hội đồng nghiên cứu nhân tố", "Khai phá, kiểm định, kết hợp nhân tố"),
        "ml_quant_lab": ("Phòng học máy định lượng", "Đặc trưng, mô hình, backtest"),
        "pairs_research_lab": ("Giao dịch cặp", "Tương quan, đồng tích hợp, vi cấu trúc"),
        "statistical_arbitrage_desk": ("Kinh doanh chênh lệch thống kê", "Quét cặp, vi cấu trúc, chiến lược, giám sát"),
        "derivatives_strategy_desk": ("Bàn phái sinh", "Biến động, thiết kế vị thế, rủi ro Greeks"),
        "third_eyes_watch": ("Third Eyes: giám sát", "Đọc gói bằng chứng, nêu cảnh báo"),
        "third_eyes_research": ("Third Eyes: nghiên cứu", "Đọc gói bằng chứng, kiểm định"),
    },
    "Danh mục và rủi ro": {
        "risk_committee": ("Uỷ ban rủi ro", "Sụt giảm, đuôi rủi ro, chế độ thị trường, thanh khoản"),
        "portfolio_review_board": ("Hội đồng soát xét danh mục", "Hiệu suất, rủi ro, chất lượng khớp lệnh"),
        "etf_allocation_desk": ("Bàn phân bổ ETF", "Sàng lọc ETF, vĩ mô, ngân sách rủi ro"),
        "fund_selection_panel": ("Chọn quỹ mở", "Sàng lọc, phân rã phong cách, dựng FOF"),
        "global_allocation_committee": ("Phân bổ toàn cầu", "Trung Quốc, Hong Kong và Mỹ, crypto"),
        "global_equities_desk": ("Cổ phiếu toàn cầu", "Trung Quốc, Mỹ và Hong Kong, crypto"),
    },
    "Trái phiếu, hàng hoá, crypto": {
        "credit_research_team": ("Nghiên cứu tín dụng", "Tổ chức phát hành, lãi suất, ngành"),
        "convertible_bond_team_VN": ("Trái phiếu chuyển đổi Việt Nam", "Điều khoản, tín dụng, pha loãng, quyền chọn"),
        "convertible_bond_team": ("Trái phiếu chuyển đổi quốc tế", "Sàn trái phiếu, cổ phiếu cơ sở, quyền chọn"),
        "commodity_research_team_VN": ("Hội đồng hàng hoá Việt Nam", "Cung, cầu, chu kỳ, ánh xạ sang cổ phiếu Việt Nam"),
        "commodity_research_team": ("Nghiên cứu hàng hoá quốc tế", "Cung, cầu, chu kỳ"),
        "crypto_research_lab": ("Nghiên cứu crypto", "On-chain, DeFi, tâm lý"),
        "crypto_trading_desk": ("Bàn giao dịch crypto", "Funding, thanh lý, dòng stablecoin, rủi ro"),
    },
    "Khác": {
        "iching_oracle_council_VN": ("Hội đồng Kinh Dịch", "Lập quẻ, bốn trường phái luận, Lão sư kết"),
    },
}

VN_MARKET = ["Việt Nam / HOSE", "VN30", "HNX", "UPCOM"]
# tên biến -> (nhãn, ví dụ, lựa chọn nhanh, có điền sẵn lựa chọn đầu không)
FIELDS = {
    "target": ("Mã hoặc đối tượng", "HPG", [], False),
    "company": ("Doanh nghiệp", "FPT", [], False),
    "market": ("Thị trường", "Việt Nam / HOSE", VN_MARKET, True),
    "goal": ("Mục tiêu nghiên cứu", "Anh muốn trả lời câu hỏi gì?", [], False),
    "timeframe": ("Khung thời gian", "Ngày và tuần", ["Ngày và tuần", "1–3 tháng", "6–12 tháng", "Trong phiên"], True),
    "horizon": ("Tầm nhìn", "3 tháng", ["1 tháng", "3 tháng", "6 tháng", "1 năm"], True),
    "risk_profile": ("Khẩu vị rủi ro", "", ["Thận trọng", "Cân bằng", "Tăng trưởng"], True),
    "risk_tolerance": ("Khẩu vị rủi ro", "", ["Thận trọng", "Cân bằng", "Tăng trưởng"], True),
    "fund_type": ("Loại quỹ", "", ["Quỹ cổ phiếu", "Quỹ trái phiếu", "Quỹ cân bằng"], True),
    "view": ("Quan điểm thị trường", "", ["Tăng", "Giảm", "Đi ngang", "Mua biến động", "Bán biến động"], True),
    "factor_type": ("Loại nhân tố", "", ["Giá trị", "Động lượng", "Chất lượng", "Tăng trưởng", "Thay thế"], True),
    "target_variable": ("Biến cần dự báo", "", ["Lợi suất", "Chiều giá", "Biến động"], True),
    "event_type": ("Loại sự kiện", "", ["Tất cả", "M&A", "KQKD", "Chính sách", "Giao dịch nội bộ"], True),
    "strategy_type": ("Kiểu chiến lược", "Để trống cho agent tự chọn", [], False),
    "sector": ("Ngành", "Để trống là toàn thị trường", ["Ngân hàng", "Chứng khoán", "Bất động sản", "Thép"], False),
    "commodity": ("Hàng hoá", "Vàng, dầu thô, đồng", [], False),
    "crisis": ("Khủng hoảng", "Phong toả eo biển Hormuz", [], False),
    "portfolio": ("Danh mục", "Mã, tỷ trọng, tiền mặt", [], False),
    "review_period": ("Kỳ soát xét", "", ["Tháng", "Quý"], True),
    "question": ("Câu hỏi xin quẻ", "", [], False),
    "method": ("Phép lập quẻ", "", ["coins", "time", "numbers"], True),
    "cast_input": ("Kết quả gieo", "Để trống thì máy tự gieo", [], False),
    "asked_at": ("Thời điểm gieo", "Để trống là bây giờ", [], False),
    "asker": ("Người hỏi", "Nam, tự xem cho mình", [], False),
    "session": ("Phiên", "", ["morning", "close"], True),
    "pack": ("File gói bằng chứng", "đường dẫn .json trong dự án", [], False),
}
CHOICE_LABELS = {
    "morning": "Phiên sáng", "close": "Cuối phiên",
    "coins": "Gieo 3 đồng xu", "time": "Theo thời gian", "numbers": "Theo hai số",
}
# Nhập dài thì dùng ô nhiều dòng.
LONG_FIELDS = {"goal", "portfolio", "question", "crisis"}
# Preset riêng cần nhãn hoặc lựa chọn khác mặc định.
OVERRIDES = {
    ("crypto_trading_desk", "target"): ("Tài sản", "BTC-USDT", ["BTC-USDT", "ETH-USDT", "SOL-USDT"], True),
    ("crypto_research_lab", "target"): ("Tài sản", "BTC", ["BTC", "ETH", "SOL"], True),
    ("macro_strategy_forum", "market"): ("Thị trường", "Việt Nam / VN-Index", ["Việt Nam / VN-Index", "Cổ phiếu vốn hoá lớn", "Đa tài sản VND"], True),
    ("credit_research_team", "market"): ("Thị trường trái phiếu", "", ["Trái phiếu doanh nghiệp", "Trái phiếu chính phủ", "Trái phiếu ngân hàng"], True),
    ("credit_research_team", "target"): ("Tổ chức phát hành hoặc ngành", "Trái phiếu bất động sản", [], False),
    ("convertible_bond_team", "market"): ("Thị trường", "Trái phiếu chuyển đổi Trung Quốc", [], False),
}
# Biến do bước chuẩn bị tự điền, không hỏi người dùng.
AUTO_VARS = {
    "vn_market_daily_brief": {"pack"},
    "commodity_research_team_VN": {"datapack_path", "vn_proxies"},
}

# Phase 0 theo CLAUDE.md: phân tích doanh nghiệp phải có FACTS.md trước.
# True = luôn là một doanh nghiệp, không được báo "không áp dụng".
FACTS_PRESETS = {
    "fundamental_research_team": True,
    "investment_committee": True,
    "value_investing_committee_VN": True,
    "earnings_research_desk": True,
    "convertible_bond_team_VN": True,
    "equity_research_team": False,
    "risk_committee": False,
    "credit_research_team": False,
}


def preset_names() -> list[str]:
    return sorted(p.stem for p in PRESETS_DIR.glob("*.yaml"))


def prep_kind(preset: str) -> str | None:
    if preset in FACTS_PRESETS:
        return "facts"
    return {"vn_market_daily_brief": "market", "commodity_research_team_VN": "commodity"}.get(preset)


def fields(preset: str, data: dict) -> list[dict]:
    out = []
    for var in data.get("variables", []):
        name = var["name"]
        if name in AUTO_VARS.get(preset, ()):
            continue
        label, hint, choices, prefill = OVERRIDES.get((preset, name)) or FIELDS.get(name) or (
            name, var.get("description", ""), [], False)
        options = [{"value": c, "label": CHOICE_LABELS.get(c, c)} for c in choices]
        strict = name in {"session", "method"}
        if (preset, name) == ("commodity_research_team_VN", "commodity"):
            options, strict, prefill = commodity_options(), True, True
        out.append({
            "name": name, "label": label, "hint": hint, "options": options, "strict": strict,
            "required": bool(var.get("required")), "long": name in LONG_FIELDS,
            "default": options[0]["value"] if prefill and options else "",
        })
    return out


def tasks_of(data: dict) -> list[SwarmTask]:
    return [SwarmTask(**{k: v for k, v in t.items() if k in SwarmTask.model_fields and v is not None})
            for t in data["tasks"]]


@lru_cache(maxsize=1)
def commodity_options() -> list[dict]:
    names = {
        "oil_crude": "Dầu thô WTI", "oil_brent": "Dầu Brent", "gas": "Khí tự nhiên", "gas_vn": "Xăng dầu bán lẻ VN",
        "copper": "Đồng", "aluminium": "Nhôm", "gold": "Vàng thế giới", "gold_vn": "Vàng SJC", "steel": "Thép HRC",
        "steel_vn": "Thép xây dựng VN", "iron_ore": "Quặng sắt", "coke": "Than cốc", "rubber": "Cao su",
        "sugar": "Đường thô", "corn": "Ngô", "soybean": "Đậu tương", "coffee": "Cà phê Arabica",
        "pork": "Heo hơi VN", "urea": "Phân urê",
    }
    return [{"value": k, "label": v} for k, v in names.items()]


def commodity_label(value: str) -> str:
    return next((o["label"] for o in commodity_options() if o["value"] == value), value)


def describe(preset: str) -> dict:
    data = load_preset(preset)
    group, (title, blurb) = "Khác", (data.get("title") or preset, data.get("description", ""))
    for g, items in GROUPS.items():
        if preset in items:
            group, (title, blurb) = g, items[preset]
    tasks = tasks_of(data)
    agent_of = {t.id: t.agent_id for t in tasks}
    return {
        "name": preset, "title": title, "blurb": blurb, "group": group, "prep": prep_kind(preset),
        "agents": [{"id": a["id"], "role": a["role"], "skills": a.get("skills", [])} for a in data["agents"]],
        "layers": [[agent_of[t] for t in layer] for layer in topological_layers(tasks)],
        "steps": len(tasks), "fields": fields(preset, data),
    }


def catalog() -> dict:
    items = [describe(n) for n in preset_names()]
    order = {n: i for i, n in enumerate(n for g in GROUPS.values() for n in g)}
    items.sort(key=lambda d: order.get(d["name"], 999))
    return {"groups": list(GROUPS), "presets": items}
