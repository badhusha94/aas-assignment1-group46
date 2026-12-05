"""End-to-End Case 2 Demo (EMP-2042 Priya Nair): Unified Feature Store, Guards & HITL."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from contracts.schemas import (
    EmployeeProfile,
    FeatureVector,
    GovernanceRole,
    LearningModule,
    LearningPlan,
    ModuleScheduleItem,
    ScheduleFeed,
    UnstructuredDoc,
)
from members.member2_promotion_feature_store.fairness_audit import (
    run_fairness_parity_check,
)
from members.member2_promotion_feature_store.feature_store import (
    DEFAULT_OFFLINE_PATH,
    DEFAULT_ONLINE_DB_PATH,
    materialize_offline_features,
    verify_offline_online_parity,
    write_online_features,
)
from members.member2_promotion_feature_store.feature_transforms import compute_features
from members.member2_promotion_feature_store.hitl_guard import validate_hitl_action

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_inputs(data_dir: Path) -> tuple[
    list[EmployeeProfile],
    dict[str, dict],
    dict[str, ScheduleFeed],
    list[LearningModule],
    list[UnstructuredDoc],
]:
    profiles_dir = data_dir / "profiles"
    profiles: list[EmployeeProfile] = []
    for fname in (
        "case1_newhire_onboarding.json",
        "case2_internal_promotion.json",
        "case3_workstack_poc_shift.json",
    ):
        raw = json.loads((profiles_dir / fname).read_text(encoding="utf-8"))
        profiles.append(EmployeeProfile(**raw))

    batch_raw = json.loads((profiles_dir / "batch_cohort.json").read_text(encoding="utf-8"))
    for rec in batch_raw["cohort_records"]:
        profiles.append(EmployeeProfile(**rec))

    jd_raw = json.loads(
        (data_dir / "catalogues" / "job_descriptions.json").read_text(encoding="utf-8")
    )
    jds_by_id = {jd["jd_id"]: jd for jd in jd_raw["job_descriptions"]}

    sched_raw = json.loads(
        (data_dir / "schedules" / "hrms_schedule_feeds.json").read_text(encoding="utf-8")
    )
    schedules_by_emp = {
        item["employee_id"]: ScheduleFeed(**item) for item in sched_raw["schedule_feeds"]
    }

    mod_raw = json.loads(
        (data_dir / "catalogues" / "learning_modules.json").read_text(encoding="utf-8")
    )
    modules = [LearningModule(**m) for m in mod_raw["learning_modules"]]

    note_path = data_dir / "adhoc_docs" / "promotion_360_meeting_note_emp2042.txt"
    note_text = note_path.read_text(encoding="utf-8")
    priya_doc = UnstructuredDoc(
        doc_id="DOC-2042-360",
        employee_id="EMP-2042",
        track="internal_promotion",
        doc_type="meeting_note",
        source_system="h1_2027_pre_arb_checkin",
        captured_at=datetime.fromisoformat("2026-11-24T09:25:00+05:30"),
        title="Promotion 360 & Mentor Calibration Meeting Note — EMP-2042",
        content=note_text,
        extracted_skills=[
            "system_architecture_tradeoffs",
            "multi_region_dr_finops",
            "llm_rag_governance",
            "executive_stakeholder_comms",
        ],
        reconciled_jd_id="JD-ARCH-L3",
    )

    return profiles, jds_by_id, schedules_by_emp, modules, [priya_doc]


def _build_case2_sample_plan(
    priya_vec: FeatureVector,
    modules: list[LearningModule],
) -> LearningPlan:
    missing_set = set(priya_vec.missing_skills)
    selected = [
        m
        for m in modules
        if priya_vec.track in m.track_tags and (set(m.skills_covered) & missing_set)
    ]

    cursor = priya_vec.as_of_timestamp.date() + timedelta(days=1)
    scheduled_items: list[ModuleScheduleItem] = []
    for idx, mod in enumerate(selected, start=1):
        days = max(1, int((mod.duration_hours / max(0.5, priya_vec.weekly_available_hours)) * 7))
        end_dt = cursor + timedelta(days=days)
        scheduled_items.append(
            ModuleScheduleItem(
                sequence_order=idx,
                module_id=mod.module_id,
                module_title=mod.title,
                duration_hours=mod.duration_hours,
                planned_start_date=cursor,
                planned_end_date=end_dt,
                evaluation_checkpoint_date=end_dt + timedelta(days=2),
                rubric=mod.rubric,
                hitl_signoff_status="PENDING_HUMAN_REVIEW",
            )
        )
        cursor = end_dt + timedelta(days=1)

    return LearningPlan(
        plan_id="PLAN-EMP-2042-V1",
        employee_id=priya_vec.employee_id,
        track=priya_vec.track,
        plan_version=1,
        generated_at=priya_vec.as_of_timestamp,
        weekly_bandwidth_hours=priya_vec.weekly_available_hours,
        hitl_approval_required=True,
        hitl_approved_by=None,
        rationale_summary=(
            "Target L3 Architect readiness plan bridging DR FinOps ADR, LLM/RAG "
            "governance, DPDP RBAC, and ARB executive storytelling."
        ),
        modules=scheduled_items,
    )


def run_case2_e2e_demo(
    data_dir: Path | None = None,
    offline_path: Path | None = None,
    online_db_path: Path | None = None,
) -> dict:
    """Execute Case 2 promotion feature pipeline, parity checks, fairness audit, and HITL guard."""
    target_data_dir = data_dir if data_dir is not None else REPO_ROOT / "data"
    target_offline = offline_path if offline_path is not None else DEFAULT_OFFLINE_PATH
    target_online = online_db_path if online_db_path is not None else DEFAULT_ONLINE_DB_PATH

    profiles, jds_by_id, schedules_by_emp, modules, reconciled_docs = _load_inputs(
        target_data_dir
    )

    vectors: list[FeatureVector] = [
        compute_features(
            profile=p,
            target_jd=jds_by_id[p.target_jd_id],
            schedule=schedules_by_emp[p.employee_id],
            reconciled_docs=reconciled_docs,
        )
        for p in profiles
    ]
    vectors_by_emp = {v.employee_id: v for v in vectors}

    parquet_path = materialize_offline_features(vectors, output_path=target_offline)
    write_online_features(vectors, db_path=target_online)

    parity_results = {
        emp_id: verify_offline_online_parity(
            emp_id,
            offline_path=parquet_path,
            online_db_path=target_online,
        )
        for emp_id in ("EMP-1001", "EMP-2042", "EMP-3088")
    }

    fairness_report = run_fairness_parity_check(vectors, schedules_by_emp)

    priya_vec = vectors_by_emp["EMP-2042"]
    priya_plan = _build_case2_sample_plan(priya_vec, modules)

    auto_blocked = False
    auto_error = ""
    try:
        validate_hitl_action(priya_plan, "AUTO_APPROVE_PROMOTION", None)
    except PermissionError as exc:
        auto_blocked = True
        auto_error = str(exc)

    manager_allowed = validate_hitl_action(
        priya_plan, "APPROVE_UPSKILLING_PLAN", GovernanceRole.MANAGER
    )

    leakage_stripped = {
        v.employee_id: v.excluded_future_outcome_fields
        for v in vectors
        if v.excluded_future_outcome_fields
    }

    return {
        "case2_employee": "EMP-2042 (Priya Nair)",
        "transition": "JD-DE-L2 -> JD-ARCH-L3",
        "priya_features": priya_vec.model_dump(mode="json"),
        "offline_parquet_path": str(parquet_path),
        "online_db_path": str(target_online),
        "parity_results": parity_results,
        "leakage_stripped": leakage_stripped,
        "fairness_report": fairness_report,
        "hitl_check": {
            "auto_approve_blocked": auto_blocked,
            "error_message": auto_error,
            "manager_review_allowed": manager_allowed,
            "plan_id": priya_plan.plan_id,
            "module_ids": [m.module_id for m in priya_plan.modules],
        },
    }


if __name__ == "__main__":
    summary = run_case2_e2e_demo()
    print(json.dumps(summary, indent=2))
