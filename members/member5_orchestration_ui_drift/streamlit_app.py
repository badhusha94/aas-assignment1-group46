"""Interactive 5-Tab Demo Dashboard for AIML ZG509 Assignment 1 (Group 46)."""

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
    page_title="Enterprise AI-Enabled L&D Competency & Progression Pipeline",
    layout="wide",
)

st.title("End-to-End Data & Feature Pipeline for an AI-Enabled L&D System")
st.caption(
    "BITS Pilani WILP · AIML ZG509 (Architecting AI Systems) · Assignment I · Group 46"
)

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
    st.metric("Clean Profiles Passed", len(res["quality_gates"]["passed_ids"]))
    st.metric("Malformed Quarantined (Case 4)", len(res["quality_gates"]["quarantined"]))
    st.metric("Active Drift Alerts", len(res["drift"]["alerts"]))

    st.markdown("---")
    st.subheader("Group 46 Contributors")
    st.markdown(
        """
        - **Kaviya M.** — CONOPS, Onboarding & Vector KT
        - **Navin Balaji S.** — Promotion & Feature Store
        - **Ghumare Avishkar Rajendra** — PoC Plans & Schedule Engine
        - **Yuwaraj T. K.** — Storage, Quality Gates & DPDP
        - **Badhusha** — Orchestration, Versioning & UI
        """
    )

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "1. CONOPS & Onboarding Reconciliation",
        "2. Data Quality Gates & DPDP RBAC",
        "3. Unified Feature Store & Fairness",
        "4. Plans, Rubrics & Dynamic Schedule",
        "5. Orchestration, Versioning & Drift",
    ]
)

with tab1:
    st.subheader("Concept of Operations & Week-1 'Unsaid' Expectation Reconciliation")
    st.info(
        "**Problem Solved:** Static onboarding catalogs miss undocumented Week-1 team rules. "
        "Here, Aarav Mehta's (`EMP-1001`) Teams/Slack KT transcript is parsed, PII-scrubbed, "
        "reconciled to `JD-DE-L2`, and indexed into our TF-IDF Vector Store with full provenance."
    )
    c1 = run_case1_onboarding_walkthrough()
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Case 1: Reconciled Week-1 Unsaid Expectations**")
        st.json(c1["reconciliation"])
    with col2:
        st.markdown("**Vector Store Top Retrieval Hits (with Source Provenance)**")
        st.dataframe(pd.DataFrame(c1["vector_retrieval_hits"]), width="stretch")

with tab2:
    st.subheader("Automated Quality Gates, Quarantine Routing & India DPDP Controls")
    st.info(
        "**Problem Solved:** Malformed HR feeds, exposed Aadhaar/PAN numbers, expired JDs, or "
        "contradictory appraisals must never enter AI planning. Clean records (`Cases 1–3 + Cohort`) "
        "pass into Bronze/Silver/OLAP/OLTP, while `Case 4` is masked and quarantined."
    )
    st.success(f"PASSED into Silver & Feature Store: {', '.join(res['quality_gates']['passed_ids'])}")
    st.error(f"QUARANTINED Records (Blocked from Planning): {len(res['quality_gates']['quarantined'])}")
    q_rows = [
        {
            "record_id": q["record_id"],
            "employee_id": q["employee_id"],
            "status": q["status"],
            "pii_masked": ", ".join(q["pii_fields_masked"]) or "None",
            "failure_reasons": ", ".join(q["failure_reasons"]),
        }
        for q in res["quality_gates"]["quarantined"]
    ]
    st.dataframe(pd.DataFrame(q_rows), width="stretch")
    st.warning(
        f"Active RBAC Persona: `{selected_role}` — AI recommends training plans only; "
        "human managers and promotion boards retain sole approval authority."
    )

with tab3:
    st.subheader("Unified Feature Store: Zero Training-Serving Skew, Zero Leakage & Fairness")
    st.info(
        "**Problem Solved:** Prevents training-serving skew by running one shared `compute_features()` "
        "across offline Parquet and online SQLite (`max_abs_diff = 0.0`), strips `future_*` outcomes "
        "to stop data leakage, and neutralizes shift/leave flags from readiness scoring."
    )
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
            width="stretch",
        )
    st.markdown("**Offline Parquet vs. Online SQLite Parity Verification**")
    st.dataframe(pd.DataFrame(res["parity_checks"]), width="stretch")

with tab4:
    st.subheader("Customised Prerequisite-Aware Plans, SME Rubrics & Event-Driven Schedule Engine")
    st.info(
        "**Problem Solved:** Generates prerequisite-ordered training plans with hands-on SME rubrics "
        "for Onboarding (`EMP-1001`), Promotion (`EMP-2042`), and Work-Stack PoC (`EMP-3088`). "
        "Triggering a disruption event recalculates module dates (`v1 → v2`) without breaking prerequisites."
    )
    emp_choice = st.selectbox(
        "Select Employee Journey",
        ["EMP-1001", "EMP-2042", "EMP-3088"],
        format_func=lambda eid: {
            "EMP-1001": "EMP-1001 — Aarav Mehta (New-Hire Onboarding)",
            "EMP-2042": "EMP-2042 — Priya Nair (Internal Promotion)",
            "EMP-3088": "EMP-3088 — Rohan Kulkarni (Work-Stack / PoC Shift)",
        }[eid],
    )
    evt_map = {
        "EMP-1001": "EVT-CRUNCH-1001",
        "EMP-2042": "EVT-TRAVEL-2042",
        "EMP-3088": "EVT-POC-3088",
    }
    if st.button(f"Trigger Live Schedule Disruption ({evt_map[emp_choice]})"):
        st.session_state["pipeline_result"] = run_end_to_end_pipeline(
            mode="event",
            event_id=evt_map[emp_choice],
        )
        res = st.session_state["pipeline_result"]

    active_p = get_active_plan(emp_choice, db_path=DEFAULT_OLTP_DB_PATH)
    if active_p:
        st.markdown(
            f"**Active Plan:** `{active_p.plan_id}` · Version `v{active_p.plan_version}` · "
            f"Weekly Capacity: `{active_p.weekly_bandwidth_hours} hrs/wk` · "
            f"HITL Approval Required: `{active_p.hitl_approval_required}`"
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
        st.dataframe(pd.DataFrame(mod_rows), width="stretch")

    matching_diffs = [d for d in res["timeline_diffs"] if d["employee_id"] == emp_choice]
    if matching_diffs:
        st.markdown("**Versioned Timeline Diff (`v1 → v2`)**")
        st.dataframe(pd.DataFrame(matching_diffs[-1]["module_shifts"]), width="stretch")

with tab5:
    st.subheader("Pipeline Orchestration, SHA-256 Lineage, Rollback & Drift Monitoring")
    st.info(
        "**Problem Solved:** Automates the 5-stage workflow with stage telemetry, versions datasets "
        "and plans for reproducibility (`v2 → v1` rollback), and monitors JD/promotion/slippage drift."
    )
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Pipeline Operations Store (`pipeline_runs.jsonl`)**")
        if DEFAULT_OPS_LOG_PATH.exists():
            runs = [
                json.loads(line)
                for line in DEFAULT_OPS_LOG_PATH.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            st.dataframe(pd.DataFrame(runs[-5:]), width="stretch")
    with col_b:
        st.markdown("**Continual-Learning Drift Alerts**")
        st.json(res["drift"])

    st.markdown("**Plan Version Rollback (`v2 → v1`)**")
    rb_emp = st.selectbox("Employee for Rollback", ["EMP-1001", "EMP-2042", "EMP-3088"], key="rb_emp")
    if st.button("Rollback to v1"):
        restored = rollback_plan(rb_emp, target_version=1, db_path=DEFAULT_OLTP_DB_PATH)
        st.success(f"Rolled back {rb_emp} to v{restored.plan_version} ({restored.weekly_bandwidth_hours} hrs/wk)")

    st.markdown("**Dataset & Feature Lineage Snapshot (`version_registry.json`)**")
    history = get_lineage_history()
    if history:
        st.json(history[-1])
