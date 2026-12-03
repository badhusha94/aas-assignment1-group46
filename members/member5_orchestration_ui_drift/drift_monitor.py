"""Drift Monitor and Prometheus Observability Metrics (CS3 Fig. M2-20)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import LearningModule, TimelineDiff

METRICS_REGISTRY = CollectorRegistry()

PIPELINE_RUNS_TOTAL = Counter(
    "pipeline_runs_total",
    "Total end-to-end L&D pipeline executions",
    ["mode", "status"],
    registry=METRICS_REGISTRY,
)
QUALITY_GATE_QUARANTINED_TOTAL = Counter(
    "quality_gate_quarantined_total",
    "Total records quarantined by automated quality gates",
    registry=METRICS_REGISTRY,
)
SCHEDULE_RECALC_LATENCY_SECONDS = Histogram(
    "schedule_recalc_latency_seconds",
    "Latency of event-driven schedule recalculation in seconds",
    registry=METRICS_REGISTRY,
)
DRIFT_ALERTS_TOTAL = Counter(
    "drift_alerts_total",
    "Total drift alerts triggered across JD, promotion bar, and schedule slippage",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)


def evaluate_drift(
    jds: list[dict[str, Any]],
    modules: list[LearningModule],
    diffs: list[TimelineDiff],
    promotion_bar_baseline: float = 4.0,
) -> dict[str, Any]:
    """Evaluate JD skill drift, promotion bar shift, and >30% schedule slippage drift."""
    covered_skills = {skill for m in modules for skill in m.skills_covered}
    active_jds = [jd for jd in jds if jd.get("status", "ACTIVE") == "ACTIVE"]

    uncovered_jd_skills: list[dict[str, str]] = []
    for jd in active_jds:
        for skill in jd.get("required_skills", {}).keys():
            if skill not in covered_skills:
                uncovered_jd_skills.append({"jd_id": jd["jd_id"], "missing_catalogue_skill": skill})

    jd_drift_detected = len(uncovered_jd_skills) > 0

    promo_jds = [jd for jd in active_jds if jd.get("jd_id") == "JD-ARCH-L3"]
    promo_mean = 0.0
    if promo_jds:
        req_vals = list(promo_jds[0].get("required_skills", {}).values())
        promo_mean = round(sum(req_vals) / max(len(req_vals), 1), 4)
    promotion_bar_shift_detected = promo_mean > (promotion_bar_baseline + 0.25)

    slippage_cases: list[dict[str, Any]] = []
    for diff in diffs:
        for shift in diff.module_shifts:
            baseline_days = max(1, int(shift.get("baseline_days", 7)))
            delta_days = int(shift.get("delta_days", 0))
            ratio = round(delta_days / baseline_days, 4)
            if ratio > 0.30:
                slippage_cases.append(
                    {
                        "employee_id": diff.employee_id,
                        "event_id": diff.event_id,
                        "module_id": shift.get("module_id"),
                        "slippage_ratio": ratio,
                    }
                )
    slippage_drift_detected = len(slippage_cases) > 0

    alerts: list[dict[str, Any]] = []
    if jd_drift_detected:
        DRIFT_ALERTS_TOTAL.labels(drift_type="jd_skill_drift").inc()
        alerts.append(
            {
                "drift_type": "jd_skill_drift",
                "severity": "HIGH",
                "details": uncovered_jd_skills,
                "recommended_action": "Author new L&D learning modules and SME rubrics for uncovered JD skills.",
            }
        )
    if promotion_bar_shift_detected:
        DRIFT_ALERTS_TOTAL.labels(drift_type="promotion_bar_shift").inc()
        alerts.append(
            {
                "drift_type": "promotion_bar_shift",
                "severity": "MEDIUM",
                "details": {"jd_id": "JD-ARCH-L3", "current_mean": promo_mean, "baseline": promotion_bar_baseline},
                "recommended_action": "Recalibrate Feature Store promotion readiness thresholds and ARB rubrics.",
            }
        )
    if slippage_drift_detected:
        DRIFT_ALERTS_TOTAL.labels(drift_type="schedule_slippage_drift").inc()
        alerts.append(
            {
                "drift_type": "schedule_slippage_drift",
                "severity": "HIGH",
                "details": slippage_cases,
                "recommended_action": "Trigger sprint capacity re-baselining or split high-load modules into micro-units.",
            }
        )

    return {
        "jd_drift_detected": jd_drift_detected,
        "promotion_bar_shift_detected": promotion_bar_shift_detected,
        "slippage_drift_detected": slippage_drift_detected,
        "uncovered_jd_skills": uncovered_jd_skills,
        "promotion_bar_mean": promo_mean,
        "slippage_cases": slippage_cases,
        "alerts": alerts,
    }


def export_prometheus_metrics() -> bytes:
    """Render Prometheus text exposition payload."""
    return generate_latest(METRICS_REGISTRY)
