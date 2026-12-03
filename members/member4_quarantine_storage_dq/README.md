# OpenSpec · Member 4: Case 4 (Adversarial Quarantine) + Multi-Layer Storage, Quality Gates & DPDP/RBAC

**Owner:** Member 4 — Yuwaraj T. K. | **Git Branch:** `feat/member4-quarantine-storage-dq` | **Demo Slot:** `0:55 – 1:55`  
**Rubric Ownership:** Data Pipeline, Multi-Layer Storage, Quality Gates & DPDP Controls (**30% — Highest Weight!**)

---

## 1. Context & Objective (Why This Matters)
Garbage or unmasked PII entering an AI talent pipeline causes corrupted recommendations, broken fairness metrics, and severe India DPDP Act compliance violations.  
You play the **"Data Guardian / Red-Team Lead"** owning:
1. **Automated DPDP PII Scrubber & 4-Persona RBAC Policy Filter.**
2. **Quality & Quarantine Gates** proving clean inputs pass while malformed/contradictory/non-consented records (`Case 4`) are cleanly quarantined.
3. **Multi-Layer Storage Backbone** (Bronze Raw JSON → Silver Parquet → DuckDB OLAP → SQLite OLTP) + Retry-Safe Ingestion.

---

## 2. Scope & Boundaries
- **In Scope (Your Folder Only):** `members/member4_quarantine_storage_dq/`
  - `pii_scrubber.py`
  - `rbac_policy.py`
  - `quality_gates.py`
  - `storage_layers.py`
  - `ingestion.py`
  - `case4_quarantine_demo.py`
  - `test_member4.py`
- **Out of Scope:** Do not modify `contracts/schemas.py`, `data/`, or other `members/member*` folders.

---

## 3. Inputs & Shared Contracts
- **Contracts (`contracts/schemas.py`):** `EmployeeProfile`, `ScheduleFeed`, `QualityGateResult`, `QualityStatus`, `GovernanceRole`, `AuditLogEntry`
- **Data Files:**
  - `data/profiles/case1_newhire_onboarding.json`, `case2_internal_promotion.json`, `case3_workstack_poc_shift.json`, `batch_cohort.json` (Valid)
  - `data/profiles/case4_malformed_quarantine.json` (`REC-4001`, `REC-4002`, `REC-4003` — Malformed)
  - `data/catalogues/job_descriptions.json` & `data/schedules/hrms_schedule_feeds.json`

---

## 4. Functional & Interface Specification (Exact Signatures)

### 4.1 `pii_scrubber.py`
```python
def scrub_text(text: str) -> tuple[str, list[str]]:
def scrub_profile_pii(profile: EmployeeProfile) -> tuple[EmployeeProfile, list[str]]:
```
- Regex patterns to detect & mask:
  - **Aadhaar:** `\b\d{4}[-\s]?\d{4}[-\s]?\d{4}\b` → `[MASKED_AADHAAR]`
  - **PAN:** `\b[A-Z]{5}\d{4}[A-Z]\b` → `[MASKED_PAN]`
  - **Phone:** `(?:\+91[-\s]?)?[6-9]\d{4}[-\s]?\d{5}\b` (and general `\+?\d[\d\s-]{8,14}\d`) → `[MASKED_PHONE]`
  - **Email:** `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}` → `[MASKED_EMAIL]`
- Scans `resume_summary`, `week1_unsaid_notes`, `feedback_360_notes`, `poc_brief_text`, returning `(masked_profile, sorted_unique_pii_types)`.

### 4.2 `rbac_policy.py`
```python
def filter_for_role(payload: dict, role: GovernanceRole) -> dict:
```
- Enforces India DPDP Act & HR Governance visibility:
  - `GovernanceRole.EMPLOYEE`: strips `feedback_360_notes`, `interview_positives`, `interview_gaps`, `raw_metadata`.
  - `GovernanceRole.MANAGER`: keeps plan, capacity, Week-1 unsaid notes; strips raw contact/government IDs and `raw_metadata.future_*`.
  - `GovernanceRole.LD_PARTNER`: masks `full_name` → `REDACTED_<employee_id>` for cohort views; strips `appraisal_ratings`.
  - `GovernanceRole.SME_ASSESSOR`: strips `appraisal_ratings`, `interview_positives`, `interview_gaps`, `approved_leave_days`, `rotational_shift_flag`.

### 4.3 `quality_gates.py`
```python
def evaluate_quality_gate(
    profile: EmployeeProfile,
    active_jds: dict[str, dict],
    schedule_employee_ids: set[str],
    quarantine_dir: Path | None = None,
) -> QualityGateResult:
```
- Executes 5 deterministic validation checks (after scrubbing PII):
  1. `DPDP_CONSENT`: `profile.pii_consent_granted is True` (fails `REC-4003`)
  2. `MANDATORY_FIELDS`: non-empty `target_jd_id`, non-null `target_jd_version`, non-empty `skills` (fails `REC-4001`, `REC-4003`)
  3. `ACTIVE_JD_VERSION`: `(target_jd_id, target_jd_version)` exists in `active_jds` with `status == "ACTIVE"` (fails `REC-4002` `v2024.0-DEPRECATED`)
  4. `FEEDBACK_CONTRADICTION`: flags conflict if `appraisal_ratings` mean $\ge 4.5$ AND any note/gap contains `"probation risk"`, `"fails basic"`, or `"do not recommend"` (fails `REC-4002`)
  5. `SCHEDULE_FEED_PRESENT`: `profile.employee_id in schedule_employee_ids` (fails `REC-4002` `EMP-9902`)
- If **any** check fails → `status = QualityStatus.QUARANTINED`, writes masked JSON + `failure_reasons` to `storage/quarantine/<record_id>.json`, and sets `cleaned_profile=None`.
- If all pass → `PASSED_WITH_MASKING` (if PII masked) or `PASSED`, with `cleaned_profile` populated.

### 4.4 `storage_layers.py` & `ingestion.py`
```python
def write_bronze(raw_records: list[dict], source_name: str, bronze_dir: Path | None = None) -> Path:
def write_silver_parquet(profiles: list[EmployeeProfile], silver_path: Path | None = None) -> Path:
def refresh_olap_duckdb(silver_path: Path | None = None, duckdb_path: Path | None = None) -> dict:
def write_oltp_records(gate_results: list[QualityGateResult], db_path: Path | None = None) -> None:
def run_ingestion_pipeline(data_dir: Path | None = None) -> dict:
```
- `write_bronze`: persists raw immutable JSON + SHA-256 checksum + timestamp to `storage/bronze/`.
- `write_silver_parquet`: writes validated, masked `EmployeeProfile` rows to `storage/silver/cleansed_profiles.parquet` via `pyarrow`.
- `refresh_olap_duckdb`: builds DuckDB table/view in `storage/olap/ld_analytics.duckdb` over Silver Parquet and returns cohort summary counts.
- `write_oltp_records`: persists `employees_active` & `quality_gate_audit` to `storage/oltp/ld_operational.db`.
- `run_ingestion_pipeline`: wraps connectors with retry logic (up to 3 attempts), emits `AuditLogEntry` records, and returns `{"passed": list[EmployeeProfile], "quarantined": list[QualityGateResult], "summary": dict}`.

---

## 5. Acceptance Scenarios (Given / When / Then)

- **Scenario 1 — Valid Cases Pass into Multi-Layer Storage:**  
  **GIVEN** Cases 1–3 + `batch_cohort.json`  
  **WHEN** `run_ingestion_pipeline()` runs  
  **THEN** all 6 valid profiles pass into Bronze JSON, `storage/silver/cleansed_profiles.parquet`, `storage/olap/ld_analytics.duckdb`, and `storage/oltp/ld_operational.db`.

- **Scenario 2 — Case 4 Adversarial Quarantine & PII Masking:**  
  **GIVEN** `case4_malformed_quarantine.json` (`REC-4001`, `REC-4002`, `REC-4003`)  
  **WHEN** `run_ingestion_pipeline()` runs  
  **THEN** all 3 receive `QualityStatus.QUARANTINED`, `storage/quarantine/REC-4001.json` contains `[MASKED_AADHAAR]`, `[MASKED_PAN]`, `[MASKED_PHONE]`, `[MASKED_EMAIL]`, and none enter Silver Parquet.

- **Scenario 3 — RBAC Role Isolation:**  
  **GIVEN** a profile dict  
  **WHEN** `filter_for_role(payload, GovernanceRole.EMPLOYEE)` vs `GovernanceRole.SME_ASSESSOR` runs  
  **THEN** Employee cannot see raw `feedback_360_notes` and SME cannot see `appraisal_ratings` or leave flags.

---

## 6. Verification & 2-Day Task Checklist
```bash
python3 -m pytest -v members/member4_quarantine_storage_dq/test_member4.py
```
- **Day 1:** Implement `pii_scrubber.py`, `rbac_policy.py`, `quality_gates.py`, `storage_layers.py`, `ingestion.py`, `case4_quarantine_demo.py`, `test_member4.py`.
- **Day 2:** Merge PR `feat/member4-quarantine-storage-dq → main`; author Storage Diagram + DPDP/Quality Gate table for PDF report; record `0:55–1:55` demo segment.
