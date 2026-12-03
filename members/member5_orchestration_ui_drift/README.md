# OpenSpec · Member 5: Production Cohort + Orchestrator, Versioning, Drift Monitor & Demo UI

**Owner:** Member 5 — Badhusha | **Git Branch:** `feat/member5-orchestrator-ui` | **Demo Slot:** `3:50 – 4:45`  
**Rubric Ownership:** Versioning, Observability & Pipeline Orchestration (**15%**) + Integration, UI & Final PDF Report

---

## 1. Context & Objective (Why This Matters)
Even great data gates, feature stores, and schedulers fail in production if runs aren't automated, reproducible, observable, and monitored for drift.  
You own:
1. **The End-to-End DAG Orchestrator & Pipeline Operations Store (`CS3 Fig. M2-20`)** chaining M4 → M1 → M2 → M3 across Batch, On-Demand, and Event-Driven modes.
2. **Dataset/Feature/Rule/Plan Versioning & Rollback Registry (`v2 → v1`)**.
3. **Drift Monitor & Prometheus `/metrics`** tracking JD skill drift, promotion bar shifts, and recurring schedule slippage ($> 30\%$).
4. **FastAPI + 5-Tab Streamlit Demo UI** & **Final PDF Report Assembly** (staying $\le 8\text{ MB}$ bundle or shared Drive link).

---

## 2. Scope & Boundaries
- **In Scope (Your Folder Only):** `members/member5_orchestration_ui_drift/`
  - `version_registry.py`
  - `drift_monitor.py`
  - `orchestrator.py`
  - `api.py`
  - `streamlit_app.py`
  - `report_outline.md` & `demo_script.md`
  - `test_member5.py`
- **Integration Role (Day 2 Morning):** After Members 1–4 merge into `main`, wire their exact functions (listed in their OpenSpec READMEs) into `orchestrator.py`, `api.py`, and `streamlit_app.py`.

---

## 3. Inputs & Shared Contracts
- **Contracts (`contracts/schemas.py`):** All shared models (`EmployeeProfile`, `QualityGateResult`, `FeatureVector`, `LearningPlan`, `TimelineDiff`, `AuditLogEntry`)
- **Runtime Stores Consumed/Updated:**
  - `storage/ops/pipeline_runs.jsonl` (stage-level logs)
  - `storage/ops/version_registry.json` (SHA-256 lineage manifests)
  - `storage/oltp/ld_operational.db` (plan rollback reads)

---

## 4. Functional & Interface Specification (Exact Signatures)

### 4.1 `version_registry.py`
```python
def compute_dataset_checksums(data_dir: Path | None = None) -> dict[str, str]:
def record_lineage_snapshot(
    run_id: str,
    dataset_hashes: dict[str, str],
    feature_version: str,
    scoring_rule_version: str,
    plan_versions: dict[str, int],
    registry_path: Path | None = None,
) -> dict:

def rollback_plan(
    employee_id: str,
    target_version: int,
    db_path: Path | None = None,
) -> LearningPlan:
```
- Computes SHA-256 for every JSON/MD/TXT file under `data/`.
- Persists lineage snapshots to `storage/ops/version_registry.json`.
- `rollback_plan()` fetches the requested historical `LearningPlan` version (e.g., `v1`) from SQLite OLTP (`learning_plans`) and sets it active.

### 4.2 `drift_monitor.py`
```python
def evaluate_drift(
    jds: list[dict],
    modules: list[LearningModule],
    diffs: list[TimelineDiff],
    promotion_bar_baseline: float = 4.0,
) -> dict:
```
- Detects 3 drift conditions:
  1. **JD / Tech Stack Drift:** skills in `jds` not covered by any active `LearningModule`.
  2. **Promotion Bar Shift:** `mean(JD-ARCH-L3 required_skills) > promotion_bar_baseline + 0.25`.
  3. **Schedule Slippage Drift:** any `TimelineDiff` where average `delta_days / max(1, baseline_days) > 0.30`.
- Emits Prometheus metrics (`pipeline_runs_total`, `quality_gate_quarantined_total`, `schedule_recalc_latency_seconds`, `drift_alerts_total`).

### 4.3 `orchestrator.py`
```python
def run_end_to_end_pipeline(
    mode: str = "batch",
    employee_id: str | None = None,
    event_id: str | None = None,
) -> dict:
```
- Chains 5 stages with retry wrapper & stage timing (`ms`):
  1. `Stage 1: Ingestion & Quality Gates` (M4)
  2. `Stage 2: Unstructured KT & Vector Store` (M1)
  3. `Stage 3: Unified Feature Store & Parity Check` (M2)
  4. `Stage 4: Plan, Rubric & Event Schedule Engine` (M3)
  5. `Stage 5: Lineage Versioning & Drift Evaluation` (M5)
- Appends structured JSONL run telemetry to `storage/ops/pipeline_runs.jsonl`.
- CLI entrypoint:
  ```bash
  python3 -m members.member5_orchestration_ui_drift.orchestrator --mode batch
  python3 -m members.member5_orchestration_ui_drift.orchestrator --mode event --event-id EVT-CRUNCH-1001
  ```

### 4.4 `api.py` & `streamlit_app.py`
- **FastAPI (`api.py`):** `/health`, `/run/pipeline`, `/quality-gates`, `/features/{employee_id}`, `/plans/{employee_id}`, `/events/schedule-disruption`, `/ops/lineage`, `/metrics`.
- **Streamlit (`streamlit_app.py`):** 5-Tab Demo Dashboard mapped 1-to-1 to the 5-minute video storyboard:
  1. *Tab 1 (M1):* CONOPS, Case 1 Aarav Onboarding & Week-1 Vector KT Reconciliation
  2. *Tab 2 (M4):* Multi-Layer Storage, Pass vs Quarantine Gate (Case 4) & RBAC Persona Switcher
  3. *Tab 3 (M2):* Case 2 Priya Promotion, Offline/Online Parity (`0.0` skew), Leakage & Fairness Audit
  4. *Tab 4 (M3):* Case 3 Rohan PoC, Plans & SME Rubrics, Live Crunch Button (`6.0 → 1.5 hrs/wk` `v1 → v2` Diff)
  5. *Tab 5 (M5):* Cohort Orchestrator Logs, SHA-256 Lineage + `v2 → v1` Rollback & Drift Alerts

---

## 5. Acceptance Scenarios (Given / When / Then)

- **Scenario 1 — End-to-End Orchestrator Run & Telemetry:**  
  **GIVEN** valid & malformed synthetic datasets in `data/`  
  **WHEN** `run_end_to_end_pipeline(mode="batch")` executes  
  **THEN** all 5 stages log duration & status into `storage/ops/pipeline_runs.jsonl` and `version_registry.json` captures dataset SHA-256 hashes.

- **Scenario 2 — Plan Rollback (`v2 → v1`):**  
  **GIVEN** `EMP-1001` has `v1` and `v2` stored in SQLite OLTP  
  **WHEN** `rollback_plan("EMP-1001", target_version=1)` runs  
  **THEN** `LearningPlan` with `plan_version == 1` and original `6.0 hrs/wk` dates is returned cleanly.

- **Scenario 3 — Drift Alert on Schedule Slippage:**  
  **GIVEN** a `TimelineDiff` with $> 30\%$ timeline expansion  
  **WHEN** `evaluate_drift(...)` runs  
  **THEN** `slippage_drift_detected is True` and `drift_alerts` contains an actionable retraining/capacity recommendation.

---

## 6. Verification & 2-Day Task Checklist
```bash
python3 -m pytest -v members/member5_orchestration_ui_drift/test_member5.py
```
- **Day 1:** Build `version_registry.py`, `drift_monitor.py`, `orchestrator.py` (with adapter hooks), `api.py`, `streamlit_app.py`, `test_member5.py`.
- **Day 2:** Merge all 5 PRs into `main`, wire live M1–M4 functions, run full pipeline, assemble PDF Report ($\le 8\text{ MB}$ bundle or shared Drive), record `3:50–4:45` demo segment.
