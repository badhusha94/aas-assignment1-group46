"""FastAPI Serving Layer for the Enterprise L&D Competency & Progression Pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import GovernanceRole
from members.member5_orchestration_ui_drift.drift_monitor import export_prometheus_metrics
from members.member5_orchestration_ui_drift.orchestrator import (
    DEFAULT_OLTP_DB_PATH,
    DEFAULT_OPS_LOG_PATH,
    run_end_to_end_pipeline,
)
from members.member5_orchestration_ui_drift.version_registry import (
    get_active_plan,
    get_lineage_history,
    rollback_plan,
)

app = FastAPI(
    title="AIML ZG509 — Enterprise L&D Competency & Progression API",
    version="1.0.0",
)

_LAST_RUN: dict[str, Any] = {}


class PipelineRunRequest(BaseModel):
    mode: str = "batch"
    employee_id: str | None = None
    event_id: str | None = None


class DisruptionRequest(BaseModel):
    event_id: str = "EVT-CRUNCH-1001"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "ld-competency-pipeline"}


@app.post("/run/pipeline")
def run_pipeline(req: PipelineRunRequest) -> dict[str, Any]:
    global _LAST_RUN
    _LAST_RUN = run_end_to_end_pipeline(
        mode=req.mode,
        employee_id=req.employee_id,
        event_id=req.event_id,
    )
    return {
        "run_id": _LAST_RUN["run_id"],
        "mode": _LAST_RUN["mode"],
        "stages": _LAST_RUN["stages"],
        "passed_ids": _LAST_RUN["quality_gates"]["passed_ids"],
        "quarantined_count": len(_LAST_RUN["quality_gates"]["quarantined"]),
        "drift_alerts": _LAST_RUN["drift"]["alerts"],
    }


@app.get("/quality-gates")
def get_quality_gates() -> dict[str, Any]:
    if not _LAST_RUN:
        run_pipeline(PipelineRunRequest(mode="batch"))
    return _LAST_RUN["quality_gates"]


@app.get("/features/{employee_id}")
def get_features(employee_id: str) -> dict[str, Any]:
    if not _LAST_RUN:
        run_pipeline(PipelineRunRequest(mode="batch"))
    feat = _LAST_RUN["features"].get(employee_id)
    if not feat:
        raise HTTPException(status_code=404, detail=f"Features not found for {employee_id}")
    return feat


@app.get("/plans/{employee_id}")
def get_plan(employee_id: str, role: GovernanceRole = GovernanceRole.MANAGER) -> dict[str, Any]:
    plan = get_active_plan(employee_id, db_path=DEFAULT_OLTP_DB_PATH)
    if not plan:
        run_pipeline(PipelineRunRequest(mode="batch"))
        plan = get_active_plan(employee_id, db_path=DEFAULT_OLTP_DB_PATH)
    if not plan:
        raise HTTPException(status_code=404, detail=f"Plan not found for {employee_id}")
    payload = plan.model_dump(mode="json")
    if role == GovernanceRole.EMPLOYEE:
        payload["viewer_scope"] = "employee_self_view"
    elif role == GovernanceRole.SME_ASSESSOR:
        payload["viewer_scope"] = "sme_rubric_view"
    else:
        payload["viewer_scope"] = role.value
    return payload


@app.post("/events/schedule-disruption")
def trigger_disruption(req: DisruptionRequest) -> dict[str, Any]:
    global _LAST_RUN
    _LAST_RUN = run_end_to_end_pipeline(mode="event", event_id=req.event_id)
    return {
        "run_id": _LAST_RUN["run_id"],
        "event_id": req.event_id,
        "timeline_diffs": _LAST_RUN["timeline_diffs"],
        "drift": _LAST_RUN["drift"],
    }


@app.get("/ops/lineage")
def get_ops_lineage() -> dict[str, Any]:
    runs = []
    if DEFAULT_OPS_LOG_PATH.exists():
        runs = [
            json.loads(line)
            for line in DEFAULT_OPS_LOG_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    return {"lineage_snapshots": get_lineage_history(), "pipeline_runs": runs[-10:]}


@app.post("/ops/rollback/{employee_id}/{target_version}")
def rollback_employee_plan(employee_id: str, target_version: int) -> dict[str, Any]:
    try:
        restored = rollback_plan(employee_id, target_version, db_path=DEFAULT_OLTP_DB_PATH)
        return {"status": "rolled_back", "plan": restored.model_dump(mode="json")}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/metrics")
def prometheus_metrics() -> Response:
    return Response(content=export_prometheus_metrics(), media_type="text/plain; version=0.0.4")
