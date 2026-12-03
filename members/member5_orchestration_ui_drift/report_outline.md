# Architecture & Pipeline Report Assembly Outline (PDF Target <= 8 MB Bundle)

## Section Mapping Across All 5 Contributors (Group 46)
1. **Section 1 — Concept of Operations (CONOPS) & Problem Framing (Kaviya M. · 15%)**
   - Source: `members/member1_onboarding_conops/conops_spec.md`, `metrics_spec.json`, `member1_report_section.md`
   - Includes: 3 journeys, 4 personas, HITL & "must-not-do" boundaries, structured vs. unstructured mapping, Batch/On-Demand/Event-Driven run modes, Business/ML/NFR metrics table.
2. **Section 2 — Data Ingestion, Multi-Layer Storage & DPDP Governance (Yuwaraj T. K. + Kaviya M. · 30%)**
   - Source: `members/member4_quarantine_storage_dq/` + `members/member1_onboarding_conops/doc_reconciler.py`
   - Includes: Bronze → Silver Parquet → DuckDB OLAP → TF-IDF Vector Store → SQLite OLTP diagram, Week-1 unsaid & PoC reconciliation with provenance, Pass vs. Quarantine proof (`REC-4001..4003`), India DPDP PII masking & 4-role RBAC matrix.
3. **Section 3 — Unified Feature Store & Skew/Leakage/Fairness Prevention (Navin Balaji S. · 20%)**
   - Source: `members/member2_promotion_feature_store/`
   - Includes: Feature Metadata Table (names, sources, formulas, skew/leakage/fairness guards), offline Parquet vs. online SQLite parity proof (`max_abs_diff < 1e-6`), `future_*` leakage stripping, shift/leave fairness parity.
4. **Section 4 — Customised Plan, Evaluation Rubrics & Event-Driven Schedule Engine (Ghumare Avishkar Rajendra · 20%)**
   - Source: `members/member3_poc_plan_schedule/`
   - Includes: Prerequisite DAG topological sort, SME evaluation rubrics (`>= 4.0/5.0`, `PENDING_HUMAN_REVIEW`), and **Before vs. After (`v1 → v2`)** sample comparison tables across Cases 1–3 (`EMP-1001`, `EMP-2042`, `EMP-3088`).
5. **Section 5 — Versioning, Orchestration, Drift Monitoring & Tool Trade-Offs (Badhusha · 15%)**
   - Source: `members/member5_orchestration_ui_drift/`
   - Includes: End-to-end DAG execution telemetry (`storage/ops/pipeline_runs.jsonl`), SHA-256 dataset/feature/plan lineage + `v2 → v1` rollback, JD/promotion/slippage drift triggers, Prometheus `/metrics`, and Prototype vs. Enterprise Tool Justification table (`CS1–CS3`).
