# Member 5: Production Cohort Lead + Orchestrator, Versioning, Drift Monitor & Demo UI

**Branch:** `feat/member5-orchestrator-ui`  
**Demo Slot:** 3:50 – 4:45

## Your T-Shaped Ownership (End-to-End Journey + Architecture Pillar)
- **Vertical Business Journey:** **Batch Cohort & Production Operations (`batch_cohort.json`)** end-to-end (running batch onboarding/promotion sweeps, observing cohort fairness/slippage metrics, and handling live production rollbacks & drift alerts).
- **Shared Architecture Pillar:**
  1. **DAG Orchestrator (`orchestrator.py`)**: Automates `Ingestion & Quality Gates (M4) → Unstructured/Vector Reconciler (M1) → Feature Store (M2) → Plan/Rubric/Schedule Engine (M3)` across Batch, On-Demand, and Event-Driven modes, logging stage telemetry to `storage/ops/pipeline_runs.jsonl`.
  2. **Versioning & Rollback Registry (`version_registry.py`)**: SHA-256 dataset checksums, feature/rule versions, and `rollback_plan(employee_id, target_version)` (`v2 → v1`).
  3. **Drift Monitor & Prometheus Metrics (`drift_monitor.py`)**: Detects JD drift, promotion bar shifts, and recurring >30% schedule slippage; exposes `/metrics`.
  4. **FastAPI + Streamlit Demo App (`api.py`, `streamlit_app.py`)** + **PDF Report Coordination**.

## Files to Implement
- `version_registry.py`, `drift_monitor.py`, `orchestrator.py`
- `api.py`, `streamlit_app.py`
- `test_member5.py`
