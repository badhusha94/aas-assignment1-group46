# Member 5: Versioning, Pipeline Orchestration, Drift Monitoring, Demo UI & Report (15%)

**Git Branch:** `feat/member5-orchestrator-ui`  
**Demo Slot:** 3:50 – 4:45

## Responsibilities
1. **End-to-End DAG Orchestrator (`orchestrator.py`)**:
   - Automate `Ingestion -> Quality Gates -> Feature Store -> Plan & Evaluation Generation -> Schedule Event Listener` supporting Batch, On-Demand, and Event-Driven modes.
   - Log stage durations, statuses, retries, and counts into Pipeline Operations Store (`storage/ops/pipeline_runs.jsonl`).
2. **Versioning & Rollback Registry (`version_registry.py`)**:
   - Version datasets (SHA-256), feature definitions (`v1.0.0`), scoring/rubric rules, and generated plans (`v1`, `v2`), with `rollback_plan(employee_id, target_version)`.
3. **Drift Monitor & Prometheus Metrics (`drift_monitor.py`)**:
   - Detect JD skill drift, promotion bar shifts, new tech stack emergence, and recurring schedule slippage (>30% timeline stretch); expose `/metrics`.
4. **FastAPI + Streamlit Demo UI (`api.py`, `streamlit_app.py`)**:
   - Interactive dashboard for the <=5 min video: Persona RBAC switcher, Pass vs Quarantine Gate viewer, Feature Store parity/leakage/fairness panel, Plans & Rubrics for Cases 1–3, Live Disruption Event button (`v1 -> v2` diff), and Ops/Drift monitor.
5. **Final Report & Demo Coordination (`report_outline.md`, `demo_script.md`)**:
   - Assemble the Architecture & Pipeline PDF Report (<=8 MB bundle) with all team outputs.

## Starter Files to Implement
- `version_registry.py`
- `drift_monitor.py`
- `orchestrator.py`
- `api.py`
- `streamlit_app.py`
- `test_member5.py`
