"""Streamlit 5-Tab Interactive Demo Dashboard mapped to the <=5-Minute Team Storyboard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import GovernanceRole
from members.member1_onboarding_conops.case1_e2e_demo import run_case1_onboarding_walkthrough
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

st.set_page_config(
    page_title="AIML ZG509 — Enterprise L&D AI Pipeline Demo",
    layout="wide",
)

st.title("AIML ZG509 — AI-Enabled L&D Competency, Onboarding & Progression Pipeline")
st.caption("BITS Pilani WILP · Group 46 · End-to-End Interactive Demo (5-Member T-Shaped Architecture)")

if "pipeline_result" not in st.session_state:
    st.session_state["pipeline_result"] = run_end_to_end_pipeline(mode="batch")

res = st.session_state["pipeline_result"]

with st.sidebar:
    st.header("Pipeline Controls")
    if st.button("Run Full Batch Pipeline", type="primary"):
        st.session_state["pipeline_result"] = run_end_to_end_pipeline(mode="batch")
        st.rerun()
    selected_role = st.selectbox(
        "Active RBAC Persona",
        [r.value for r in GovernanceRole],
        index=1,
    )
    st.markdown("---")
    st.metric("Passed Profiles", len(res["quality_gates"]["passed_ids"]))
    st.metric("Quarantined (Case 4)", len(res["quality_gates"]["quarantined"]))
    st.metric("Drift Alerts", len(res["drift"]["alerts"]))

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "1. Case 1: Onboarding & CONOPS (M1)",
        "2. Case 4: Quality Gates & RBAC (M4)",
        "3. Case 2: Promotion & Feature Store (M2)",
        "4. Case 3: Plans, Rubrics & Live Crunch (M3)",
        "5. Cohort Ops, Rollback & Drift (M5)",
    ]
)

with tab1:
    st.subheader("CONOPS, Vector Store & Case 1 (Aarav Mehta — EMP-1001)")
    c1 = run_case1_onboarding_walkthrough()
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Reconciled Week-1 Unsaid KT Expectations**")
        st.json(c1["reconciliation"])
    with col2:
        st.markdown("**Vector Store Top Retrieval Hits (Provenance)**")
        st.dataframe(pd.DataFrame(c1["vector_retrieval_hits"]), use_container_width=True)

with tab2:
    st.subheader("Quality & Quarantine Gates (Pass vs. Case 4 Block) + India DPDP Masking")
    st.success(f"PASSED into Silver/Feature Store: {', '.join(res['quality_gates']['passed_ids'])}")
    st.error(f"QUARANTINED Records: {len(res['quality_gates']['quarantined'])}")
    q_rows = []
    for q in res["quality_gates"]["quarantined"]:
        q_rows.append(
            {
                "record_id": q["record_id"],
                "employee_id": q["employee_id"],
                "status": q["status"],
                "pii_masked": ", ".join(q["pii_fields_masked"]) or "None",
                "failure_reasons": ", ".join(q["failure_reasons"]),
            }
        )
    st.dataframe(pd.DataFrame(q_rows), use_container_width=True)
    st.info(f"Active RBAC Persona View: `{selected_role}` — AI recommends only; humans retain promotion/probation approval.")

with tab3:
    st.subheader("Unified Feature Store (Zero Skew, Zero Leakage & Shift/Leave Fairness)")
    feat_df = pd.DataFrame(list(res["features"].values()))
    if not feat_df.empty:
        st.dataframe(
            feat_df[
                [
                    "employee_id",
                    "track",
                    "jd_skill_match_score",
                    "critical_skill_gap_count",
                    "promotion_readiness_gap",
                    "workstack_delta_score",
                    "weekly_available_hours",
                    "excluded_future_outcome_fields",
                    "fairness_neutralized_fields",
                ]
            ],
            use_container_width=True,
        )
    st.markdown("**Offline Parquet vs. Online SQLite Parity Checks**")
    st.dataframe(pd.DataFrame(res["parity_checks"]), use_container_width=True)

with tab4:
    st.subheader("Prerequisite-Ordered Plans, SME Rubrics & Live Disruption Recalculation")
    emp_choice = st.selectbox("Select Employee Case", ["EMP-1001", "EMP-2042", "EMP-3088"])
    evt_map = {"EMP-1001": "EVT-CRUNCH-1001", "EMP-2042": "EVT-TRAVEL-2042", "EMP-3088": "EVT-POC-3088"}
    if st.button(f"Trigger Live Schedule Disruption ({evt_map[emp_choice]})"):
        st.session_state["pipeline_result"] = run_end_to_end_pipeline(
            mode="event",
            event_id=evt_map[emp_choice],
        )
        res = st.session_state["pipeline_result"]

    active_p = get_active_plan(emp_choice, db_path=DEFAULT_OLTP_DB_PATH)
    if active_p:
        st.markdown(
            f"**Active Plan:** `{active_p.plan_id}` (Version `v{active_p.plan_version}`, Bandwidth: `{active_p.weekly_bandwidth_hours} hrs/wk`, HITL Required: `{active_p.hitl_approval_required}`)"
        )
        mod_rows = [
            {
                "seq": m.sequence_order,
                "module_id": m.module_id,
                "title": m.module_title,
                "start": m.planned_start_date.isoformat(),
                "end": m.planned_end_date.isoformat(),
                "checkpoint": m.evaluation_checkpoint_date.isoformat(),
                "deliverable": m.rubric.hands_on_deliverable,
                "pass_threshold": m.rubric.pass_threshold_score,
                "reviewer": m.rubric.reviewer_role.value,
                "signoff": m.hitl_signoff_status,
            }
            for m in active_p.modules
        ]
        st.dataframe(pd.DataFrame(mod_rows), use_container_width=True)

    matching_diffs = [d for d in res["timeline_diffs"] if d["employee_id"] == emp_choice]
    if matching_diffs:
        st.markdown("**Versioned Timeline Diff (`v1 -> v2`)**")
        st.dataframe(pd.DataFrame(matching_diffs[-1]["module_shifts"]), use_container_width=True)

with tab5:
    st.subheader("Orchestrator Operations Store, SHA-256 Lineage, Rollback & Drift Monitor")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Stage Execution Telemetry (`pipeline_runs.jsonl`)**")
        if DEFAULT_OPS_LOG_PATH.exists():
            runs = [
                json.loads(line)
                for line in DEFAULT_OPS_LOG_PATH.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            st.dataframe(pd.DataFrame(runs[-5:]), use_container_width=True)
    with col_b:
        st.markdown("**Drift Monitor Alerts**")
        st.json(res["drift"])

    st.markdown("**Plan Version Rollback (`v2 -> v1`)**")
    rb_emp = st.selectbox("Employee for Rollback", ["EMP-1001", "EMP-2042", "EMP-3088"], key="rb_emp")
    if st.button("Rollback to v1"):
        restored = rollback_plan(rb_emp, target_version=1, db_path=DEFAULT_OLTP_DB_PATH)
        st.success(f"Rolled back {rb_emp} to v{restored.plan_version} ({restored.weekly_bandwidth_hours} hrs/wk)")

    st.markdown("**Dataset & Feature Lineage Snapshots (`version_registry.json`)**")
    history = get_lineage_history()
    if history:
        st.json(history[-1])
