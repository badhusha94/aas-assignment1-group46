# <= 5-Minute Demo Walkthrough Script (4m 45s Target)

**Launch Commands Before Recording:**
```bash
# Terminal 1: FastAPI backend (optional API verification)
uvicorn members.member5_orchestration_ui_drift.api:app --port 8000

# Terminal 2: Interactive 5-Tab Streamlit Dashboard
streamlit run members/member5_orchestration_ui_drift/streamlit_app.py
```

## Speaker Timestamps
- **0:00 – 0:55 · Kaviya M. (Tab 1 — CONOPS & Onboarding Reconciliation):**
  Show the 3 employee journeys, HITL "must-not-do" boundaries, and Aarav Mehta (`EMP-1001`) Week-1 KT transcript reconciled via the Vector Store (`finops_dp_`, Monday CAB, `cost_center`).
- **0:55 – 1:55 · Yuwaraj T. K. (Tab 2 — Data Quality Gates & DPDP RBAC):**
  Show Cases 1–3 + Cohort passing into Bronze → Silver Parquet → DuckDB OLAP → SQLite OLTP, while Case 4 (`REC-4001..4003`) is quarantined with Aadhaar/PAN/phone masked; toggle the RBAC Persona dropdown.
- **1:55 – 2:50 · Navin Balaji S. (Tab 3 — Unified Feature Store & Fairness):**
  Show Priya Nair (`EMP-2042`) promotion readiness gap, `0.000000` offline/online skew parity, `future_*` leakage stripping, and shift/leave fairness parity.
- **2:50 – 3:50 · Ghumare Avishkar Rajendra (Tab 4 — Plans, Rubrics & Dynamic Schedule):**
  Show prerequisite-ordered plans + SME rubrics across Cases 1–3, then click **"Trigger Live Schedule Disruption (`EVT-CRUNCH-1001`)"** (`6.0 → 1.5 hrs/wk`) to show the instant `v1 → v2` Timeline Diff with prerequisites intact.
- **3:50 – 4:45 · Badhusha (Tab 5 — Orchestration, Versioning & Drift):**
  Show `pipeline_runs.jsonl` stage timings, SHA-256 lineage snapshot, live **`v2 → v1` Rollback**, and Drift Monitor alerts.
