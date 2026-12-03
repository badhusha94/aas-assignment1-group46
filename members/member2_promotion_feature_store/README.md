# OpenSpec · Member 2: Case 2 (Internal Promotion) + Unified Feature Store & Skew/Leakage/Fairness

**Owner:** Member 2 — Navin Balaji S. | **Git Branch:** `feat/member2-promotion-features` | **Demo Slot:** `1:55 – 2:50`  
**Rubric Ownership:** Feature Store & Skew/Leakage Prevention (**20%**) + HITL Promotion Governance

---

## 1. Context & Objective (Why This Matters)
In enterprise ML/AI L&D systems, three silent bugs destroy trust:
1. **Training-Serving Skew:** Offline batch pipelines and online plan APIs compute features slightly differently.
2. **Data Leakage:** Backtesting or feature jobs accidentally consume future post-training scores or promotion outcomes.
3. **Fairness Bias & Auto-Decisions:** Penalizing employees for approved leave/rotational shifts, or letting AI auto-approve promotions.

You own:
1. **The Unified Feature Store & Metadata Registry (`CS3 Fig. M2-18`)** guaranteeing `abs(offline - online) < 1e-6`.
2. **Leakage, Fairness & HITL Guards** enforced before any plan is generated.
3. **End-to-End Trace of Case 2 (`EMP-2042` — Priya Nair)** transitioning from `JD-DE-L2` to `JD-ARCH-L3`.

---

## 2. Scope & Boundaries
- **In Scope (Your Folder Only):** `members/member2_promotion_feature_store/`
  - `leakage_guard.py`
  - `fairness_audit.py`
  - `hitl_guard.py`
  - `feature_transforms.py`
  - `feature_store.py`
  - `feature_registry.json`
  - `case2_e2e_demo.py`
  - `test_member2.py`
- **Out of Scope:** Do not modify `contracts/schemas.py`, `data/`, or other `members/member*` folders.

---

## 3. Inputs & Shared Contracts
- **Contracts (`contracts/schemas.py`):** `EmployeeProfile`, `ScheduleFeed`, `UnstructuredDoc`, `FeatureVector`, `LearningPlan`, `GovernanceRole`
- **Data Files:**
  - `data/profiles/case2_internal_promotion.json` (`EMP-2042`) & `data/profiles/batch_cohort.json` (`EMP-5001..5003` containing `future_*` leakage trap fields)
  - `data/catalogues/job_descriptions.json` (`JD-ARCH-L3`, `JD-DE-L2`, `JD-POC-GENAI`)
  - `data/schedules/hrms_schedule_feeds.json` (contains `rotational_shift_flag` and `approved_leave_days`)

---

## 4. Functional & Interface Specification (Exact Signatures)

### 4.1 `leakage_guard.py`
```python
def strip_future_leakage(
    profile: EmployeeProfile,
    schedule: ScheduleFeed | None = None,
) -> tuple[EmployeeProfile, list[str]]:
```
- Returns a deep-copied `EmployeeProfile` with ALL `future_*` keys removed from `raw_metadata` (e.g., `future_post_training_score`, `future_promotion_outcome`, `future_poc_outcome`), plus the list of stripped key names.
- Validates point-in-time ordering: if `schedule` is provided, asserts `schedule.as_of_timestamp <= profile.as_of_timestamp` (raises `ValueError` on future schedule leakage).

### 4.2 `fairness_audit.py`
```python
def run_fairness_parity_check(
    vectors: list[FeatureVector],
    schedules: dict[str, ScheduleFeed],
) -> dict:
```
- Groups `vectors` into `protected_shift_or_leave` (`rotational_shift_flag == True or approved_leave_days > 0`) vs `regular`.
- Verifies that `rotational_shift_flag` and `approved_leave_days` are listed in `fairness_neutralized_fields` and were **excluded** from `jd_skill_match_score` and `promotion_readiness_gap`.
- Returns `{"regular_count", "shift_or_leave_count", "mean_fitment_regular", "mean_fitment_shift_leave", "parity_gap", "passed"}` (`passed` is `True` when shift/leave flags had zero formula impact).

### 4.3 `hitl_guard.py`
```python
def validate_hitl_action(
    plan: LearningPlan,
    action: str,
    actor_role: GovernanceRole | None,
) -> bool:
```
- Blocks automated HR decisions: if `action in {"AUTO_APPROVE_PROMOTION", "AUTO_FAIL_PROBATION"}` or `actor_role is None` or `actor_role not in {GovernanceRole.MANAGER, GovernanceRole.LD_PARTNER}`, raises `PermissionError("HITL Violation: Human manager/L&D review required; AI never auto-approves promotions or fails probation.")`.

### 4.4 `feature_transforms.py` (Single Source of Truth — Zero Skew)
```python
def compute_features(
    profile: EmployeeProfile,
    target_jd: dict,
    schedule: ScheduleFeed,
    reconciled_docs: list[UnstructuredDoc] | None = None,
) -> FeatureVector:
```
- Calls `strip_future_leakage(profile, schedule)` first.
- Computes:
  - `jd_skill_match_score`: $\frac{\sum \min(\text{emp\_skill}, \text{req\_skill})}{\sum \text{req\_skill}}$ clamped to `[0.0, 1.0]`.
  - `critical_skill_gap_count`: count of required skills where `emp_skill < req_skill - 0.5`.
  - `missing_skills`: required skills where `emp_skill < req_skill - 0.3` **union** reconciled skills from `reconciled_docs` matching this `employee_id`.
  - `interview_or_appraisal_gap_severity`: normalized severity (`0.0–1.0`) from `interview_gaps` and negative `feedback_360_notes` (NEVER using `rotational_shift_flag` or `approved_leave_days`).
  - `week1_unsaid_delta_score`: `> 0.0` when `week1_unsaid_notes` or reconciled `week1_kt_transcript` exist.
  - `promotion_readiness_gap`: `round(1.0 - jd_skill_match_score, 4)` for Promotion track (or weighted gap).
  - `workstack_delta_score` & `ramp_up_urgency_score`: stack mismatch + deadline urgency from `poc_deadline` relative to `as_of_timestamp.date()`.
  - `weekly_available_hours`: `schedule.effective_weekly_hours`.
  - `upcoming_high_load_days`: sum of inclusive day spans in `schedule.high_load_windows`.
  - `fairness_neutralized_fields`: `["rotational_shift_flag", "approved_leave_days"]`.

### 4.5 `feature_store.py` & `feature_registry.json`
```python
def materialize_offline_features(
    vectors: list[FeatureVector],
    output_path: Path | None = None,
) -> Path:

def write_online_features(
    vectors: list[FeatureVector],
    db_path: Path | None = None,
) -> None:

def get_online_features(
    employee_id: str,
    db_path: Path | None = None,
) -> FeatureVector:

def verify_offline_online_parity(
    employee_id: str,
    offline_path: Path | None = None,
    online_db_path: Path | None = None,
) -> dict:
```
- Offline store: `storage/silver/offline_features.parquet` (via `pandas`/`pyarrow`).
- Online store: `storage/oltp/ld_operational.db` table `online_features`.
- `verify_offline_online_parity` returns `{"employee_id", "max_abs_diff", "skew_detected": bool, "checked_fields": list[str]}` where `skew_detected` is `False` iff `max_abs_diff < 1e-6`.

---

## 5. Acceptance Scenarios (Given / When / Then)

- **Scenario 1 — Zero Training-Serving Skew:**  
  **GIVEN** `EMP-1001`, `EMP-2042`, `EMP-3088` computed via `compute_features()` and persisted to Offline Parquet + Online SQLite  
  **WHEN** `verify_offline_online_parity(emp_id)` runs  
  **THEN** `max_abs_diff < 1e-6` and `skew_detected is False`.

- **Scenario 2 — Data Leakage Prevention:**  
  **GIVEN** `batch_cohort.json` records containing `future_post_training_score` and `future_promotion_outcome`  
  **WHEN** `compute_features()` runs  
  **THEN** those keys appear in `FeatureVector.excluded_future_outcome_fields` and never affect any numeric feature.

- **Scenario 3 — HITL & Fairness Guard:**  
  **GIVEN** Priya (`EMP-2042`) promotion plan and cohort shift/leave feeds  
  **WHEN** `validate_hitl_action(plan, "AUTO_APPROVE_PROMOTION", None)` is called  
  **THEN** `PermissionError` is raised; and `run_fairness_parity_check()` confirms `fairness_neutralized_fields` includes shift & leave flags.

---

## 6. Verification & 2-Day Task Checklist
```bash
python3 -m pytest -v members/member2_promotion_feature_store/test_member2.py
```
- **Day 1:** Implement `leakage_guard.py`, `fairness_audit.py`, `hitl_guard.py`, `feature_transforms.py`, `feature_store.py`, `feature_registry.json`, `case2_e2e_demo.py`, `test_member2.py`.
- **Day 2:** Merge PR `feat/member2-promotion-features → main`; write Feature Metadata table + Case 2 section for PDF report; record `1:55–2:50` demo segment.
