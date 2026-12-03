# OpenSpec · Member 3: Case 3 (Work-Stack/PoC Shift) + Prerequisite DAG Plan, Rubric & Schedule Engine

**Owner:** Member 3 — Ghumare Avishkar Rajendra | **Git Branch:** `feat/member3-poc-plan-schedule` | **Demo Slot:** `2:50 – 3:50`  
**Rubric Ownership:** Customised Plan, Evaluation Criteria & Dynamic Schedule Engine (**20%**)

---

## 1. Context & Objective (Why This Matters)
Generating a generic list of courses fails in two ways: (a) advanced modules get scheduled before their prerequisites, and (b) when a release crunch or PoC deadline shift hits, static plans immediately become stale and unrealistic.  
You own:
1. **The Prerequisite-Aware DAG Plan Generator** across all 3 tracks.
2. **The Post-Training Evaluation Rubric Mapper** binding every module to a hands-on deliverable, numeric pass threshold, and designated SME/Manager reviewer (`PENDING_HUMAN_REVIEW`).
3. **The Event-Driven Dynamic Schedule Recalculator** that ingests disruption events (e.g., `6.0 → 1.5 hrs/wk`), updates module dates & checkpoints without breaking prerequisite edges, and persists a **versioned timeline diff (`v1 → v2`)**.
4. **End-to-End Trace of Case 3 (`EMP-3088` — Rohan Kulkarni)** ramping from Java/Spring to a 4-week GenAI RAG PoC.

---

## 2. Scope & Boundaries
- **In Scope (Your Folder Only):** `members/member3_poc_plan_schedule/`
  - `plan_generator.py`
  - `rubric_mapper.py`
  - `schedule_engine.py`
  - `case3_e2e_demo.py`
  - `test_member3.py`
- **Out of Scope:** Do not modify `contracts/schemas.py`, `data/`, or other `members/member*` folders.

---

## 3. Inputs & Shared Contracts
- **Contracts (`contracts/schemas.py`):** `FeatureVector`, `LearningModule`, `EvaluationRubric`, `ModuleScheduleItem`, `LearningPlan`, `ScheduleDisruptionEvent`, `TimelineDiff`
- **Data Files:**
  - `data/catalogues/learning_modules.json` (10 modules with `prerequisites` DAG + `rubric`)
  - `data/schedules/schedule_disruption_events.json` (`EVT-CRUNCH-1001`, `EVT-TRAVEL-2042`, `EVT-POC-3088`)
  - `data/profiles/case3_workstack_poc_shift.json` (`EMP-3088`)

---

## 4. Functional & Interface Specification (Exact Signatures)

### 4.1 `plan_generator.py`
```python
def generate_learning_plan(
    features: FeatureVector,
    modules: list[LearningModule],
    start_date: date | None = None,
) -> LearningPlan:
```
- **Module Selection:** Picks modules from `modules` where `features.track in m.track_tags` AND `set(m.skills_covered) & set(features.missing_skills)` is non-empty, then recursively pulls in all transitive `prerequisites`!
- **Topological Sort (Kahn's Algorithm):** Orders selected modules so every prerequisite `p` strictly precedes any module listing `p` in `prerequisites`. Raises `ValueError` if a cycle exists.
- **Timeline Calculation:** Using `bw = max(0.5, features.weekly_available_hours)`, allocates `days_needed = max(1, math.ceil((m.duration_hours / bw) * 7))` sequentially:
  - `planned_start_date = cursor_date`
  - `planned_end_date = cursor_date + timedelta(days=days_needed)`
  - `evaluation_checkpoint_date = planned_end_date + timedelta(days=2)`
  - Next module starts at `planned_end_date` (or `planned_end_date + 1 day`).
- Sets `plan_version=1`, `hitl_approval_required=True`, and `hitl_signoff_status="PENDING_HUMAN_REVIEW"` on every item.

### 4.2 `rubric_mapper.py`
```python
def format_plan_comparison_table(
    v1_plans: list[LearningPlan],
    v2_plans: list[LearningPlan],
    diffs: list[TimelineDiff],
) -> list[dict]:
```
- Produces structured comparison rows (`employee_id`, `track`, `module_count`, `v1_completion_date`, `v2_completion_date`, `total_shift_days`, `prerequisites_preserved`, `sme_reviewers`) ready for the PDF Report & Streamlit UI.

### 4.3 `schedule_engine.py`
```python
def apply_schedule_disruption(
    plan: LearningPlan,
    event: ScheduleDisruptionEvent,
    modules_catalogue: list[LearningModule],
    db_path: Path | None = None,
) -> tuple[LearningPlan, TimelineDiff]:
```
- Persists `plan` (`v1`) and updated `plan` (`v2`, `plan_version = plan.plan_version + 1`) to SQLite OLTP (`storage/oltp/ld_operational.db`, table `learning_plans`).
- Recalculates module durations for any module overlapping `[event.start_date, event.end_date]` (or subsequent modules):
  - During the disruption window, capacity drops from `plan.weekly_bandwidth_hours` to `event.new_weekly_learning_hours` (e.g., `6.0 → 1.5 hrs/wk`), stretching remaining effort accordingly.
  - Shifts downstream modules forward so **no prerequisite constraint is ever broken** (`prereq.planned_end_date <= dependent.planned_start_date`).
- Computes `TimelineDiff`:
  - `module_shifts`: list of `{"module_id", "old_end_date", "new_end_date", "delta_days", "old_checkpoint", "new_checkpoint"}`
  - `prerequisites_preserved`: verified programmatically against `modules_catalogue`!

### 4.4 `case3_e2e_demo.py`
```python
def run_case3_and_all_disruptions() -> dict:
```
- Generates `v1` plans for Case 1 (`EMP-1001`), Case 2 (`EMP-2042`), and Case 3 (`EMP-3088`), applies `EVT-CRUNCH-1001`, `EVT-TRAVEL-2042`, `EVT-POC-3088`, and returns before/after `v1 → v2` comparisons.

---

## 5. Acceptance Scenarios (Given / When / Then)

- **Scenario 1 — Prerequisite DAG Ordering:**  
  **GIVEN** `EMP-3088` missing `["python", "fastapi", "vector_databases", "rag_evaluation", "llm_rag_governance", "docker_deployment"]`  
  **WHEN** `generate_learning_plan()` runs  
  **THEN** `MOD-POC-01` precedes `MOD-POC-02`, `MOD-GOV-DPDP` precedes `MOD-PRM-02`, and both `MOD-POC-02` & `MOD-PRM-02` precede `MOD-POC-03`.

- **Scenario 2 — Evaluation Rubrics & HITL Attached:**  
  **GIVEN** any generated `LearningPlan`  
  **WHEN** inspecting `plan.modules`  
  **THEN** every item has non-empty `rubric.hands_on_deliverable`, `rubric.pass_threshold_score >= 4.0`, `rubric.reviewer_role`, and `hitl_signoff_status == "PENDING_HUMAN_REVIEW"`.

- **Scenario 3 — Live Disruption Recalculation (`6.0 → 1.5 hrs/wk`):**  
  **GIVEN** Aarav's `v1` plan (`6.0 hrs/wk`) and `EVT-CRUNCH-1001` (`1.5 hrs/wk` for 2 weeks)  
  **WHEN** `apply_schedule_disruption()` executes  
  **THEN** `new_plan.plan_version == 2`, `diff.prerequisites_preserved is True`, module end dates shift later (`delta_days > 0`), and both `v1` and `v2` exist in SQLite OLTP.

---

## 6. Verification & 2-Day Task Checklist
```bash
python3 -m pytest -v members/member3_poc_plan_schedule/test_member3.py
```
- **Day 1:** Implement `plan_generator.py`, `rubric_mapper.py`, `schedule_engine.py`, `case3_e2e_demo.py`, `test_member3.py`.
- **Day 2:** Merge PR `feat/member3-poc-plan-schedule → main`; export Cases 1–3 before/after comparison tables for PDF report; record `2:50–3:50` live crunch demo.
