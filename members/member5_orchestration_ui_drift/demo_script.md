# <= 5-Minute Demo Walkthrough Script (4m 45s Target)

**Launch Commands Before Recording:**
```bash
# Terminal 1: FastAPI backend (optional API verification)
uvicorn members.member5_orchestration_ui_drift.api:app --port 8000

# Terminal 2: Interactive 5-Tab Streamlit Dashboard
streamlit run members/member5_orchestration_ui_drift/streamlit_app.py
```

## Speaker Timestamps
- **0:00 – 0:55 · Member 1 (Tab 1 — Onboarding & CONOPS):**
  Show the 3 journeys, "must-not-do" HITL boundaries, and Aarav Mehta (`EMP-1001`) Week-1 KT transcript reconciled via the Vector Store (`finops_dp_`, Monday CAB, `cost_center`).
- **0:55 – 1:55 · Member 4 (Tab 2 — Quality Gates, Storage & DPDP RBAC):**
  Show Cases 1–3 + Cohort passing into Bronze → Silver Parquet → DuckDB OLAP → SQLite OLTP, while Case 4 (`REC-4001..4003`) is quarantined with Aadhaar/PAN/phone masked; toggle the RBAC Persona dropdown.
- **1:55 – 2:50 · Member 2 (Tab 3 — Feature Store & Promotion Case 2):**
  Show Priya Nair (`EMP-2042`) readiness gap, `0.000000` offline/online skew parity, `future_*` leakage stripping, and shift/leave fairness parity.
- **2:50 – 3:50 · Member 3 (Tab 4 — Plans, Rubrics & Live Schedule Disruption):**
  Show prerequisite-ordered plans + SME rubrics across Cases 1–3, then click **"Trigger Live Schedule Disruption (`EVT-CRUNCH-1001`)"** (`6.0 → 1.5 hrs/wk`) to show the instant `v1 → v2` Timeline Diff with prerequisites intact.
- **3:50 – 4:45 · Member 5 (Tab 5 — Cohort Ops, Lineage, Rollback & Drift):**
  Show `pipeline_runs.jsonl` stage timings, SHA-256 lineage snapshot, live **`v2 → v1` Rollback**, and Drift Monitor alerts.
