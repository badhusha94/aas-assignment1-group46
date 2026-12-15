"""Executive Demo UI for AIML ZG509 Assignment 1 — Live Case Runner & Full Batch Overview."""

from __future__ import annotations

import json
import sqlite3
import sys
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import (
    EmployeeProfile,
    GovernanceRole,
    LearningModule,
    QualityStatus,
    ScheduleDisruptionEvent,
    ScheduleFeed,
)
from members.member1_onboarding_conops.case1_e2e_demo import run_case1_onboarding_walkthrough
from members.member1_onboarding_conops.doc_reconciler import parse_and_reconcile_adhoc_docs
from members.member1_onboarding_conops.vector_store import build_vector_index
from members.member2_promotion_feature_store.feature_store import (
    materialize_offline_features,
    write_online_features,
)
from members.member2_promotion_feature_store.feature_transforms import compute_features
from members.member3_poc_plan_schedule.plan_generator import generate_learning_plan
from members.member3_poc_plan_schedule.schedule_engine import apply_schedule_disruption
from members.member4_quarantine_storage_dq.quality_gates import evaluate_quality_gate
from members.member4_quarantine_storage_dq.rbac_policy import filter_for_role
from members.member4_quarantine_storage_dq.storage_layers import (
    refresh_olap_duckdb,
    write_bronze,
    write_oltp_records,
    write_silver_parquet,
)
from members.member5_orchestration_ui_drift.drift_monitor import evaluate_drift
from members.member5_orchestration_ui_drift.orchestrator import (
    DEFAULT_DATA_DIR,
    DEFAULT_OLTP_DB_PATH,
    DEFAULT_OPS_LOG_PATH,
    DEFAULT_QUARANTINE_DIR,
    DEFAULT_REGISTRY_PATH,
    get_module_integration_status,
    run_end_to_end_pipeline,
)
from members.member5_orchestration_ui_drift.version_registry import (
    compute_dataset_checksums,
    get_active_plan,
    get_lineage_history,
    record_lineage_snapshot,
    rollback_plan,
    save_plan_version,
)

STORAGE_DIR = REPO_ROOT / "storage"
DEFAULT_NOTES_PATH = STORAGE_DIR / "ops" / "manager_notes.jsonl"
DEFAULT_SIGNOFFS_PATH = STORAGE_DIR / "ops" / "sme_signoffs.json"
DEFAULT_APPROVALS_PATH = STORAGE_DIR / "ops" / "plan_approvals.json"
DEFAULT_CATALOG_OVERRIDE_PATH = STORAGE_DIR / "ops" / "catalog_override.json"

ROLE_META: dict[GovernanceRole, dict[str, Any]] = {
    GovernanceRole.EMPLOYEE: {
        "label": "Employee (Self View)",
        "can_do": "View own learning plan, deadlines, rubrics, and schedule updates.",
        "privacy_rule": "Cannot see raw 360 peer comments, interview notes, or promotion flags.",
    },
    GovernanceRole.MANAGER: {
        "label": "Reporting / PoC Manager",
        "can_do": "Add Week-1 notes or PoC briefs, approve plans, and trigger crunch alerts.",
        "privacy_rule": "Cannot see personal phone numbers, Aadhaar/PAN, or future_* metadata.",
    },
    GovernanceRole.LD_PARTNER: {
        "label": "L&D Partner",
        "can_do": "Maintain course catalog and monitor skill gaps, quarantine counts, and drift.",
        "privacy_rule": "Sees redacted names (REDACTED_EMP-XXXX); cannot view appraisal ratings.",
    },
    GovernanceRole.SME_ASSESSOR: {
        "label": "SME Assessor",
        "can_do": "Grade hands-on deliverables against the rubric (>= 4.0/5.0) and sign off.",
        "privacy_rule": "Cannot see appraisal ratings, interview feedback, leave days, or shift flags.",
    },
}


def _load_json_dict(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save_json_dict(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _load_manager_notes(employee_id: str | None = None) -> list[dict[str, Any]]:
    if not DEFAULT_NOTES_PATH.exists():
        return []
    rows = [
        json.loads(line)
        for line in DEFAULT_NOTES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if employee_id:
        return [r for r in rows if r.get("employee_id") == employee_id]
    return rows


def _append_manager_note(employee_id: str, note_type: str, note_text: str) -> None:
    DEFAULT_NOTES_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "employee_id": employee_id,
        "note_type": note_type,
        "note": note_text.strip(),
    }
    with DEFAULT_NOTES_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def _load_catalog_modules() -> list[dict[str, Any]]:
    if DEFAULT_CATALOG_OVERRIDE_PATH.exists():
        return json.loads(DEFAULT_CATALOG_OVERRIDE_PATH.read_text(encoding="utf-8"))["learning_modules"]
    return json.loads((DEFAULT_DATA_DIR / "catalogues" / "learning_modules.json").read_text(encoding="utf-8"))["learning_modules"]


def _save_catalog_modules(modules_raw: list[dict[str, Any]]) -> None:
    DEFAULT_CATALOG_OVERRIDE_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_CATALOG_OVERRIDE_PATH.write_text(
        json.dumps({"learning_modules": modules_raw}, indent=2),
        encoding="utf-8",
    )


def _display_emp_name(employee_id: str, full_name: str, role: GovernanceRole) -> str:
    if role == GovernanceRole.LD_PARTNER:
        return f"REDACTED_{employee_id}"
    return full_name


def clean_storage_layers() -> int:
    """Delete all generated runtime files in storage/ while preserving .gitkeep."""
    removed = 0
    if STORAGE_DIR.exists():
        for fpath in STORAGE_DIR.rglob("*"):
            if fpath.is_file() and fpath.name != ".gitkeep":
                fpath.unlink()
                removed += 1
    return removed


def clean_single_case(record_id: str, employee_id: str) -> int:
    """Remove generated artifacts for a single case only."""
    removed = 0
    q_file = DEFAULT_QUARANTINE_DIR / f"{record_id}.json"
    if q_file.exists():
        q_file.unlink()
        removed += 1
    bronze_dir = STORAGE_DIR / "bronze"
    if bronze_dir.exists():
        for fpath in bronze_dir.glob(f"single_{record_id}_*.json"):
            fpath.unlink()
            removed += 1
    if DEFAULT_OLTP_DB_PATH.exists():
        with sqlite3.connect(DEFAULT_OLTP_DB_PATH) as conn:
            for tbl in ("learning_plans", "online_features", "employees_active", "quality_gate_audit"):
                exists = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
                ).fetchone()
                if exists:
                    conn.execute(f"DELETE FROM {tbl} WHERE employee_id = ?", (employee_id,))
            conn.commit()
    return removed


def _load_case_catalog() -> dict[str, dict[str, Any]]:
    p_dir = DEFAULT_DATA_DIR / "profiles"
    c4 = json.loads((p_dir / "case4_malformed_quarantine.json").read_text(encoding="utf-8"))["malformed_records"]
    return {
        "case1": {
            "label": "Case 1 — Aarav Mehta (New-Hire Onboarding · EMP-1001)",
            "payload": json.loads((p_dir / "case1_newhire_onboarding.json").read_text(encoding="utf-8")),
        },
        "case2": {
            "label": "Case 2 — Priya Nair (Internal Promotion · EMP-2042)",
            "payload": json.loads((p_dir / "case2_internal_promotion.json").read_text(encoding="utf-8")),
        },
        "case3": {
            "label": "Case 3 — Rohan Kulkarni (Work-Stack / PoC Shift · EMP-3088)",
            "payload": json.loads((p_dir / "case3_workstack_poc_shift.json").read_text(encoding="utf-8")),
        },
        "case4a": {
            "label": "Case 4A — Vikram Rao (Exposed PII + Missing JD Version · REC-4001)",
            "payload": c4[0],
        },
        "case4b": {
            "label": "Case 4B — Neha Verma (Deprecated JD + Contradiction · REC-4002)",
            "payload": c4[1],
        },
        "case4c": {
            "label": "Case 4C — Anonymous (Missing DPDP Consent · REC-4003)",
            "payload": c4[2],
        },
    }


def _run_single_case(raw_json_str: str) -> dict[str, Any]:
    """Execute full storage + Quality Gate -> KT Vector -> Feature Store -> DAG Plan for 1 case."""
    t0 = time.perf_counter()
    run_id = f"SINGLE-{uuid.uuid4().hex[:8].upper()}"
    payload = json.loads(raw_json_str)
    profile = EmployeeProfile(**payload)

    # 1. Bronze layer write
    bronze_path = write_bronze([payload], source_name=f"single_{profile.record_id}")

    jds_payload = json.loads((DEFAULT_DATA_DIR / "catalogues" / "job_descriptions.json").read_text(encoding="utf-8"))
    feeds_raw = json.loads((DEFAULT_DATA_DIR / "schedules" / "hrms_schedule_feeds.json").read_text(encoding="utf-8"))["schedule_feeds"]
    schedule_ids = {f["employee_id"] for f in feeds_raw}

    # 2. Quality & DPDP Gate
    gate_result = evaluate_quality_gate(
        profile=profile,
        active_jds=jds_payload,
        schedule_employee_ids=schedule_ids,
        quarantine_dir=DEFAULT_QUARANTINE_DIR,
    )
    write_oltp_records([gate_result], db_path=DEFAULT_OLTP_DB_PATH)

    written_files = [str(bronze_path.relative_to(REPO_ROOT))]

    if gate_result.status == QualityStatus.QUARANTINED or gate_result.cleaned_profile is None:
        if gate_result.quarantine_path:
            written_files.append(str(Path(gate_result.quarantine_path).relative_to(REPO_ROOT)))
        _append_ops_run(run_id, profile.employee_id, "QUARANTINED", t0)
        return {
            "gate_result": gate_result,
            "features": None,
            "plan": None,
            "diff": None,
            "written_files": written_files,
        }

    cleaned = gate_result.cleaned_profile

    # 3. Silver Parquet + DuckDB OLAP
    silver_path = write_silver_parquet([cleaned])
    refresh_olap_duckdb(silver_path=silver_path)
    written_files.extend(
        [
            str(silver_path.relative_to(REPO_ROOT)),
            "storage/olap/ld_analytics.duckdb",
        ]
    )

    # 4. Unstructured KT & Vector Store
    all_docs = parse_and_reconcile_adhoc_docs(
        adhoc_dir=DEFAULT_DATA_DIR / "adhoc_docs",
        jd_catalogue_path=DEFAULT_DATA_DIR / "catalogues" / "job_descriptions.json",
    )
    build_vector_index(
        jd_catalogue_path=DEFAULT_DATA_DIR / "catalogues" / "job_descriptions.json",
        modules_catalogue_path=DEFAULT_DATA_DIR / "catalogues" / "learning_modules.json",
        adhoc_docs=all_docs,
    )
    emp_docs = [d for d in all_docs if d.employee_id == cleaned.employee_id]
    written_files.append("storage/vector/tfidf_index.joblib")

    # 5. Unified Feature Store (Offline Parquet + Online SQLite)
    jd_map = {(j["jd_id"], j["version"]): j for j in jds_payload["job_descriptions"]}
    target_jd = jd_map[(cleaned.target_jd_id, cleaned.target_jd_version)]
    sched = ScheduleFeed(**next(f for f in feeds_raw if f["employee_id"] == cleaned.employee_id))
    fv = compute_features(cleaned, target_jd, sched, emp_docs)
    offline_feat_path = materialize_offline_features([fv])
    write_online_features([fv], db_path=DEFAULT_OLTP_DB_PATH)
    written_files.extend(
        [
            str(offline_feat_path.relative_to(REPO_ROOT)),
            "storage/oltp/ld_operational.db",
        ]
    )

    # 6. Prerequisite DAG Plan + OLTP Persistence + Lineage
    modules_raw = _load_catalog_modules()
    modules = [LearningModule(**m) for m in modules_raw]
    plan = generate_learning_plan(fv, modules, start_date=date(2026, 12, 1))
    save_plan_version(plan, db_path=DEFAULT_OLTP_DB_PATH, is_active=True)

    checksums = compute_dataset_checksums(DEFAULT_DATA_DIR)
    record_lineage_snapshot(
        run_id=run_id,
        dataset_hashes=checksums,
        feature_version="v1.0.0",
        scoring_rule_version="v1.0.0",
        plan_versions={cleaned.employee_id: plan.plan_version},
        registry_path=DEFAULT_REGISTRY_PATH,
    )
    _append_ops_run(run_id, cleaned.employee_id, gate_result.status.value, t0)
    written_files.extend(
        [
            "storage/ops/pipeline_runs.jsonl",
            "storage/ops/version_registry.json",
        ]
    )

    return {
        "gate_result": gate_result,
        "features": fv,
        "plan": plan,
        "diff": None,
        "written_files": sorted(set(written_files)),
    }


def _append_ops_run(run_id: str, employee_id: str, status: str, t0: float) -> None:
    DEFAULT_OPS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": "on-demand-single",
        "employee_id": employee_id,
        "status": status,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 3),
    }
    with DEFAULT_OPS_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


st.set_page_config(
    page_title="AI-Enabled L&D Competency & Progression Pipeline",
    layout="wide",
)

st.title("End-to-End Data & Feature Pipeline for an AI-Enabled L&D System")
st.caption("BITS Pilani WILP · AIML ZG509 (Architecting AI Systems) · Assignment I · Group 46")

view_mode = st.radio(
    "Select Screen",
    ["Live Case Runner (Demo Screen)", "Full Batch Overview (5 Tabs)"],
    horizontal=True,
)

integration_status = get_module_integration_status()
res = st.session_state.get("pipeline_result")

with st.sidebar:
    st.header("Demo Controls")
    if st.button("Clean Storage (Reset All)", width="stretch"):
        removed_count = clean_storage_layers()
        st.session_state.pop("pipeline_result", None)
        st.session_state.pop("single_case_results", None)
        st.toast(f"Cleaned {removed_count} generated file(s) from storage/.", icon="🧹")
        st.rerun()

    selected_role_str = st.selectbox(
        "RBAC Persona View",
        [r.value for r in GovernanceRole],
        index=1,
        format_func=lambda r: ROLE_META[GovernanceRole(r)]["label"],
    )
    active_role = GovernanceRole(selected_role_str)
    role_info = ROLE_META[active_role]
    st.caption(f"**Can Do:** {role_info['can_do']}")
    st.caption(f"**Privacy Rule:** {role_info['privacy_rule']}")

    st.markdown("---")
    st.subheader("Group 46 Team")
    st.markdown(
        """
        1. **Kaviya M.** — Onboarding & CONOPS
        2. **Navin Balaji S.** — Promotion & Feature Store
        3. **Avishkar Rajendra** — PoC Plans & Schedule
        4. **Yuwaraj T. K.** — Quarantine, Storage & DPDP
        5. **Badhusha Arabusha** — Orchestrator, Drift & UI
        """
    )

# Active Persona Banner at top of main screen
st.info(
    f"**Active Persona:** `{ROLE_META[active_role]['label']}` · "
    f"**Allowed:** {ROLE_META[active_role]['can_do']} · "
    f"**Privacy Guardrail:** {ROLE_META[active_role]['privacy_rule']}"
)

# ===========================================================================
# SCREEN 1: LIVE CASE RUNNER (INDIVIDUAL SCENARIO DEMO)
# ===========================================================================
if view_mode == "Live Case Runner (Demo Screen)":
    st.subheader("Live Case Runner — Test, Edit & Clean Each Scenario Separately")

    all_cases = _load_case_catalog()
    # Employee self-view can only access passed employee journeys (no Case 4 quarantine records)
    if active_role == GovernanceRole.EMPLOYEE:
        cases = {k: v for k, v in all_cases.items() if k in ("case1", "case2", "case3")}
    else:
        cases = all_cases

    def _format_case_label(k: str) -> str:
        raw_label = cases[k]["label"]
        if active_role == GovernanceRole.LD_PARTNER:
            emp_id = cases[k]["payload"].get("employee_id", "UNKNOWN")
            return f"{k.upper()} — REDACTED_{emp_id}"
        return raw_label

    case_key = st.selectbox(
        "Choose Scenario",
        list(cases.keys()),
        format_func=_format_case_label,
    )
    selected_case = cases[case_key]

    if active_role == GovernanceRole.EMPLOYEE:
        st.caption("Employee Self-View: Raw 360 comments, interview notes, and promotion flags are redacted.")
        with st.expander("My Profile (RBAC Filtered — Self View)", expanded=False):
            st.json(filter_for_role(selected_case["payload"], active_role))
        if st.button("Load My Learning Plan & Schedule", type="primary", width="stretch"):
            out = _run_single_case(json.dumps(selected_case["payload"]))
            st.session_state.setdefault("single_case_results", {})[case_key] = out
            st.toast(f"Loaded learning plan for {out['plan'].employee_id}!", icon="✅")
    else:
        # Sync JSON editor reliably whenever scenario or role changes
        sync_token = f"{case_key}:{active_role.value}"
        if st.session_state.get("loaded_case_key") != sync_token:
            visible_payload = filter_for_role(selected_case["payload"], active_role)
            st.session_state["live_case_json_editor"] = json.dumps(visible_payload, indent=2)
            st.session_state["loaded_case_key"] = sync_token

        edited_json = st.text_area(
            f"Scenario Input JSON (RBAC-Filtered for {ROLE_META[active_role]['label']})",
            key="live_case_json_editor",
            height=260,
        )

        def _reset_json_editor(payload: dict, role: GovernanceRole) -> None:
            st.session_state["live_case_json_editor"] = json.dumps(filter_for_role(payload, role), indent=2)
            st.toast("Reset JSON to original dataset.", icon="↩️")

        c_run, c_reset, c_clean = st.columns(3)
        with c_run:
            if st.button("Run Selected Case", type="primary", width="stretch"):
                try:
                    # Merge back non-visible required schema fields from original payload when editing RBAC-filtered JSON
                    edited_obj = json.loads(edited_json)
                    merged_payload = {**selected_case["payload"], **edited_obj}
                    out = _run_single_case(json.dumps(merged_payload))
                    st.session_state.setdefault("single_case_results", {})[case_key] = out
                    gate = out["gate_result"]
                    if gate.status == QualityStatus.QUARANTINED:
                        st.toast(
                            f"QUARANTINED: {gate.record_id} ({', '.join(gate.failure_reasons)})",
                            icon="🚨",
                        )
                    else:
                        st.toast(
                            f"{gate.status.value}: {gate.record_id} — Plan v{out['plan'].plan_version} & storage layers saved!",
                            icon="✅",
                        )
                except Exception as exc:
                    st.toast(f"Run failed: {exc}", icon="❌")
                    st.error(f"Invalid JSON or Schema Error: {exc}")
        with c_reset:
            st.button(
                "Reset JSON to Original",
                width="stretch",
                on_click=_reset_json_editor,
                args=(selected_case["payload"], active_role),
            )
        with c_clean:
            if st.button("Clean This Case", width="stretch"):
                rec_id = selected_case["payload"]["record_id"]
                emp_id = selected_case["payload"]["employee_id"]
                removed = clean_single_case(rec_id, emp_id)
                st.session_state.get("single_case_results", {}).pop(case_key, None)
                st.toast(f"Cleaned {rec_id} ({emp_id}) — {removed} file(s) removed.", icon="🧹")

    case_out = st.session_state.get("single_case_results", {}).get(case_key)
    if case_out:
        gate = case_out["gate_result"]
        st.markdown("---")
        if gate.status == QualityStatus.QUARANTINED:
            if active_role == GovernanceRole.EMPLOYEE:
                st.warning("Quarantine records are restricted to L&D Partner, Manager, and SME roles.")
            else:
                st.error(
                    f"### QUARANTINED — `{gate.record_id}` (`{gate.employee_id}`)\n\n"
                    f"**Failure Reasons:** `{', '.join(gate.failure_reasons)}`  \n"
                    f"**PII Masked (DPDP):** `{', '.join(gate.pii_fields_masked) or 'None'}`  \n"
                    f"**Files Written:** `{', '.join(case_out['written_files'])}`"
                )
                with st.expander("View Masked Quarantine Payload (RBAC Filtered)"):
                    if gate.quarantine_path and Path(gate.quarantine_path).exists():
                        q_raw = json.loads(Path(gate.quarantine_path).read_text(encoding="utf-8"))
                        st.json(filter_for_role(q_raw, active_role))
        else:
            fv = case_out["features"]
            plan = case_out["plan"]
            approvals = _load_json_dict(DEFAULT_APPROVALS_PATH)
            signoffs = _load_json_dict(DEFAULT_SIGNOFFS_PATH)
            emp_approval = approvals.get(plan.employee_id, {})

            display_name = _display_emp_name(
                gate.employee_id,
                gate.cleaned_profile.full_name if gate.cleaned_profile else gate.employee_id,
                active_role,
            )
            st.success(
                f"### {gate.status.value} — `{gate.record_id}` (`{gate.employee_id}` · {display_name})\n\n"
                f"**Manager Approval:** `{emp_approval.get('status', 'PENDING_MANAGER_APPROVAL')}` · "
                f"**PII Masked:** `{', '.join(gate.pii_fields_masked) or 'None'}`"
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("JD Skill Match", f"{round(fv.jd_skill_match_score * 100)}%")
            m2.metric("Critical Gaps", fv.critical_skill_gap_count)
            m3.metric("Weekly Bandwidth", f"{plan.weekly_bandwidth_hours} hrs/wk")
            m4.metric("Plan Version", f"v{plan.plan_version}")

            # Manager-only actions: Crunch Alerts + Rollback + Week-1 Notes / PoC Briefs + Approve Plan
            if active_role == GovernanceRole.MANAGER:
                evt_map = {
                    "EMP-1001": "EVT-CRUNCH-1001",
                    "EMP-2042": "EVT-TRAVEL-2042",
                    "EMP-3088": "EVT-POC-3088",
                }
                if plan.employee_id in evt_map:
                    d1, d2 = st.columns(2)
                    evt_id = evt_map[plan.employee_id]
                    with d1:
                        if st.button(f"Trigger Schedule Disruption ({evt_id})", width="stretch"):
                            events_raw = json.loads(
                                (DEFAULT_DATA_DIR / "schedules" / "schedule_disruption_events.json").read_text(encoding="utf-8")
                            )["disruption_events"]
                            evt = ScheduleDisruptionEvent(**next(e for e in events_raw if e["event_id"] == evt_id))
                            modules = [LearningModule(**m) for m in _load_catalog_modules()]
                            new_plan, diff = apply_schedule_disruption(plan, evt, modules, db_path=DEFAULT_OLTP_DB_PATH)
                            case_out["plan"] = new_plan
                            case_out["diff"] = diff
                            st.toast(
                                f"Schedule shifted v{diff.from_version} → v{diff.to_version} ({diff.old_weekly_hours} → {diff.new_weekly_hours} hrs/wk)",
                                icon="📅",
                            )
                            st.rerun()
                    with d2:
                        if plan.plan_version > 1 and st.button("Rollback to v1", width="stretch"):
                            restored = rollback_plan(plan.employee_id, target_version=1, db_path=DEFAULT_OLTP_DB_PATH)
                            case_out["plan"] = restored
                            case_out["diff"] = None
                            st.toast(f"Rolled back {plan.employee_id} to v1!", icon="↩️")
                            st.rerun()

                with st.expander("Manager Actions — Week-1 Notes / PoC Briefs & Plan Approval", expanded=True):
                    mc1, mc2 = st.columns([2, 1])
                    with mc1:
                        note_type = st.selectbox("Note Type", ["Week-1 KT Note", "PoC Brief"], key=f"ntype_{case_key}")
                        note_txt = st.text_input("Add Week-1 Note or PoC Brief", key=f"ntxt_{case_key}", placeholder="e.g. Prioritize finops_dp_ DAG prefix & Monday CAB checklist")
                        if st.button("Save Manager Note", key=f"nsave_{case_key}"):
                            if note_txt.strip():
                                _append_manager_note(plan.employee_id, note_type, note_txt)
                                st.toast(f"Saved {note_type} for {plan.employee_id}.", icon="📝")
                                st.rerun()
                    with mc2:
                        st.write("HITL Plan Sign-Off")
                        if st.button("Approve Plan (Manager)", type="primary", key=f"approve_{case_key}", width="stretch"):
                            approvals[plan.employee_id] = {
                                "status": "APPROVED_BY_MANAGER",
                                "plan_version": plan.plan_version,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            }
                            _save_json_dict(DEFAULT_APPROVALS_PATH, approvals)
                            st.toast(f"Plan v{plan.plan_version} approved for {plan.employee_id}!", icon="✅")
                            st.rerun()
                    emp_notes = _load_manager_notes(plan.employee_id)
                    if emp_notes:
                        st.dataframe(pd.DataFrame(emp_notes), width="stretch", hide_index=True)

            # SME Assessor-only actions: Grade hands-on deliverable (>= 4.0/5.0) and sign off
            if active_role == GovernanceRole.SME_ASSESSOR:
                with st.expander("SME Assessor — Grade Hands-On Deliverable & Sign Off", expanded=True):
                    mod_options = [m.module_id for m in plan.modules]
                    sel_mod = st.selectbox("Select Module to Grade", mod_options, key=f"sme_mod_{case_key}")
                    mod_obj = next(m for m in plan.modules if m.module_id == sel_mod)
                    st.caption(f"**Deliverable:** {mod_obj.rubric.hands_on_deliverable} (Pass >= {mod_obj.rubric.pass_threshold_score}/5.0)")
                    sc1, sc2 = st.columns([1, 2])
                    with sc1:
                        score = st.number_input("Rubric Score (0.0 – 5.0)", min_value=0.0, max_value=5.0, value=4.5, step=0.5, key=f"sme_score_{case_key}")
                    with sc2:
                        sme_comment = st.text_input("SME Feedback", key=f"sme_cmt_{case_key}", placeholder="Verified deliverable criteria and edge cases.")
                    if st.button("Submit Grade & Sign Off", type="primary", key=f"sme_btn_{case_key}"):
                        passed = score >= mod_obj.rubric.pass_threshold_score
                        new_status = "APPROVED_BY_SME" if passed else "REVISION_REQUIRED"
                        signoffs[f"{plan.employee_id}:{sel_mod}"] = {
                            "score": score,
                            "status": new_status,
                            "comment": sme_comment,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                        _save_json_dict(DEFAULT_SIGNOFFS_PATH, signoffs)
                        st.toast(f"{sel_mod} graded {score}/5.0 → {new_status}", icon="🎓" if passed else "⚠️")
                        st.rerun()

            # L&D Partner-only actions: Maintain Course Catalog & View Drift/Skill Gaps
            if active_role == GovernanceRole.LD_PARTNER:
                with st.expander("L&D Partner — Maintain Course Catalog & Monitor Drift", expanded=False):
                    cat_mods = _load_catalog_modules()
                    cat_ids = [m["module_id"] for m in cat_mods]
                    edit_id = st.selectbox("Select Course Module to Update", cat_ids, key=f"ld_cat_{case_key}")
                    target_m = next(m for m in cat_mods if m["module_id"] == edit_id)
                    new_title = st.text_input("Module Title", value=target_m["title"], key=f"ld_title_{case_key}")
                    new_hrs = st.number_input("Duration (hrs)", min_value=1.0, max_value=40.0, value=float(target_m["duration_hours"]), step=0.5, key=f"ld_hrs_{case_key}")
                    if st.button("Save Course Catalog Update", key=f"ld_save_{case_key}"):
                        target_m["title"] = new_title
                        target_m["duration_hours"] = new_hrs
                        _save_catalog_modules(cat_mods)
                        st.toast(f"Updated catalog module {edit_id} ({new_hrs} hrs).", icon="📚")
                        st.rerun()

                    jds = json.loads((DEFAULT_DATA_DIR / "catalogues" / "job_descriptions.json").read_text(encoding="utf-8"))["job_descriptions"]
                    drift_rep = evaluate_drift(jds, [LearningModule(**m) for m in cat_mods], [case_out["diff"]] if case_out.get("diff") else [])
                    q_count = len(list(DEFAULT_QUARANTINE_DIR.glob("*.json"))) if DEFAULT_QUARANTINE_DIR.exists() else 0
                    dc1, dc2, dc3 = st.columns(3)
                    dc1.metric("Quarantined Records", q_count)
                    dc2.metric("JD Drift Detected", str(drift_rep.get("jd_drift_detected", False)))
                    dc3.metric("Uncovered JD Skills", len(drift_rep.get("uncovered_jd_skills", [])))

            st.markdown("#### Prerequisite-Ordered Plan & SME Evaluation Rubrics")
            mod_rows = []
            for m in plan.modules:
                so = signoffs.get(f"{plan.employee_id}:{m.module_id}")
                status_val = f"{so['status']} ({so['score']}/5.0)" if so else m.hitl_signoff_status
                mod_rows.append(
                    {
                        "Order": m.sequence_order,
                        "Module": f"{m.module_id} — {m.module_title}",
                        "Hrs": m.duration_hours,
                        "Start": m.planned_start_date.isoformat(),
                        "End": m.planned_end_date.isoformat(),
                        "Checkpoint": m.evaluation_checkpoint_date.isoformat(),
                        "Deliverable": m.rubric.hands_on_deliverable,
                        "Pass Score": f">= {m.rubric.pass_threshold_score}/5.0",
                        "Reviewer": m.rubric.reviewer_role.value,
                        "Status": status_val,
                    }
                )
            st.dataframe(pd.DataFrame(mod_rows), width="stretch", hide_index=True)

            if case_out.get("diff"):
                diff = case_out["diff"]
                st.warning(
                    f"**Timeline Diff (`v{diff.from_version} → v{diff.to_version}`):** "
                    f"Bandwidth `{diff.old_weekly_hours} → {diff.new_weekly_hours} hrs/wk` · "
                    f"**Prerequisites Preserved:** `{diff.prerequisites_preserved}`"
                )
                st.dataframe(pd.DataFrame(diff.module_shifts), width="stretch", hide_index=True)

            with st.expander(f"RBAC Filtered Profile View ({active_role.value})"):
                filtered = filter_for_role(
                    gate.cleaned_profile.model_dump(mode="json"),
                    active_role,
                )
                st.json(filtered)
    st.stop()

# ===========================================================================
# SCREEN 2: FULL BATCH OVERVIEW (5 TABS)
# ===========================================================================
with st.sidebar:
    st.markdown("---")
    if st.button("Run Full Batch Pipeline", type="primary", width="stretch"):
        st.session_state["pipeline_result"] = run_end_to_end_pipeline(mode="batch")
        st.toast("Full batch pipeline completed!", icon="✅")
        st.rerun()

with st.expander("Repository Folder Integration Status (members/member1..5)", expanded=False):
    cols = st.columns(5)
    folder_cards = [
        ("1 · member1_onboarding_conops", integration_status["member1_onboarding_conops"]),
        ("2 · member2_promotion_feature_store", integration_status["member2_promotion_feature_store"]),
        ("3 · member3_poc_plan_schedule", integration_status["member3_poc_plan_schedule"]),
        ("4 · member4_quarantine_storage_dq", integration_status["member4_quarantine_storage_dq"]),
        ("5 · member5_orchestration_ui_drift", integration_status["member5_orchestration_ui_drift"]),
    ]
    for col, (folder_label, st_txt) in zip(cols, folder_cards):
        if st_txt.startswith("LIVE"):
            col.success(f"**{folder_label}**\n\n{st_txt}")
        else:
            col.warning(f"**{folder_label}**\n\n{st_txt}")

if res is None:
    st.warning(
        "Full batch pipeline has **not** been executed yet. Click **Run Full Batch Pipeline** in the left "
        "sidebar (or switch to **Live Case Runner** above to run one scenario at a time)."
    )
    st.stop()

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "1. Onboarding & CONOPS",
        "2. Promotion & Feature Store",
        "3. PoC Shift, Plans & Schedule",
        "4. Quarantine, Storage & DPDP",
        "5. Cohort Ops, Versioning & Drift",
    ]
)

with tab1:
    st.subheader("Kaviya M. (`members/member1_onboarding_conops/`)")
    if active_role in (GovernanceRole.EMPLOYEE, GovernanceRole.SME_ASSESSOR):
        st.warning("RBAC Guardrail: Raw Week-1 notes, 360 comments, and interview context are restricted for this persona.")
    else:
        c1 = run_case1_onboarding_walkthrough()
        st.json(filter_for_role(c1["reconciliation"], active_role))
        st.dataframe(pd.DataFrame(c1["vector_retrieval_hits"]), width="stretch", hide_index=True)

with tab2:
    st.subheader("Navin Balaji S. (`members/member2_promotion_feature_store/`)")
    feat_rows = []
    for f in res["features"].values():
        emp_label = f"REDACTED_{f['employee_id']}" if active_role == GovernanceRole.LD_PARTNER else f["employee_id"]
        row: dict[str, Any] = {
            "Employee": emp_label,
            "JD Match": f"{round(f['jd_skill_match_score'] * 100)}%",
            "Critical Gaps": f["critical_skill_gap_count"],
            "Missing Skills": ", ".join(f["missing_skills"]),
        }
        if active_role != GovernanceRole.EMPLOYEE:
            row["Journey Track"] = f["track"]
        if active_role != GovernanceRole.SME_ASSESSOR:
            row["Weekly Hrs"] = f["weekly_available_hours"]
        feat_rows.append(row)
    st.dataframe(pd.DataFrame(feat_rows), width="stretch", hide_index=True)
    if active_role in (GovernanceRole.MANAGER, GovernanceRole.LD_PARTNER):
        st.dataframe(pd.DataFrame(res["parity_checks"]), width="stretch", hide_index=True)

with tab3:
    st.subheader("Ghumare Avishkar Rajendra (`members/member3_poc_plan_schedule/`)")
    emp_ids = ["EMP-3088", "EMP-1001", "EMP-2042"]
    emp_choice = st.selectbox(
        "Select Employee",
        emp_ids,
        format_func=lambda eid: f"REDACTED_{eid}" if active_role == GovernanceRole.LD_PARTNER else eid,
    )
    active_p = get_active_plan(emp_choice, db_path=DEFAULT_OLTP_DB_PATH)
    signoffs = _load_json_dict(DEFAULT_SIGNOFFS_PATH)
    if active_p:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Order": m.sequence_order,
                        "Module": f"{m.module_id} — {m.module_title}",
                        "Start": m.planned_start_date.isoformat(),
                        "End": m.planned_end_date.isoformat(),
                        "Checkpoint": m.evaluation_checkpoint_date.isoformat(),
                        "Pass": f">= {m.rubric.pass_threshold_score}/5.0",
                        "Reviewer": m.rubric.reviewer_role.value,
                        "Status": (
                            f"{signoffs[f'{emp_choice}:{m.module_id}']['status']} "
                            f"({signoffs[f'{emp_choice}:{m.module_id}']['score']}/5.0)"
                            if f"{emp_choice}:{m.module_id}" in signoffs
                            else m.hitl_signoff_status
                        ),
                    }
                    for m in active_p.modules
                ]
            ),
            width="stretch",
            hide_index=True,
        )

with tab4:
    st.subheader("Yuwaraj T. K. (`members/member4_quarantine_storage_dq/`)")
    if active_role == GovernanceRole.EMPLOYEE:
        st.warning("RBAC Guardrail: Quarantine & cohort quality gate records are hidden for Employee Self View.")
    else:
        st.success(f"PASSED: {', '.join(res['quality_gates']['passed_ids'])}")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Record ID": q["record_id"],
                        "Employee ID": f"REDACTED_{q['employee_id']}" if active_role == GovernanceRole.LD_PARTNER else q["employee_id"],
                        "PII Masked": ", ".join(q["pii_fields_masked"]) or "None",
                        "Failure Reasons": ", ".join(q["failure_reasons"]),
                    }
                    for q in res["quality_gates"]["quarantined"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )

with tab5:
    st.subheader("Badhusha Arabusha (`members/member5_orchestration_ui_drift/`)")
    if active_role in (GovernanceRole.EMPLOYEE, GovernanceRole.SME_ASSESSOR):
        st.warning("RBAC Guardrail: Cohort Ops, Versioning & Drift monitoring are restricted to L&D Partner and Manager roles.")
    else:
        st.dataframe(pd.DataFrame(res["stages"]), width="stretch", hide_index=True)
        if DEFAULT_OPS_LOG_PATH.exists():
            runs = [json.loads(line) for line in DEFAULT_OPS_LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
            st.dataframe(pd.DataFrame(runs[-5:]), width="stretch", hide_index=True)
        history = get_lineage_history()
        if history:
            st.json(history[-1])
