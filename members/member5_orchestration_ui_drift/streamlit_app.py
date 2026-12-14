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
    modules_raw = json.loads((DEFAULT_DATA_DIR / "catalogues" / "learning_modules.json").read_text(encoding="utf-8"))["learning_modules"]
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

    selected_role = st.selectbox(
        "RBAC Persona View",
        [r.value for r in GovernanceRole],
        index=1,
        format_func=lambda r: {
            "employee": "Employee (Self View)",
            "reporting_manager": "Reporting / Hiring Manager",
            "ld_partner": "L&D Partner",
            "sme_assessor": "SME Assessor",
        }[r],
    )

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

# ===========================================================================
# SCREEN 1: LIVE CASE RUNNER (INDIVIDUAL SCENARIO DEMO)
# ===========================================================================
if view_mode == "Live Case Runner (Demo Screen)":
    st.subheader("Live Case Runner — Test, Edit & Clean Each Scenario Separately")
    st.info(
        "Pick any scenario below, inspect or edit its input JSON (for example, inject an Aadhaar number "
        "or remove `target_jd_version`), then click **Run Selected Case** to see **PASSED** vs. **QUARANTINED**."
    )

    cases = _load_case_catalog()
    case_key = st.selectbox(
        "Choose Scenario",
        list(cases.keys()),
        format_func=lambda k: cases[k]["label"],
    )
    selected_case = cases[case_key]

    # Sync JSON editor reliably whenever scenario changes
    if st.session_state.get("loaded_case_key") != case_key:
        st.session_state["live_case_json_editor"] = json.dumps(selected_case["payload"], indent=2)
        st.session_state["loaded_case_key"] = case_key

    edited_json = st.text_area(
        "Scenario Input JSON (Editable before Run)",
        key="live_case_json_editor",
        height=260,
    )

    c_run, c_reset, c_clean = st.columns(3)
    with c_run:
        if st.button("Run Selected Case", type="primary", width="stretch"):
            try:
                out = _run_single_case(edited_json)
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
    def _reset_json_editor(payload: dict) -> None:
        st.session_state["live_case_json_editor"] = json.dumps(payload, indent=2)
        st.toast("Reset JSON to original dataset.", icon="↩️")

    with c_reset:
        st.button(
            "Reset JSON to Original",
            width="stretch",
            on_click=_reset_json_editor,
            args=(selected_case["payload"],),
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
            st.error(
                f"### QUARANTINED — `{gate.record_id}` (`{gate.employee_id}`)\n\n"
                f"**Failure Reasons:** `{', '.join(gate.failure_reasons)}`  \n"
                f"**PII Masked (DPDP):** `{', '.join(gate.pii_fields_masked) or 'None'}`  \n"
                f"**Files Written:** `{', '.join(case_out['written_files'])}`"
            )
            with st.expander("View Masked Quarantine Payload"):
                if gate.quarantine_path and Path(gate.quarantine_path).exists():
                    st.json(json.loads(Path(gate.quarantine_path).read_text(encoding="utf-8")))
        else:
            fv = case_out["features"]
            plan = case_out["plan"]
            st.success(
                f"### {gate.status.value} — `{gate.record_id}` (`{gate.employee_id}`)\n\n"
                f"**Checks Passed:** `{', '.join(gate.checks_passed)}` · "
                f"**PII Masked:** `{', '.join(gate.pii_fields_masked) or 'None'}`  \n"
                f"**Storage Layers Written:** `{', '.join(case_out['written_files'])}`"
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("JD Skill Match", f"{round(fv.jd_skill_match_score * 100)}%")
            m2.metric("Critical Gaps", fv.critical_skill_gap_count)
            m3.metric("Weekly Bandwidth", f"{plan.weekly_bandwidth_hours} hrs/wk")
            m4.metric("Plan Version", f"v{plan.plan_version}")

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
                        modules_raw = json.loads(
                            (DEFAULT_DATA_DIR / "catalogues" / "learning_modules.json").read_text(encoding="utf-8")
                        )["learning_modules"]
                        modules = [LearningModule(**m) for m in modules_raw]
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

            st.markdown("#### Prerequisite-Ordered Plan & SME Evaluation Rubrics")
            mod_rows = [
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
                    "Status": m.hitl_signoff_status,
                }
                for m in plan.modules
            ]
            st.dataframe(pd.DataFrame(mod_rows), width="stretch", hide_index=True)

            if case_out.get("diff"):
                diff = case_out["diff"]
                st.warning(
                    f"**Timeline Diff (`v{diff.from_version} → v{diff.to_version}`):** "
                    f"Bandwidth `{diff.old_weekly_hours} → {diff.new_weekly_hours} hrs/wk` · "
                    f"**Prerequisites Preserved:** `{diff.prerequisites_preserved}`"
                )
                st.dataframe(pd.DataFrame(diff.module_shifts), width="stretch", hide_index=True)

            with st.expander(f"RBAC Filtered Profile View ({selected_role})"):
                filtered = filter_for_role(
                    gate.cleaned_profile.model_dump(mode="json"),
                    GovernanceRole(selected_role),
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
    c1 = run_case1_onboarding_walkthrough()
    st.json(c1["reconciliation"])
    st.dataframe(pd.DataFrame(c1["vector_retrieval_hits"]), width="stretch", hide_index=True)

with tab2:
    st.subheader("Navin Balaji S. (`members/member2_promotion_feature_store/`)")
    feat_rows = [
        {
            "Employee ID": f["employee_id"],
            "Journey Track": f["track"],
            "JD Match": f"{round(f['jd_skill_match_score'] * 100)}%",
            "Critical Gaps": f["critical_skill_gap_count"],
            "Weekly Hrs": f["weekly_available_hours"],
            "Missing Skills": ", ".join(f["missing_skills"]),
        }
        for f in res["features"].values()
    ]
    st.dataframe(pd.DataFrame(feat_rows), width="stretch", hide_index=True)
    st.dataframe(pd.DataFrame(res["parity_checks"]), width="stretch", hide_index=True)

with tab3:
    st.subheader("Ghumare Avishkar Rajendra (`members/member3_poc_plan_schedule/`)")
    emp_choice = st.selectbox("Select Employee", ["EMP-3088", "EMP-1001", "EMP-2042"])
    active_p = get_active_plan(emp_choice, db_path=DEFAULT_OLTP_DB_PATH)
    if active_p:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Order": m.sequence_order,
                        "Module": f"{m.module_id} — {m.module_title}",
                        "Start": m.planned_start_date.isoformat(),
                        "End": m.planned_end_date.isoformat(),
                        "Pass": m.rubric.pass_threshold_score,
                        "Reviewer": m.rubric.reviewer_role.value,
                    }
                    for m in active_p.modules
                ]
            ),
            width="stretch",
            hide_index=True,
        )

with tab4:
    st.subheader("Yuwaraj T. K. (`members/member4_quarantine_storage_dq/`)")
    st.success(f"PASSED: {', '.join(res['quality_gates']['passed_ids'])}")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Record ID": q["record_id"],
                    "Employee ID": q["employee_id"],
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
    st.dataframe(pd.DataFrame(res["stages"]), width="stretch", hide_index=True)
    if DEFAULT_OPS_LOG_PATH.exists():
        runs = [json.loads(line) for line in DEFAULT_OPS_LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
        st.dataframe(pd.DataFrame(runs[-5:]), width="stretch", hide_index=True)
    history = get_lineage_history()
    if history:
        st.json(history[-1])
