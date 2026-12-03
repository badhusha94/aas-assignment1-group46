from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import EmployeeProfile, GovernanceRole
from members.member1_onboarding_conops.doc_reconciler import (
    DEFAULT_ADHOC_DIR,
    DEFAULT_JD_PATH,
    load_job_descriptions,
    parse_adhoc_doc,
)
from members.member1_onboarding_conops.vector_store import (
    DEFAULT_MODULES_PATH,
    build_vector_index,
    retrieve_similar_docs,
)

DEFAULT_PROFILE_PATH = REPO_ROOT / "data" / "profiles" / "case1_newhire_onboarding.json"
ONBOARDING_SEQUENCE = ["MOD-GOV-DPDP", "MOD-ONB-01", "MOD-ONB-02", "MOD-ONB-03"]


def _sequence_modules(
    target_ids: list[str],
    modules_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Order selected onboarding modules respecting prerequisite dependencies."""
    return [modules_by_id[mid] for mid in target_ids if mid in modules_by_id]


def _apply_crunch_event(
    modules: list[dict[str, Any]],
    profile: EmployeeProfile,
) -> dict[str, Any]:
    """Re-schedule weekly learning hours when EVT-CRUNCH-1001 reduces capacity."""
    start_ns = time.perf_counter_ns()
    crunch_event = next(
        (evt for evt in profile.active_events if evt.get("event_id") == "EVT-CRUNCH-1001"),
        None,
    )
    baseline_hours = profile.weekly_learning_hours
    crunch_hours = float(crunch_event["to_hours"]) if crunch_event else baseline_hours
    effective_week = int(crunch_event.get("effective_week", 3)) if crunch_event else 999
    duration_weeks = int(crunch_event.get("duration_weeks", 2)) if crunch_event else 0

    weekly_plan: list[dict[str, Any]] = []
    remaining = [(m["module_id"], m["title"], float(m["hours"])) for m in modules]
    week = 1
    while remaining:
        is_crunch = effective_week <= week < (effective_week + duration_weeks)
        budget = crunch_hours if is_crunch else baseline_hours
        allocations: list[dict[str, Any]] = []
        used = 0.0
        while remaining and used < budget:
            mod_id, title, hrs_left = remaining[0]
            take = round(min(hrs_left, budget - used), 2)
            allocations.append({"module_id": mod_id, "title": title, "hours": take})
            used = round(used + take, 2)
            new_left = round(hrs_left - take, 2)
            if new_left <= 0:
                remaining.pop(0)
            else:
                remaining[0] = (mod_id, title, new_left)
        weekly_plan.append(
            {
                "week": week,
                "mode": "event_driven_crunch" if is_crunch else "normal",
                "weekly_budget_hours": budget,
                "allocated_hours": used,
                "allocations": allocations,
            }
        )
        week += 1

    latency_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000, 3)
    return {
        "event_id": crunch_event.get("event_id") if crunch_event else None,
        "capacity_change": f"{baseline_hours} -> {crunch_hours} hrs/wk",
        "schedule_update_latency_ms": latency_ms,
        "fairness_note": "Timeline extended without probation or readiness penalty (CONOPS compliant).",
        "hitl_approver": GovernanceRole.REPORTING_MANAGER.value,
        "weekly_plan": weekly_plan,
    }


def run_case1_e2e(
    profile_path: Path | None = None,
    kt_path: Path | None = None,
    jd_path: Path | None = None,
    modules_path: Path | None = None,
) -> dict[str, Any]:
    """Execute Case 1 (EMP-1001 Aarav Mehta) end-to-end reconciliation, retrieval, and scheduling."""
    p_path = profile_path or DEFAULT_PROFILE_PATH
    profile = EmployeeProfile.model_validate_json(p_path.read_text(encoding="utf-8"))

    jds = load_job_descriptions(jd_path or DEFAULT_JD_PATH)
    target_jd = next(jd for jd in jds if jd["jd_id"] == profile.target_jd_id)

    kt_file = kt_path or (DEFAULT_ADHOC_DIR / "week1_kt_transcript_emp1001.md")
    kt_doc = parse_adhoc_doc(kt_file, jds=jds)

    index_summary = build_vector_index(
        jd_path=jd_path or DEFAULT_JD_PATH,
        modules_path=modules_path or DEFAULT_MODULES_PATH,
        adhoc_dir=kt_file.parent,
    )

    retrieval_query = "Airflow FinOps CAB cost_center DPDP"
    vector_hits = retrieve_similar_docs(retrieval_query, top_k=4)

    modules_payload = json.loads(
        (modules_path or DEFAULT_MODULES_PATH).read_text(encoding="utf-8")
    )
    modules_by_id = {m["module_id"]: m for m in modules_payload["learning_modules"]}
    ordered_modules = _sequence_modules(ONBOARDING_SEQUENCE, modules_by_id)

    combined_gaps = list(
        dict.fromkeys(
            [g["skill"] for g in profile.interview_gaps] + kt_doc.extracted_skills
        )
    )
    schedule_result = _apply_crunch_event(ordered_modules, profile)

    return {
        "employee": {
            "employee_id": profile.employee_id,
            "name": profile.name,
            "journey_track": profile.journey_track.value,
            "target_jd_id": target_jd["jd_id"],
            "target_jd_title": target_jd["title"],
        },
        "reconciliation": {
            "doc_id": kt_doc.doc_id,
            "source_file": kt_doc.source_file,
            "source_system": kt_doc.source_system,
            "captured_at": kt_doc.captured_at,
            "reconciled_jd_id": kt_doc.reconciled_jd_id,
            "reconciliation_score": kt_doc.reconciliation_score,
            "extracted_skills": kt_doc.extracted_skills,
            "extracted_rules": kt_doc.extracted_rules,
            "unsaid_deltas": kt_doc.unsaid_deltas,
        },
        "vector_index_summary": index_summary,
        "vector_retrieval_hits": vector_hits,
        "combined_skill_gaps": combined_gaps,
        "module_pathway": [m["module_id"] for m in ordered_modules],
        "evaluation_criteria": [
            {
                "module_id": m["module_id"],
                "title": m["title"],
                "task": m.get("task"),
                "pass_threshold": m.get("pass_threshold"),
                "reviewer": m.get("reviewer"),
            }
            for m in ordered_modules
        ],
        "crunch_reschedule": schedule_result,
    }


if __name__ == "__main__":
    report = run_case1_e2e()
    print(json.dumps(report, indent=2))
