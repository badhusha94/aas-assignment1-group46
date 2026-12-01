# Member 4: Adversarial Quarantine Lead + Multi-Layer Storage, Quality Gates & DPDP/RBAC

**Branch:** `feat/member4-quarantine-storage-dq`  
**Demo Slot:** 0:55 – 1:55

## Your T-Shaped Ownership (End-to-End Journey + Architecture Pillar)
- **Vertical Business Journey:** **Case 4 — Adversarial / Malformed Quarantine (`EMP-9901`, `EMP-9902`, `EMP-9903`)** end-to-end (proving our pipeline detects and blocks exposed Aadhaar/PAN/phone/email PII, missing/deprecated JD versions, appraisal-vs-probation contradictions, missing HRMS feeds, and missing DPDP consent).
- **Shared Architecture Pillar:**
  1. **DPDP PII Scrubber & RBAC Policy (`pii_scrubber.py`, `rbac_policy.py`)**: Regex/heuristic masking (`[MASKED_AADHAAR]`, `[MASKED_PAN]`, `[MASKED_PHONE]`, `[MASKED_EMAIL]`) + field-level visibility filters across all 4 `GovernanceRole` personas.
  2. **Quality & Quarantine Gates (`quality_gates.py`)**: Routes Cases 1–3 + Cohort to `PASSED`/`PASSED_WITH_MASKING` and Case 4 to `storage/quarantine/` with structured failure codes.
  3. **Multi-Layer Storage Backbone (`storage_layers.py`, `ingestion.py`)**: Bronze (Raw JSON + SHA-256) → Silver (PyArrow Parquet) → OLAP (DuckDB) → OLTP (SQLite/SQLAlchemy), with retries & audit logs.

## Files to Implement
- `pii_scrubber.py`, `rbac_policy.py`, `quality_gates.py`
- `storage_layers.py`, `ingestion.py`
- `case4_quarantine_demo.py`
- `test_member4.py`
