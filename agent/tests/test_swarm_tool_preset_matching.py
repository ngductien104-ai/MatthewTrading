"""Regression coverage for SwarmTool natural-language preset routing."""

from __future__ import annotations

import src.tools.swarm_tool as swarm_tool


def test_explicit_preset_name_wins_over_keyword_scoring() -> None:
    prompt = (
        "[Swarm Team Mode] Use the investment_committee preset to evaluate "
        "whether to go long or short on NVDA given current market conditions"
    )

    assert swarm_tool._match_preset(prompt) == "investment_committee"


def test_plain_given_does_not_trigger_iv_derivatives_match() -> None:
    prompt = "Evaluate whether to go long or short on NVDA given current market conditions"

    assert swarm_tool._match_preset(prompt) != "derivatives_strategy_desk"


def test_explicit_preset_name_accepts_spaces() -> None:
    prompt = "Use the investment committee preset for NVDA"

    assert swarm_tool._match_preset(prompt) == "investment_committee"


def test_vietnamese_convertible_bond_request_uses_vietnam_preset() -> None:
    prompt = "Phân tích trái phiếu chuyển đổi của một doanh nghiệp Việt Nam"

    assert swarm_tool._match_preset(prompt) == "convertible_bond_team_VN"


def test_explicit_vietnam_convertible_preset_builds_supported_variables() -> None:
    prompt = "Dùng preset convertible_bond_team_VN để phân tích thương vụ TPCĐ HAH"

    assert swarm_tool._match_preset(prompt) == "convertible_bond_team_VN"
    variables = swarm_tool._build_variables("convertible_bond_team_VN", prompt)
    assert variables == {"target": prompt, "goal": prompt}
