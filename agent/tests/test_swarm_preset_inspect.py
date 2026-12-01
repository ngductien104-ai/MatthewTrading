"""Tests for swarm preset inspection and static validation."""

from __future__ import annotations

from pathlib import Path

from src.swarm import presets


def test_all_bundled_presets_inspect_without_errors() -> None:
    """Bundled presets should have valid agent/task references and DAGs."""
    for entry in presets.list_presets():
        report = presets.inspect_preset(entry["name"])
        assert report["valid"], f"{entry['name']} errors: {report['errors']}"
        assert report["layers"], f"{entry['name']} has no execution layers"


def test_inspect_preset_returns_dry_run_layers() -> None:
    report = presets.inspect_preset("investment_committee")

    assert report["valid"]
    assert report["variables"] == ["market", "target"]
    assert report["layers"][0] == [
        {"task_id": "task-bull", "agent_id": "bull_advocate"},
        {"task_id": "task-bear", "agent_id": "bear_advocate"},
    ]
    assert report["layers"][-1] == [
        {"task_id": "task-decision", "agent_id": "portfolio_manager"}
    ]


def test_risk_committee_has_production_risk_workstreams() -> None:
    """Risk committee must fan out across all material risk dimensions."""
    report = presets.inspect_preset("risk_committee")

    assert report["valid"]
    assert report["warnings"] == []
    assert report["variables"] == ["goal"]
    assert report["layers"][0] == [
        {"task_id": "task-drawdown", "agent_id": "drawdown_analyst"},
        {"task_id": "task-tail", "agent_id": "tail_risk_analyst"},
        {"task_id": "task-regime", "agent_id": "regime_detector"},
        {"task_id": "task-portfolio-risk", "agent_id": "portfolio_risk_analyst"},
    ]
    assert report["layers"][-1] == [
        {"task_id": "task-aggregate", "agent_id": "aggregator"}
    ]


def test_vietnam_convertible_bond_preset_gates_on_verified_terms() -> None:
    report = presets.inspect_preset("convertible_bond_team_VN")

    assert report["valid"]
    assert report["warnings"] == []
    assert report["variables"] == ["goal", "target"]
    assert report["layers"][0] == [
        {"task_id": "task-terms", "agent_id": "terms_analyst"}
    ]
    assert report["layers"][1] == [
        {"task_id": "task-credit", "agent_id": "credit_analyst"},
        {"task_id": "task-equity", "agent_id": "equity_analyst"},
        {"task_id": "task-option", "agent_id": "option_analyst"},
    ]
    assert report["layers"][-1] == [
        {"task_id": "task-decision", "agent_id": "investment_chair"}
    ]

    preset_text = (
        presets.PRESETS_DIR / "convertible_bond_team_VN.yaml"
    ).read_text(encoding="utf-8")
    assert "benchmark comparison against the CSI Convertible Bond Index" not in preset_text
    assert "Top 30" not in preset_text
    assert "DataPro" in preset_text
    assert "HNX/CBIS" in preset_text
    for unavailable_alias in (
        "get_market_data",
        "get_financial_statements",
        "financial_rigor",
        "report_audit",
    ):
        assert unavailable_alias not in preset_text


def test_inspect_preset_reports_invalid_references(
    tmp_path: Path,
    monkeypatch,
) -> None:
    preset_dir = tmp_path / "presets"
    preset_dir.mkdir()
    (preset_dir / "broken.yaml").write_text(
        """
name: broken
title: Broken Preset
agents:
  - id: analyst
    role: Analyst
    system_prompt: ""
tasks:
  - id: task-a
    agent_id: missing_agent
    prompt_template: "Analyze {target}"
    depends_on: [missing_task]
variables:
  - name: market
""",
        encoding="utf-8",
    )

    monkeypatch.setattr(presets, "PRESETS_DIR", preset_dir)

    report = presets.inspect_preset("broken")

    assert not report["valid"]
    assert "Task 'task-a' references unknown agent 'missing_agent'" in report["errors"]
    assert "Task 'task-a' depends on unknown task 'missing_task'" in report["errors"]
    assert "Prompt templates use undeclared variables: target" in report["warnings"]
    assert "Declared variables are not used by task prompt templates: market" in report["warnings"]
