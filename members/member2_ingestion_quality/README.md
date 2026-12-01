# Member 2: Data Ingestion, Multi-Layer Storage & Quality/Quarantine Gates (30%)

**Git Branch:** `feat/member2-ingestion-dq`  
**Demo Slot:** 0:55 – 1:55

## Responsibilities (Highest Rubric Weight: 30%!)
1. **Multi-Source Ingestion (`ingestion.py`)**:
   - Load 3+1 categories: Employee/role profiles (`data/profiles/`), Learning/JD catalogues (`data/catalogues/`), HRMS schedule feeds (`data/schedules/`), and Adhoc documents (`data/adhoc_docs/`).
   - Implement exponential retries, SHA-256 checksums, and structured ingestion audit logs.
2. **Quality Gates & DPDP PII Scrubbing (`quality_gates.py`, `pii_scrubber.py`)**:
   - Detect & mask Indian/enterprise PII (Aadhaar, PAN, phone, personal email) before Silver/Vector storage.
   - Validate Pydantic schemas, mandatory fields, active JD version (reject `DEPRECATED`), feedback contradictions (high appraisal vs probation-risk gap), missing schedule feeds, and `pii_consent_granted`.
   - Route **Cases 1–3 + Cohort -> PASS**, **Case 4 (`REC-4001`, `REC-4002`, `REC-4003`) -> `storage/quarantine/`** with explicit reason codes!
3. **Unstructured Reconciliation (`doc_reconciler.py`)**:
   - Parse Week-1 unsaid KT transcripts & PoC briefs from `data/adhoc_docs/`, reconcile against formal JDs, and attach source provenance.
4. **Multi-Layer Storage (`storage_layers.py`)**:
   - **Bronze**: Immutable raw JSON (`storage/bronze/`)
   - **Silver**: Cleansed masked Apache Parquet (`storage/silver/` via `pyarrow`)
   - **OLAP**: DuckDB analytical views (`storage/olap/ld_analytics.duckdb`)
   - **Vector/Doc Store**: TF-IDF / Cosine index (`storage/vector/`) over JDs, rubrics, and KT/PoC docs
   - **OLTP**: SQLite transactional tables (`storage/oltp/ld_operational.db`)

## Starter Files to Implement
- `pii_scrubber.py`
- `quality_gates.py`
- `doc_reconciler.py`
- `storage_layers.py`
- `ingestion.py`
- `test_member2.py`
