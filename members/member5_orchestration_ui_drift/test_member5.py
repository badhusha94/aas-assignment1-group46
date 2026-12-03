"""Tests for Member 5: Versioning/Rollback, Drift Monitor, DAG Orchestrator, and FastAPI."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import LearningModule, TimelineDiff
from members.member5_orchestration_ui_drift.api import app
from members.member5_orchestration_ui_drift.drift_monitor import evaluate_drift, export_prometheus_metrics
from members.member5_orchestration_ui_drift.orchestrator import run_end_to_end_pipeline
from members.member5_orchestration_ui_drift.version_registry import (
    compute_dataset_checksums,
    get_active_plan,
    get_lineage_history,
    rollback_plan,
)


def test_dataset_checksums_and_orchestrator_end_to_end(tmp_path: Path):
    checksums = compute_dataset_checksums()
    assert "profiles/case1_newhire_onboarding.json" in checksums
    assert all(len(h) == 64 for h in checksums.values())

    db_path = tmp_path / "oltp.db"
    ops_log = tmp_path / "pipeline_runs.jsonl"
    reg_path = tmp_path / "version_registry.json"

    result = run_end_to_end_pipeline(
        mode="batch",
        db_path=db_path,
        ops_log_path=ops_log,
        registry_path=reg_path,
        quarantine_dir=tmp_path / "quarantine",
    )

    assert len(result["stages"]) == 5
    assert all(s["status"] == "SUCCESS" for s in result["stages"])
    assert set(result["quality_gates"]["passed_ids"]) >= {"EMP-1001", "EMP-2042", "EMP-3088"}
    assert len(result["quality_gates"]["quarantined"]) == 3
    assert len(result["timeline_diffs"]) == 3

    assert ops_log.exists()
    logged_runs = [json.loads(line) for line in ops_log.read_text().splitlines() if line.strip()]
    assert len(logged_runs) == 1
    assert logged_runs[0]["run_id"] == result["run_id"]

    history = get_lineage_history(registry_path=reg_path)
    assert len(history) == 1
    assert history[0]["plan_versions"]["EMP-1001"] == 2


def test_plan_rollback_v2_to_v1(tmp_path: Path):
    db_path = tmp_path / "oltp.db"
    ops_log = tmp_path / "pipeline_runs.jsonl"
    reg_path = tmp_path / "version_registry.json"

    run_end_to_end_pipeline(
        mode="batch",
        db_path=db_path,
        ops_log_path=ops_log,
        registry_path=reg_path,
        quarantine_dir=tmp_path / "quarantine",
    )
    active_v2 = get_active_plan("EMP-1001", db_path=db_path)
    assert active_v2 is not None and active_v2.plan_version == 2

    restored_v1 = rollback_plan("EMP-1001", target_version=1, db_path=db_path)
    assert restored_v1.plan_version == 1
    assert restored_v1.weekly_bandwidth_hours == 6.0

    current_active = get_active_plan("EMP-1001", db_path=db_path)
    assert current_active is not None and current_active.plan_version == 1


def test_drift_monitor_detects_slippage_and_jd_drift():
    jds = [
        {
            "jd_id": "JD-ARCH-L3",
            "status": "ACTIVE",
            "required_skills": {"agentic_mcp_gateway": 4.6, "python": 4.5},
        }
    ]
    modules_raw = json.loads(
        (REPO_ROOT / "data" / "catalogues" / "learning_modules.json").read_text()
    )["learning_modules"]
    modules = [LearningModule(**m) for m in modules_raw]
    diffs = [
        TimelineDiff(
            plan_id="PLAN-EMP-1001-V2",
            employee_id="EMP-1001",
            from_version=1,
            to_version=2,
            event_id="EVT-CRUNCH-1001",
            triggered_at=datetime.now(timezone.utc),
            old_weekly_hours=6.0,
            new_weekly_hours=1.5,
            module_shifts=[{"module_id": "MOD-ONB-01", "baseline_days": 5, "delta_days": 14}],
            prerequisites_preserved=True,
        )
    ]

    drift = evaluate_drift(jds, modules, diffs, promotion_bar_baseline=4.0)
    assert drift["jd_drift_detected"] is True
    assert drift["promotion_bar_shift_detected"] is True
    assert drift["slippage_drift_detected"] is True
    assert len(drift["alerts"]) == 3
    assert b"drift_alerts_total" in export_prometheus_metrics()


def test_fastapi_endpoints():
    client = TestClient(app)
    assert client.get("/health").status_code == 200

    run_resp = client.post("/run/pipeline", json={"mode": "batch"})
    assert run_resp.status_code == 200
    assert "EMP-1001" in run_resp.json()["passed_ids"]
    assert run_resp.json()["quarantined_count"] == 3

    feat_resp = client.get("/features/EMP-2042")
    assert feat_resp.status_code == 200
    assert feat_resp.json()["employee_id"] == "EMP-2042"

    plan_resp = client.get("/plans/EMP-3088")
    assert plan_resp.status_code == 200
    assert plan_resp.json()["employee_id"] == "EMP-3088"

    evt_resp = client.post("/events/schedule-disruption", json={"event_id": "EVT-CRUNCH-1001"})
    assert evt_resp.status_code == 200
    assert len(evt_resp.json()["timeline_diffs"]) == 1

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    assert "pipeline_runs_total" in metrics_resp.text
