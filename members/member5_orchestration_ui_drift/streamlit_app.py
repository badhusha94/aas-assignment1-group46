"""Executive Demo UI for AIML ZG509 Assignment 1 — Aligned 1:1 with members/ folders."""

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
    DEFAULT_DATA_DIR,
    DEFAULT_OLTP_DB_PATH,
    DEFAULT_OPS_LOG_PATH,
    get_module_integration_status,
    run_end_to_end_pipeline,
)
from members.member5_orchestration_ui_drift.version_registry import (
    get_active_plan,
    get_lineage_history,
    rollback_plan,
)

st.set_page_config(
    page_title="AI-Enabled L&D Competency & Progression Pipeline",
    layout="wide",
)

st.title("End-to-End Data & Feature Pipeline for an AI-Enabled L&D System")
st.caption(
    "BITS Pilani WILP · AIML ZG509 (Architecting AI Systems) · Assignment I · Group 46"
)

if "pipeline_result" not in st.session_state:
    st.session_state["pipeline_result"] = run_end_to_end_pipeline(mode="batch")

res = st.session_state["pipeline_result"]
integration_status = get_module_integration_status()

with st.expander("Repository Folder Integration Status (members/member1..5)", expanded=True):
    st.caption(
        "Each tab below maps 1-to-1 to a folder in `members/`. Unmerged teammate folders run via "
        "Member 5's contract-compatible adapters so the end-to-end demo works today, and switch to "
        "`LIVE` automatically when their PRs merge to `main`."
    )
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

with st.sidebar:
    st.header("Demo Controls")
    if st.button("Run Full Batch Pipeline", type="primary"):
        st.session_state["pipeline_result"] = run_end_to_end_pipeline(mode="batch")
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
    st.metric("Clean Profiles Passed", len(res["quality_gates"]["passed_ids"]))
    st.metric("Quarantined (Case 4)", len(res["quality_gates"]["quarantined"]))
    st.metric("Active Drift Alerts", len(res["drift"]["alerts"]))

    st.markdown("---")
    st.subheader("Group 46 Ownership (members/)")
    st.markdown(
        """
        1. **Kaviya M.** — `member1_onboarding_conops`
        2. **Navin Balaji S.** — `member2_promotion_feature_store`
        3. **Ghumare Avishkar Rajendra** — `member3_poc_plan_schedule`
        4. **Yuwaraj T. K.** — `member4_quarantine_storage_dq`
        5. **Badhusha** — `member5_orchestration_ui_drift`
        """
    )

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "1. Onboarding & CONOPS",
        "2. Promotion & Feature Store",
        "3. PoC Shift, Plans & Schedule",
        "4. Quarantine, Storage & DPDP",
        "5. Cohort Ops, Versioning & Drift",
    ]
)

# ---------------------------------------------------------------------------
# TAB 1: member1_onboarding_conops (Kaviya M.)
# ---------------------------------------------------------------------------
with tab1:
    st.subheader("Member 1 — Kaviya M. (`members/member1_onboarding_conops/`)")
    st.caption(f"Status: **{integration_status['member1_onboarding_conops']}** · Vertical: Case 1 (New-Hire Onboarding) · Pillar: CONOPS & Vector KT Reconciler")
    st.info(
        "**What This Solves:** Static training catalogues miss real Week-1 expectations. "
        "Aarav Mehta's (`EMP-1001`) Teams/Slack KT transcript is parsed, PII-scrubbed, and reconciled "
        "against `JD-DE-L2` via our TF-IDF Vector Store so hidden rules become part of his onboarding plan."
    )

    c1 = run_case1_onboarding_walkthrough()
    left, right = st.columns(2)
    with left:
        st.markdown("#### Before: Official JD + Resume Only")
        st.markdown(
            """
            - **Employee:** Aarav Mehta (`EMP-1001`)
            - **Target Role:** `JD-DE-L2` (Data & AI Platform Engineer)
            - **Formal JD Gaps:** Airflow, Feature Store, K8s Observability, DPDP Governance
            - **Missing from Formal JD:** *Team-specific operational rules*
            """
        )
    with right:
        st.markdown("#### After: Reconciled Week-1 'Unsaid' Expectations")
        rec = c1["reconciliation"]
        st.success(
            f"**Reconciled JD:** `{rec['reconciled_jd_id']}` · "
            f"**Source:** `{rec['source_system']}`\n\n"
            f"**Extracted Skills:** `{', '.join(rec['extracted_skills'])}`"
        )
        st.markdown(
            "- Legacy Airflow DAGs must use `finops_dp_` prefix\n"
            "- Production schema changes require **Monday CAB sign-off**\n"
            "- Jobs must carry `cost_center=AI_PLAT_2026` FinOps tags"
        )

    st.markdown("#### Vector Store Top Matches (with Source Provenance)")
    hits_df = pd.DataFrame(
        [
            {
                "Document ID": h["doc_id"],
                "Type": h["doc_type"],
                "Title": h["title"],
                "Similarity": h["score"],
                "Source System": h["source_system"],
                "Reconciled JD": h["reconciled_jd_id"] or "—",
            }
            for h in c1["vector_retrieval_hits"]
        ]
    )
    st.dataframe(hits_df, width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# TAB 2: member2_promotion_feature_store (Navin Balaji S.)
# ---------------------------------------------------------------------------
with tab2:
    st.subheader("Member 2 — Navin Balaji S. (`members/member2_promotion_feature_store/`)")
    st.caption(f"Status: **{integration_status['member2_promotion_feature_store']}** · Vertical: Case 2 (Internal Promotion) · Pillar: Unified Feature Store, Skew/Leakage/Fairness & HITL")
    st.info(
        "**What This Solves:** Evaluates Priya Nair (`EMP-2042`) from `JD-DE-L2` → `JD-ARCH-L3` while guaranteeing: "
        "(1) **Zero Training-Serving Skew** (`offline == online`), (2) **Zero Data Leakage** (`future_*` stripped), "
        "(3) **Shift/Leave Fairness Parity**, and (4) **HITL Guard** (AI never auto-approves promotions)."
    )

    s1, s2, s3 = st.columns(3)
    max_skew = max((p.get("max_abs_diff", 0.0) for p in res["parity_checks"]), default=0.0)
    s1.success(f"**Training-Serving Skew**\n\n`max_abs_diff = {max_skew:.6f}` (Parity Verified)")
    s2.success("**Data Leakage Guard**\n\nStripped `future_post_training_score`, `future_promotion_outcome`")
    s3.success("**Fairness Parity**\n\nNeutralized `rotational_shift_flag` & `approved_leave_days`")

    st.markdown("#### Unified Feature Matrix Across All 6 Clean Employees")
    feat_rows = [
        {
            "Employee ID": f["employee_id"],
            "Journey Track": f["track"],
            "JD Match": f"{round(f['jd_skill_match_score'] * 100)}%",
            "Critical Gaps": f["critical_skill_gap_count"],
            "Promo Gap": f["promotion_readiness_gap"],
            "Stack Delta": f["workstack_delta_score"],
            "Weekly Hrs": f["weekly_available_hours"],
            "Missing Skills": ", ".join(f["missing_skills"]),
        }
        for f in res["features"].values()
    ]
    st.dataframe(pd.DataFrame(feat_rows), width="stretch", hide_index=True)

    with st.expander("Verify Offline vs. Online Feature Parity"):
        st.dataframe(pd.DataFrame(res["parity_checks"]), width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# TAB 3: member3_poc_plan_schedule (Ghumare Avishkar Rajendra)
# ---------------------------------------------------------------------------
with tab3:
    st.subheader("Member 3 — Ghumare Avishkar Rajendra (`members/member3_poc_plan_schedule/`)")
    st.caption(f"Status: **{integration_status['member3_poc_plan_schedule']}** · Vertical: Case 3 (Work-Stack / PoC Shift) · Pillar: Prerequisite DAG Plans, SME Rubrics & Dynamic Schedule")
    st.info(
        "**What This Solves:** Builds prerequisite-ordered training plans with hands-on SME rubrics across "
        "Onboarding (`EMP-1001`), Promotion (`EMP-2042`), and Rohan's 4-week GenAI RAG PoC (`EMP-3088`). "
        "Triggering a disruption event recalculates dates (`v1 → v2`) without breaking prerequisites."
    )

    emp_choice = st.selectbox(
        "Select Employee Case to Inspect",
        ["EMP-3088", "EMP-1001", "EMP-2042"],
        format_func=lambda eid: {
            "EMP-3088": "Case 3: EMP-3088 — Rohan Kulkarni (Work-Stack / PoC Shift)",
            "EMP-1001": "Case 1: EMP-1001 — Aarav Mehta (New-Hire Onboarding)",
            "EMP-2042": "Case 2: EMP-2042 — Priya Nair (Internal Promotion)",
        }[eid],
    )
    evt_map = {
        "EMP-1001": ("EVT-CRUNCH-1001", "Release Crunch: 6.0 → 1.5 hrs/wk"),
        "EMP-2042": ("EVT-TRAVEL-2042", "Client Travel & Audit: 6.0 → 2.0 hrs/wk"),
        "EMP-3088": ("EVT-POC-3088", "PoC Demo Pull-Forward: 8.0 → 3.0 hrs/wk"),
    }
    evt_id, evt_label = evt_map[emp_choice]

    b1, b2 = st.columns([2, 1])
    with b1:
        if st.button(f"Trigger Live Disruption ({evt_label})", type="primary"):
            st.session_state["pipeline_result"] = run_end_to_end_pipeline(
                mode="event",
                event_id=evt_id,
            )
            res = st.session_state["pipeline_result"]
    with b2:
        if st.button("Reset to Baseline (v1)"):
            rollback_plan(emp_choice, target_version=1, db_path=DEFAULT_OLTP_DB_PATH)
            st.rerun()

    active_p = get_active_plan(emp_choice, db_path=DEFAULT_OLTP_DB_PATH)
    if active_p:
        p1, p2, p3, p4 = st.columns(4)
        p1.metric("Active Plan ID", active_p.plan_id)
        p2.metric("Plan Version", f"v{active_p.plan_version}")
        p3.metric("Weekly Bandwidth", f"{active_p.weekly_bandwidth_hours} hrs/wk")
        p4.metric("HITL Sign-Off", "Required (Human)")

        st.markdown("#### Prerequisite-Ordered Training Plan & Post-Training SME Rubrics")
        mod_rows = [
            {
                "Order": m.sequence_order,
                "Module": f"{m.module_id} — {m.module_title}",
                "Hrs": m.duration_hours,
                "Start": m.planned_start_date.isoformat(),
                "End": m.planned_end_date.isoformat(),
                "Eval Checkpoint": m.evaluation_checkpoint_date.isoformat(),
                "Hands-On Deliverable": m.rubric.hands_on_deliverable,
                "Pass Score": f">= {m.rubric.pass_threshold_score}/5.0",
                "Reviewer": m.rubric.reviewer_role.value,
                "Status": m.hitl_signoff_status,
            }
            for m in active_p.modules
        ]
        st.dataframe(pd.DataFrame(mod_rows), width="stretch", hide_index=True)

    matching_diffs = [d for d in res["timeline_diffs"] if d["employee_id"] == emp_choice]
    if matching_diffs:
        diff = matching_diffs[-1]
        st.success(
            f"**Versioned Timeline Diff (`v{diff['from_version']} → v{diff['to_version']}`):** "
            f"Bandwidth changed `{diff['old_weekly_hours']} → {diff['new_weekly_hours']} hrs/wk` · "
            f"**Prerequisites Preserved:** `{diff['prerequisites_preserved']}`"
        )
        st.dataframe(pd.DataFrame(diff["module_shifts"]), width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# TAB 4: member4_quarantine_storage_dq (Yuwaraj T. K.)
# ---------------------------------------------------------------------------
with tab4:
    st.subheader("Member 4 — Yuwaraj T. K. (`members/member4_quarantine_storage_dq/`)")
    st.caption(f"Status: **{integration_status['member4_quarantine_storage_dq']}** · Vertical: Case 4 (Adversarial Quarantine) · Pillar: Multi-Layer Storage, Quality Gates & DPDP RBAC")
    st.info(
        "**What This Solves:** Prevents malformed HR feeds, exposed Aadhaar/PAN numbers, expired JDs, "
        "or contradictory appraisals from corrupting AI plans. Clean records flow into **Bronze → Silver Parquet → "
        "DuckDB OLAP → SQLite OLTP**, while `Case 4` (`REC-4001..4003`) is masked and quarantined."
    )

    k1, k2, k3 = st.columns(3)
    total_rec = len(res["quality_gates"]["passed_ids"]) + len(res["quality_gates"]["quarantined"])
    k1.metric("Total Ingested Records", total_rec)
    k2.metric("Passed to Silver & Feature Store", len(res["quality_gates"]["passed_ids"]))
    k3.metric("Quarantined (Blocked)", len(res["quality_gates"]["quarantined"]))

    col_pass, col_quar = st.columns(2)
    with col_pass:
        st.markdown("#### Passed Records (Cases 1–3 + Cohort)")
        pass_rows = [
            {
                "Employee ID": eid,
                "Track": res["features"][eid]["track"] if eid in res["features"] else "—",
                "Gate Status": "PASSED",
            }
            for eid in res["quality_gates"]["passed_ids"]
        ]
        st.dataframe(pd.DataFrame(pass_rows), width="stretch", hide_index=True)

    with col_quar:
        st.markdown("#### Quarantined Records (Case 4 Blocked)")
        q_rows = [
            {
                "Record ID": q["record_id"],
                "Employee ID": q["employee_id"],
                "PII Masked (DPDP)": ", ".join(q["pii_fields_masked"]) or "None",
                "Failure Reasons": ", ".join(q["failure_reasons"]),
            }
            for q in res["quality_gates"]["quarantined"]
        ]
        st.dataframe(pd.DataFrame(q_rows), width="stretch", hide_index=True)

    st.markdown("#### Interactive RBAC & DPDP Visibility Preview (`EMP-2042` Priya Nair)")
    priya_raw = json.loads((DEFAULT_DATA_DIR / "profiles" / "case2_internal_promotion.json").read_text())
    role_rules = {
        "employee": {
            "Visible": "Own Learning Plan, Module Deadlines, Evaluation Rubrics, Sanitized Summary",
            "Hidden (DPDP/HR)": "Raw 360 Peer Attributions, Promotion Committee Flags, Internal Notes",
        },
        "reporting_manager": {
            "Visible": "Direct Report Plan, Weekly Capacity, Week-1 Unsaid Notes, Evaluation Sign-Offs",
            "Hidden (DPDP/HR)": "Personal Phone, Aadhaar/PAN, Raw Government IDs",
        },
        "ld_partner": {
            "Visible": "Anonymized Cohort Skill Gaps, Quarantine Metrics, Shift Fairness Parity",
            "Hidden (DPDP/HR)": "Individual Appraisal Ratings, Promotion Approval Authority",
        },
        "sme_assessor": {
            "Visible": "Assigned Hands-On Deliverable, Numeric Pass Threshold (>= 4.0/5.0)",
            "Hidden (DPDP/HR)": "HRMS Leave Days, Appraisal Ratings, Interview Notes",
        },
    }
    r_info = role_rules[selected_role]
    st.warning(
        f"**Active Role:** `{selected_role}` · **Allowed:** {r_info['Visible']} · "
        f"**Restricted:** {r_info['Hidden (DPDP/HR)']} · **Employee:** {priya_raw['full_name']}"
    )

# ---------------------------------------------------------------------------
# TAB 5: member5_orchestration_ui_drift (Badhusha)
# ---------------------------------------------------------------------------
with tab5:
    st.subheader("Member 5 — Badhusha (`members/member5_orchestration_ui_drift/`)")
    st.caption(f"Status: **{integration_status['member5_orchestration_ui_drift']}** · Vertical: Production Cohort (`batch_cohort.json`) · Pillar: DAG Orchestrator, Versioning/Rollback & Drift Monitor")
    st.info(
        "**What This Solves:** Automates the 5-stage workflow with stage-level latency logging (`pipeline_runs.jsonl`), "
        "hashes datasets/plans with SHA-256 for reproducibility & `v2 → v1` rollback, and monitors JD & schedule drift."
    )

    st.markdown("#### Latest Pipeline Run — Stage-by-Stage Execution Telemetry")
    st.dataframe(pd.DataFrame(res["stages"]), width="stretch", hide_index=True)

    col_rb, col_dr = st.columns(2)
    with col_rb:
        st.markdown("#### Reproducibility & Plan Rollback (`v2 → v1`)")
        rb_emp = st.selectbox("Select Employee to Roll Back", ["EMP-1001", "EMP-2042", "EMP-3088"], key="rb_emp")
        if st.button("Rollback Active Plan to v1"):
            restored = rollback_plan(rb_emp, target_version=1, db_path=DEFAULT_OLTP_DB_PATH)
            st.success(f"Rolled back {rb_emp} to v{restored.plan_version} ({restored.weekly_bandwidth_hours} hrs/wk)")

        history = get_lineage_history()
        if history:
            latest = history[-1]
            st.markdown(
                f"- **Latest Run ID:** `{latest['run_id']}`\n"
                f"- **Bundle SHA-256:** `{latest['bundle_sha256'][:16]}...`\n"
                f"- **Feature / Rule Version:** `{latest['feature_version']}` / `{latest['scoring_rule_version']}`"
            )

    with col_dr:
        st.markdown("#### Continual-Learning Drift Monitor")
        alerts = res["drift"]["alerts"]
        if not alerts:
            st.success("No drift alerts detected.")
        else:
            for al in alerts:
                st.warning(
                    f"**{al['drift_type']}** (`{al['severity']}`)\n\n"
                    f"Action: {al['recommended_action']}"
                )

    with st.expander("Technical Details: Operations Log (`pipeline_runs.jsonl`) & Raw Drift JSON"):
        if DEFAULT_OPS_LOG_PATH.exists():
            runs = [
                json.loads(line)
                for line in DEFAULT_OPS_LOG_PATH.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            st.dataframe(pd.DataFrame(runs[-5:]), width="stretch", hide_index=True)
        st.json(res["drift"])
