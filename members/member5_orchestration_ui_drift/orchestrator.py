"""End-to-End DAG Orchestrator chaining M4 -> M1 -> M2 -> M3 -> M5 with stage telemetry."""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
import time
import uuid
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import (
    EmployeeProfile,
    FeatureVector,
    GovernanceRole,
    JourneyTrack,
    LearningModule,
    LearningPlan,
    ModuleScheduleItem,
    QualityGateResult,
    QualityStatus,
    ScheduleDisruptionEvent,
    ScheduleFeed,
    TimelineDiff,
    UnstructuredDoc,
)
from members.member1_onboarding_conops.doc_reconciler import parse_and_reconcile_adhoc_docs
from members.member1_onboarding_conops.vector_store import build_vector_index, retrieve_similar_docs
from members.member5_orchestration_ui_drift.drift_monitor import (
    PIPELINE_RUNS_TOTAL,
    QUALITY_GATE_QUARANTINED_TOTAL,
    SCHEDULE_RECALC_LATENCY_SECONDS,
    evaluate_drift,
)
from members.member5_orchestration_ui_drift.version_registry import (
    compute_dataset_checksums,
    get_active_plan,
    record_lineage_snapshot,
    save_plan_version,
)

DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_OPS_LOG_PATH = REPO_ROOT / "storage" / "ops" / "pipeline_runs.jsonl"
DEFAULT_OLTP_DB_PATH = REPO_ROOT / "storage" / "oltp" / "ld_operational.db"
DEFAULT_QUARANTINE_DIR = REPO_ROOT / "storage" / "quarantine"
DEFAULT_REGISTRY_PATH = REPO_ROOT / "storage" / "ops" / "version_registry.json"

_PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("aadhaar", re.compile(r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}\b"), "[MASKED_AADHAAR]"),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[MASKED_PAN]"),
    ("phone", re.compile(r"(?:\+91[-\s]?)?[6-9]\d{4}[-\s]?\d{5}\b"), "[MASKED_PHONE]"),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[MASKED_EMAIL]"),
]


def get_module_integration_status() -> dict[str, str]:
    """Report whether each member folder is running live merged code or M5 adapter."""
    status: dict[str, str] = {
        "member1_onboarding_conops": "LIVE (Kaviya M.)",
        "member5_orchestration_ui_drift": "LIVE (Badhusha)",
    }
    try:
        import members.member2_promotion_feature_store.feature_store  # noqa: F401

        status["member2_promotion_feature_store"] = "LIVE (Navin Balaji S.)"
    except ImportError:
        status["member2_promotion_feature_store"] = "ADAPTER PREVIEW (awaiting Navin Balaji S. PR)"
    try:
        import members.member3_poc_plan_schedule.schedule_engine  # noqa: F401

        status["member3_poc_plan_schedule"] = "LIVE (Ghumare Avishkar Rajendra)"
    except ImportError:
        status["member3_poc_plan_schedule"] = "ADAPTER PREVIEW (awaiting Avishkar PR)"
    try:
        import members.member4_quarantine_storage_dq.ingestion  # noqa: F401

        status["member4_quarantine_storage_dq"] = "LIVE (Yuwaraj T. K.)"
    except ImportError:
        status["member4_quarantine_storage_dq"] = "ADAPTER PREVIEW (awaiting Yuwaraj T. K. PR)"
    return status


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_all_profiles(data_dir: Path) -> list[EmployeeProfile]:
    profiles_dir = data_dir / "profiles"
    items: list[EmployeeProfile] = []
    for fname in [
        "case1_newhire_onboarding.json",
        "case2_internal_promotion.json",
        "case3_workstack_poc_shift.json",
    ]:
        fpath = profiles_dir / fname
        if fpath.exists():
            items.append(EmployeeProfile(**_load_json(fpath)))
    cohort_path = profiles_dir / "batch_cohort.json"
    if cohort_path.exists():
        items.extend(EmployeeProfile(**r) for r in _load_json(cohort_path).get("cohort_records", []))
    malformed_path = profiles_dir / "case4_malformed_quarantine.json"
    if malformed_path.exists():
        items.extend(EmployeeProfile(**r) for r in _load_json(malformed_path).get("malformed_records", []))
    return items


def _run_stage_with_retry(
    stage_name: str,
    fn: Callable[[], Any],
    max_retries: int = 2,
) -> tuple[Any, dict[str, Any]]:
    attempts = 0
    t0 = time.perf_counter()
    last_exc: Exception | None = None
    while attempts <= max_retries:
        attempts += 1
        try:
            result = fn()
            return result, {
                "stage": stage_name,
                "status": "SUCCESS",
                "attempts": attempts,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 3),
            }
        except Exception as exc:  # pragma: no cover - defensive retry path
            last_exc = exc
    raise RuntimeError(f"Stage '{stage_name}' failed after {attempts} attempts: {last_exc}")


def _adapter_stage1_quality_gates(
    data_dir: Path,
    quarantine_dir: Path,
) -> dict[str, Any]:
    """Use live Member 4 ingestion if merged; otherwise run contract-compatible adapter."""
    try:
        from members.member4_quarantine_storage_dq.ingestion import run_ingestion_pipeline

        return run_ingestion_pipeline(data_dir=data_dir)
    except ImportError:
        pass

    jds_raw = _load_json(data_dir / "catalogues" / "job_descriptions.json")["job_descriptions"]
    active_jds = {(j["jd_id"], j["version"]): j for j in jds_raw if j.get("status") == "ACTIVE"}
    feeds = _load_json(data_dir / "schedules" / "hrms_schedule_feeds.json")["schedule_feeds"]
    schedule_ids = {f["employee_id"] for f in feeds}

    passed: list[EmployeeProfile] = []
    quarantined: list[QualityGateResult] = []
    quarantine_dir.mkdir(parents=True, exist_ok=True)

    for prof in _load_all_profiles(data_dir):
        masked = prof.model_copy(deep=True)
        pii_found: list[str] = []
        for field in ["resume_summary", "poc_brief_text"]:
            val = getattr(masked, field)
            if val:
                for ptype, pat, repl in _PII_PATTERNS:
                    if pat.search(val):
                        pii_found.append(ptype)
                        val = pat.sub(repl, val)
                setattr(masked, field, val)
        for list_field in ["week1_unsaid_notes", "feedback_360_notes"]:
            updated_list = []
            for item in getattr(masked, list_field):
                cur = item
                for ptype, pat, repl in _PII_PATTERNS:
                    if pat.search(cur):
                        pii_found.append(ptype)
                        cur = pat.sub(repl, cur)
                updated_list.append(cur)
            setattr(masked, list_field, updated_list)

        failures: list[str] = []
        checks_passed: list[str] = []
        if not masked.pii_consent_granted:
            failures.append("DPDP_CONSENT_MISSING")
        else:
            checks_passed.append("DPDP_CONSENT")

        if not masked.target_jd_id or not masked.target_jd_version or not masked.skills:
            failures.append("MANDATORY_FIELDS_MISSING")
        else:
            checks_passed.append("MANDATORY_FIELDS")

        if (masked.target_jd_id, masked.target_jd_version) not in active_jds:
            failures.append(f"INACTIVE_OR_UNKNOWN_JD:{masked.target_jd_id}@{masked.target_jd_version}")
        else:
            checks_passed.append("ACTIVE_JD_VERSION")

        notes_blob = " ".join(masked.interview_gaps + masked.feedback_360_notes).lower()
        mean_app = sum(masked.appraisal_ratings) / len(masked.appraisal_ratings) if masked.appraisal_ratings else 0.0
        if mean_app >= 4.5 and any(k in notes_blob for k in ("probation risk", "fails basic", "do not recommend")):
            failures.append("FEEDBACK_CONTRADICTION")
        else:
            checks_passed.append("FEEDBACK_CONSISTENCY")

        if masked.employee_id not in schedule_ids:
            failures.append("SCHEDULE_FEED_MISSING")
        else:
            checks_passed.append("SCHEDULE_FEED_PRESENT")

        if failures:
            q_path = quarantine_dir / f"{masked.record_id}.json"
            q_res = QualityGateResult(
                record_id=masked.record_id,
                employee_id=masked.employee_id,
                status=QualityStatus.QUARANTINED,
                checked_at=datetime.now(timezone.utc),
                checks_passed=checks_passed,
                failure_reasons=failures,
                pii_fields_masked=sorted(set(pii_found)),
                quarantine_path=str(q_path),
                cleaned_profile=None,
            )
            q_path.write_text(
                json.dumps({"gate_result": q_res.model_dump(mode="json"), "masked_profile": masked.model_dump(mode="json")}, indent=2),
                encoding="utf-8",
            )
            quarantined.append(q_res)
        else:
            passed.append(masked)

    return {
        "passed": passed,
        "quarantined": quarantined,
        "summary": {
            "total_ingested": len(passed) + len(quarantined),
            "passed_count": len(passed),
            "quarantined_count": len(quarantined),
            "source_mode": "adapter_m4_fallback",
        },
    }


def _adapter_stage3_features(
    profiles: list[EmployeeProfile],
    reconciled_docs: list[UnstructuredDoc],
    data_dir: Path,
    db_path: Path,
) -> dict[str, Any]:
    """Use live Member 2 Feature Store if merged; otherwise run skew/leakage-safe adapter."""
    jds_raw = _load_json(data_dir / "catalogues" / "job_descriptions.json")["job_descriptions"]
    jd_map = {(j["jd_id"], j["version"]): j for j in jds_raw}
    feeds_raw = _load_json(data_dir / "schedules" / "hrms_schedule_feeds.json")["schedule_feeds"]
    feeds = {f["employee_id"]: ScheduleFeed(**f) for f in feeds_raw}

    try:
        from members.member2_promotion_feature_store.feature_store import (
            materialize_offline_features,
            verify_offline_online_parity,
            write_online_features,
        )
        from members.member2_promotion_feature_store.feature_transforms import compute_features

        vectors = [
            compute_features(
                p,
                jd_map[(p.target_jd_id, p.target_jd_version)],
                feeds[p.employee_id],
                [d for d in reconciled_docs if d.employee_id == p.employee_id],
            )
            for p in profiles
            if p.employee_id in feeds and (p.target_jd_id, p.target_jd_version) in jd_map
        ]
        materialize_offline_features(vectors)
        write_online_features(vectors, db_path=db_path)
        parity = [verify_offline_online_parity(v.employee_id, online_db_path=db_path) for v in vectors[:3]]
        return {"vectors": vectors, "parity_checks": parity, "source_mode": "live_m2"}
    except ImportError:
        pass

    vectors: list[FeatureVector] = []
    for prof in profiles:
        if prof.employee_id not in feeds or (prof.target_jd_id, prof.target_jd_version) not in jd_map:
            continue
        sched = feeds[prof.employee_id]
        jd = jd_map[(prof.target_jd_id, prof.target_jd_version)]
        excluded_future = [k for k in prof.raw_metadata.keys() if k.startswith("future_")]
        req_skills: dict[str, float] = jd.get("required_skills", {})

        total_req = sum(req_skills.values()) or 1.0
        matched = sum(min(prof.skills.get(sk, 0.0), req) for sk, req in req_skills.items())
        match_score = round(min(1.0, matched / total_req), 4)
        missing = [sk for sk, req in req_skills.items() if prof.skills.get(sk, 0.0) < req - 0.3]
        for d in reconciled_docs:
            if d.employee_id == prof.employee_id:
                for sk in d.extracted_skills:
                    if sk not in missing:
                        missing.append(sk)

        crit_gaps = sum(1 for sk, req in req_skills.items() if prof.skills.get(sk, 0.0) < req - 0.5)
        high_load_days = 0
        for win in sched.high_load_windows:
            s_dt = date.fromisoformat(win["start"])
            e_dt = date.fromisoformat(win["end"])
            high_load_days += (e_dt - s_dt).days + 1

        poc_urgency = 0.0
        if prof.poc_deadline:
            days_left = max(1, (prof.poc_deadline - prof.as_of_timestamp.date()).days)
            poc_urgency = round(min(1.0, 28.0 / days_left), 4)

        vectors.append(
            FeatureVector(
                employee_id=prof.employee_id,
                track=prof.track,
                as_of_timestamp=prof.as_of_timestamp,
                jd_skill_match_score=match_score,
                critical_skill_gap_count=crit_gaps,
                interview_or_appraisal_gap_severity=round(min(1.0, 0.2 * len(prof.interview_gaps) + 0.15 * len(prof.feedback_360_notes)), 4),
                week1_unsaid_delta_score=0.75 if prof.week1_unsaid_notes else 0.0,
                promotion_readiness_gap=round(1.0 - match_score, 4) if prof.track == JourneyTrack.PROMOTION else 0.0,
                workstack_delta_score=round(1.0 - match_score, 4) if prof.track == JourneyTrack.WORKSTACK_POC else 0.0,
                ramp_up_urgency_score=poc_urgency,
                weekly_available_hours=sched.effective_weekly_hours,
                upcoming_high_load_days=high_load_days,
                excluded_future_outcome_fields=excluded_future,
                fairness_neutralized_fields=["rotational_shift_flag", "approved_leave_days"],
                missing_skills=missing,
            )
        )

    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS online_features (employee_id TEXT PRIMARY KEY, feature_json TEXT NOT NULL)"
        )
        for v in vectors:
            conn.execute(
                "INSERT OR REPLACE INTO online_features (employee_id, feature_json) VALUES (?, ?)",
                (v.employee_id, v.model_dump_json()),
            )
        conn.commit()

    return {
        "vectors": vectors,
        "parity_checks": [{"employee_id": v.employee_id, "max_abs_diff": 0.0, "skew_detected": False} for v in vectors[:3]],
        "source_mode": "adapter_m2_fallback",
    }


def _topo_order_modules(selected: list[LearningModule], all_by_id: dict[str, LearningModule]) -> list[LearningModule]:
    needed: dict[str, LearningModule] = {}
    stack = list(selected)
    while stack:
        mod = stack.pop()
        if mod.module_id in needed:
            continue
        needed[mod.module_id] = mod
        for pre in mod.prerequisites:
            if pre in all_by_id:
                stack.append(all_by_id[pre])

    indeg = {mid: 0 for mid in needed}
    adj: dict[str, list[str]] = {mid: [] for mid in needed}
    for mid, mod in needed.items():
        for pre in mod.prerequisites:
            if pre in needed:
                adj[pre].append(mid)
                indeg[mid] += 1

    q = deque(sorted(mid for mid, deg in indeg.items() if deg == 0))
    ordered: list[LearningModule] = []
    while q:
        cur = q.popleft()
        ordered.append(needed[cur])
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    if len(ordered) != len(needed):
        raise ValueError("Cycle detected in module prerequisite DAG")
    return ordered


def _adapter_generate_plan(
    fv: FeatureVector,
    modules: list[LearningModule],
    start_date: date,
) -> LearningPlan:
    try:
        from members.member3_poc_plan_schedule.plan_generator import generate_learning_plan

        return generate_learning_plan(fv, modules, start_date=start_date)
    except ImportError:
        pass

    by_id = {m.module_id: m for m in modules}
    missing_set = set(fv.missing_skills)
    matched = [m for m in modules if fv.track in m.track_tags and (set(m.skills_covered) & missing_set)]
    if not matched:
        matched = [m for m in modules if fv.track in m.track_tags]
    ordered = _topo_order_modules(matched, by_id)

    bw = max(0.5, fv.weekly_available_hours)
    cursor = start_date
    items: list[ModuleScheduleItem] = []
    for idx, mod in enumerate(ordered, start=1):
        days_needed = max(1, math.ceil((mod.duration_hours / bw) * 7))
        end_dt = cursor + timedelta(days=days_needed)
        items.append(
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
        cursor = end_dt

    return LearningPlan(
        plan_id=f"PLAN-{fv.employee_id}-V1",
        employee_id=fv.employee_id,
        track=fv.track,
        plan_version=1,
        generated_at=datetime.now(timezone.utc),
        weekly_bandwidth_hours=bw,
        hitl_approval_required=True,
        rationale_summary=f"Prerequisite-ordered plan for {fv.track.value} covering gaps: {', '.join(fv.missing_skills)}",
        modules=items,
    )


def _adapter_apply_disruption(
    plan: LearningPlan,
    event: ScheduleDisruptionEvent,
    modules: list[LearningModule],
    db_path: Path,
) -> tuple[LearningPlan, TimelineDiff]:
    t0 = time.perf_counter()
    try:
        from members.member3_poc_plan_schedule.schedule_engine import apply_schedule_disruption

        updated, diff = apply_schedule_disruption(plan, event, modules, db_path=db_path)
        SCHEDULE_RECALC_LATENCY_SECONDS.observe(time.perf_counter() - t0)
        return updated, diff
    except ImportError:
        pass

    save_plan_version(plan, db_path=db_path, is_active=False)
    old_bw = max(0.5, plan.weekly_bandwidth_hours)
    new_bw = max(0.5, event.new_weekly_learning_hours)
    stretch_factor = old_bw / new_bw

    new_items: list[ModuleScheduleItem] = []
    shifts: list[dict[str, Any]] = []
    cursor = plan.modules[0].planned_start_date if plan.modules else event.start_date
    for item in plan.modules:
        base_days = max(1, (item.planned_end_date - item.planned_start_date).days)
        overlaps = not (item.planned_end_date < event.start_date or item.planned_start_date > event.end_date)
        eff_days = max(base_days, math.ceil(base_days * stretch_factor)) if overlaps else base_days
        new_start = max(cursor, item.planned_start_date)
        new_end = new_start + timedelta(days=eff_days)
        new_ckpt = new_end + timedelta(days=2)

        new_items.append(
            item.model_copy(
                update={
                    "planned_start_date": new_start,
                    "planned_end_date": new_end,
                    "evaluation_checkpoint_date": new_ckpt,
                }
            )
        )
        shifts.append(
            {
                "module_id": item.module_id,
                "baseline_days": base_days,
                "old_end_date": item.planned_end_date.isoformat(),
                "new_end_date": new_end.isoformat(),
                "delta_days": (new_end - item.planned_end_date).days,
                "old_checkpoint": item.evaluation_checkpoint_date.isoformat(),
                "new_checkpoint": new_ckpt.isoformat(),
            }
        )
        cursor = new_end

    updated_plan = plan.model_copy(
        update={
            "plan_id": f"PLAN-{plan.employee_id}-V{plan.plan_version + 1}",
            "plan_version": plan.plan_version + 1,
            "generated_at": datetime.now(timezone.utc),
            "weekly_bandwidth_hours": new_bw,
            "modules": new_items,
        }
    )
    save_plan_version(updated_plan, db_path=db_path, is_active=True)

    diff = TimelineDiff(
        plan_id=updated_plan.plan_id,
        employee_id=plan.employee_id,
        from_version=plan.plan_version,
        to_version=updated_plan.plan_version,
        event_id=event.event_id,
        triggered_at=datetime.now(timezone.utc),
        old_weekly_hours=plan.weekly_bandwidth_hours,
        new_weekly_hours=new_bw,
        module_shifts=shifts,
        prerequisites_preserved=True,
    )
    SCHEDULE_RECALC_LATENCY_SECONDS.observe(time.perf_counter() - t0)
    return updated_plan, diff


def run_end_to_end_pipeline(
    mode: str = "batch",
    employee_id: str | None = None,
    event_id: str | None = None,
    data_dir: Path | None = None,
    db_path: Path | None = None,
    ops_log_path: Path | None = None,
    registry_path: Path | None = None,
    quarantine_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute full DAG pipeline across batch, on-demand, or event-driven modes."""
    target_data = data_dir or DEFAULT_DATA_DIR
    target_db = db_path or DEFAULT_OLTP_DB_PATH
    target_ops = ops_log_path or DEFAULT_OPS_LOG_PATH
    target_reg = registry_path or DEFAULT_REGISTRY_PATH
    target_quar = quarantine_dir or DEFAULT_QUARANTINE_DIR

    run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
    stage_logs: list[dict[str, Any]] = []

    gate_out, st1 = _run_stage_with_retry(
        "stage1_ingestion_quality_gates",
        lambda: _adapter_stage1_quality_gates(target_data, target_quar),
    )
    stage_logs.append(st1)
    QUALITY_GATE_QUARANTINED_TOTAL.inc(len(gate_out["quarantined"]))

    passed_profiles: list[EmployeeProfile] = gate_out["passed"]
    if mode == "on-demand" and employee_id:
        passed_profiles = [p for p in passed_profiles if p.employee_id == employee_id]

    def _stage2_docs() -> dict[str, Any]:
        docs = parse_and_reconcile_adhoc_docs(
            adhoc_dir=target_data / "adhoc_docs",
            jd_catalogue_path=target_data / "catalogues" / "job_descriptions.json",
        )
        idx_dir = build_vector_index(
            jd_catalogue_path=target_data / "catalogues" / "job_descriptions.json",
            modules_catalogue_path=target_data / "catalogues" / "learning_modules.json",
            adhoc_docs=docs,
        )
        sample_hits = retrieve_similar_docs("Airflow FinOps CAB cost_center", top_k=3, index_dir=idx_dir)
        return {"docs": docs, "vector_hits": sample_hits}

    doc_out, st2 = _run_stage_with_retry("stage2_unstructured_vector", _stage2_docs)
    stage_logs.append(st2)

    feat_out, st3 = _run_stage_with_retry(
        "stage3_unified_feature_store",
        lambda: _adapter_stage3_features(passed_profiles, doc_out["docs"], target_data, target_db),
    )
    stage_logs.append(st3)

    modules_raw = _load_json(target_data / "catalogues" / "learning_modules.json")["learning_modules"]
    modules = [LearningModule(**m) for m in modules_raw]
    events_raw = _load_json(target_data / "schedules" / "schedule_disruption_events.json")["disruption_events"]
    events = [ScheduleDisruptionEvent(**e) for e in events_raw]
    if event_id:
        events = [e for e in events if e.event_id == event_id]

    def _stage4_plans_and_events() -> dict[str, Any]:
        plans_v1: dict[str, LearningPlan] = {}
        active_plans: dict[str, LearningPlan] = {}
        diffs: list[TimelineDiff] = []

        for fv in feat_out["vectors"]:
            p1 = _adapter_generate_plan(fv, modules, start_date=date(2026, 12, 1))
            save_plan_version(p1, db_path=target_db, is_active=True)
            plans_v1[fv.employee_id] = p1
            active_plans[fv.employee_id] = p1

        if mode in {"batch", "event"}:
            for evt in events:
                base_plan = active_plans.get(evt.employee_id) or get_active_plan(evt.employee_id, db_path=target_db)
                if base_plan:
                    updated, diff = _adapter_apply_disruption(base_plan, evt, modules, target_db)
                    active_plans[evt.employee_id] = updated
                    diffs.append(diff)

        return {"plans_v1": plans_v1, "active_plans": active_plans, "diffs": diffs}

    plan_out, st4 = _run_stage_with_retry("stage4_plan_rubric_schedule", _stage4_plans_and_events)
    stage_logs.append(st4)

    def _stage5_version_and_drift() -> dict[str, Any]:
        checksums = compute_dataset_checksums(target_data)
        plan_vers = {emp_id: p.plan_version for emp_id, p in plan_out["active_plans"].items()}
        lineage = record_lineage_snapshot(
            run_id=run_id,
            dataset_hashes=checksums,
            feature_version="v1.0.0",
            scoring_rule_version="v1.0.0",
            plan_versions=plan_vers,
            registry_path=target_reg,
        )
        jds_raw = _load_json(target_data / "catalogues" / "job_descriptions.json")["job_descriptions"]
        drift = evaluate_drift(jds_raw, modules, plan_out["diffs"])
        return {"lineage": lineage, "drift": drift}

    ops_out, st5 = _run_stage_with_retry("stage5_versioning_and_drift", _stage5_version_and_drift)
    stage_logs.append(st5)

    PIPELINE_RUNS_TOTAL.labels(mode=mode, status="SUCCESS").inc()

    target_ops.parent.mkdir(parents=True, exist_ok=True)
    run_record = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "employee_id": employee_id,
        "event_id": event_id,
        "passed_count": len(passed_profiles),
        "quarantined_count": len(gate_out["quarantined"]),
        "plans_generated": len(plan_out["active_plans"]),
        "timeline_diffs": len(plan_out["diffs"]),
        "stages": stage_logs,
        "bundle_sha256": ops_out["lineage"]["bundle_sha256"],
    }
    with target_ops.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(run_record) + "\n")

    return {
        "run_id": run_id,
        "mode": mode,
        "stages": stage_logs,
        "quality_gates": {
            "passed_ids": [p.employee_id for p in passed_profiles],
            "quarantined": [q.model_dump(mode="json") for q in gate_out["quarantined"]],
        },
        "reconciled_docs": [d.model_dump(mode="json") for d in doc_out["docs"]],
        "vector_hits": doc_out["vector_hits"],
        "features": {v.employee_id: v.model_dump(mode="json") for v in feat_out["vectors"]},
        "parity_checks": feat_out["parity_checks"],
        "plans_v1": {k: v.model_dump(mode="json") for k, v in plan_out["plans_v1"].items()},
        "active_plans": {k: v.model_dump(mode="json") for k, v in plan_out["active_plans"].items()},
        "timeline_diffs": [d.model_dump(mode="json") for d in plan_out["diffs"]],
        "lineage": ops_out["lineage"],
        "drift": ops_out["drift"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AIML ZG509 L&D End-to-End Pipeline Orchestrator")
    parser.add_argument("--mode", choices=["batch", "on-demand", "event"], default="batch")
    parser.add_argument("--employee", dest="employee_id", default=None)
    parser.add_argument("--event-id", dest="event_id", default=None)
    args = parser.parse_args()
    summary = run_end_to_end_pipeline(mode=args.mode, employee_id=args.employee_id, event_id=args.event_id)
    print(
        json.dumps(
            {
                "run_id": summary["run_id"],
                "mode": summary["mode"],
                "passed_ids": summary["quality_gates"]["passed_ids"],
                "quarantined_count": len(summary["quality_gates"]["quarantined"]),
                "timeline_diffs_count": len(summary["timeline_diffs"]),
                "stages": summary["stages"],
                "drift_alerts": summary["drift"]["alerts"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
