# Member 1 Architecture & CONOPS Report Section
**AIML ZG509 (Architecting AI Systems) — Assignment I**  
**Owner:** Member 1 (`feat/member1-onboarding-conops`) — Case 1 Onboarding E2E + CONOPS & Unstructured KT / Vector Reconciler  

---

## 1. Concept of Operations (CONOPS) & Problem Framing (`15%` Rubric Weight)

### 1.1 Business Problem & Three Employee Journeys
Static L&D catalogues fail because formal Job Descriptions (JDs) omit tacit operational norms discovered in Week-1 Knowledge Transfer (e.g., `finops_dp_` DAG naming, `cost_center` tagging, Monday CAB release sign-offs) and break when release crunches reduce study time. Our system aligns three journeys on shared contracts (`contracts/schemas.py`):

| Journey Track (`JourneyTrack`) | Case Study | Target JD | Unstructured Input | Core Goal |
|---|---|---|---|---|
| **New-Hire Onboarding** (`onboarding`) | `EMP-1001` Aarav Mehta | `JD-DE-L2` | `week1_kt_transcript_emp1001.md` | Reconcile Week-1 "unsaid" rules with JD/interview gaps, sequence `MOD-GOV-DPDP` → `MOD-ONB-01..03`, and absorb `EVT-CRUNCH-1001` (`6.0 → 1.5 hrs/wk`) |
| **Internal Promotion** (`promotion`) | `EMP-2042` | `JD-STAFF-ARCH-L4` | `promotion_360_meeting_note_emp2042.txt` | Extract 360 panel expectations (`ADR`, `FinOps DR`, `LLM Governance`) with rubric-backed evidence for human review |
| **Work-Stack / PoC Shift** (`poc_shift`) | `EMP-3088` | `JD-AI-POC-L3` | `poc_architecture_brief_emp3088.md` | Capture PoC stack deltas (`FastAPI`, `Vector DB`, `RAG Evaluation`, RBAC) for rapid ramp-up |

### 1.2 Personas, Human-in-the-Loop (HITL) Posture & "Must-Not-Do" Boundaries

| Governance Role (`GovernanceRole`) | Responsibility | HITL Control Point |
|---|---|---|
| `employee` | Consumes time-boxed weekly plan, views source rationale, flags workload conflicts/leave | Requests schedule adjustments without penalty |
| `reporting_manager` | Reviews gap deltas, approves crunch-adjusted schedules (`EVT-CRUNCH-1001`), owns probation/promotion | Mandatory sign-off on timeline changes & readiness |
| `ld_partner` | Curates module catalogues, audits JD-to-KT drift, tracks fairness parity & DPDP compliance | Approves catalogue updates & cohort audits |
| `sme_assessor` | Grades practical labs, ADRs, FinOps DR drills, and PoC rubrics | Sole authority on rubric pass/fail |

**Explicit "Must-Not-Do" System Boundaries:**
1. **Never auto-approve promotions:** AI synthesizes 360 evidence; `reporting_manager` + `sme_assessor` hold final authority.
2. **Never fail probation:** Output is strictly developmental and never triggers probation failure.
3. **Never index raw PII:** Emails and phone numbers are masked (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`) before entering `storage/vector/`.
4. **Never penalize approved leave or rotational/crunch shifts:** Events like `EVT-CRUNCH-1001` rescale timelines fairly (`parity diff <= 0.05`) without lowering competency scores.

### 1.3 System Run Modes & Operational Constraints
- **Batch Mode:** Nightly catalogue refresh, PII-safe document ingestion, and deterministic `storage/vector/` TF-IDF rebuilds (`< 15 min`).
- **On-Demand Mode:** Interactive `retrieve_similar_docs()` queries and per-employee gap/rubric inspection (`< 2 s`).
- **Event-Driven Mode:** Webhook listener for schedule disruptions (`EVT-CRUNCH-1001`: `6.0 → 1.5 hrs/wk`), recomputing weekly plans in **`< 500 ms`** (`0.051 ms` observed) while keeping mandatory governance (`MOD-GOV-DPDP`) intact.

### 1.4 Stakeholder & Pipeline Architecture Diagram

```mermaid
flowchart LR
    A["Adhoc Docs (KT / PoC / 360 Notes)"] --> B["doc_reconciler.py: PII Redaction + Rule/Skill Extraction"]
    C["JD & Learning Module Catalogues"] --> D["vector_store.py: Deterministic TF-IDF Index (storage/vector/)"]
    B --> D
    B --> E["UnstructuredDoc (reconciled_jd_id + provenance)"]
    F["EmployeeProfile + EVT-CRUNCH-1001"] --> G["case1_e2e_demo.py: Pathway + Dynamic Schedule"]
    D --> G
    E --> G
    G --> H["HITL Review (reporting_manager & sme_assessor)"]
```

### 1.5 Data Source Mapping (Structured vs. Unstructured)

| Data Source | Format | Examples | Target Contract / Store |
|---|---|---|---|
| Job Descriptions | Structured JSON | `data/catalogues/job_descriptions.json` | Vector Store + JD Reconciler |
| Learning & Rubric Catalogue | Structured JSON | `data/catalogues/learning_modules.json` | Vector Store + Pathway Engine |
| HRMS Profile & Crunch Events | Structured JSON | `data/profiles/case1_newhire_onboarding.json` | `EmployeeProfile` |
| Week-1 KT Transcript | Unstructured Markdown | `data/adhoc_docs/week1_kt_transcript_emp1001.md` | `UnstructuredDoc` → Vector Store |
| PoC Architecture Brief | Semi-Structured Markdown | `data/adhoc_docs/poc_architecture_brief_emp3088.md` | `UnstructuredDoc` → Vector Store |
| Promotion 360 Note | Unstructured Text | `data/adhoc_docs/promotion_360_meeting_note_emp2042.txt` | `UnstructuredDoc` → Vector Store |

### 1.6 Measurable Success Metrics (`metrics_spec.json`)

| Category | Metric | Target Threshold |
|---|---|---|
| Business | `plan_relevance` | `>= 0.85` (85%) |
| Business | `skill_lift` | `>= +1.0` rubric points |
| ML / AI | `rubric_clarity` | `>= 4.2 / 5.0` |
| ML / AI | `jd_reconciliation_precision_at_3` | `>= 0.90` |
| ML / AI (Fairness) | `shift_leave_fairness_parity_diff` | `<= 0.05` |
| NFR (Latency) | `schedule_update_latency_ms` | `< 500 ms` (`0.051 ms` observed) |
| NFR (Governance) | `auditability` | `== 1.0` (100% provenance & logs) |
| NFR (DPDP Privacy) | `pii_leakage_rate` | `== 0.0` (0% raw PII in vector index) |

---

## 2. Unstructured Document Reconciliation & Vector Store (`CS3`)

### 2.1 Parsing, Provenance & DPDP Privacy Controls (`doc_reconciler.py`)
1. **DPDP PII Scrubbing Before Storage:** Regex patterns mask emails and phone numbers (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`) prior to skill extraction or vector indexing.
2. **Lineage & Provenance:** Each parsed file becomes a Pydantic `UnstructuredDoc` preserving `doc_id`, `source_file`, `source_system` (e.g., `Teams KT Recording / Confluence Notes`), and `captured_at` (`2026-12-08T11:30:00Z`).
3. **Rule Extraction & JD Reconciliation:** Deterministic pattern rules extract tacit operational requirements (`finops_dp_`, Monday CAB release sign-off, `cost_center` FinOps tagging → `week1_unsaid_ops`) and score each document against `job_descriptions.json` via TF-IDF cosine similarity + skill/track alignment.

### 2.2 Tool Choices & Architectural Trade-offs

| Decision Area | Chosen Approach | Alternatives Considered | Why Chosen (Trade-offs) |
|---|---|---|---|
| **Vector Indexing** | `scikit-learn` TF-IDF (`ngram_range=(1,2)`, `l2`) + `joblib` persistence (`storage/vector/`) | Dense neural embeddings + FAISS / ChromaDB | Zero external API/GPU dependency, 100% deterministic across runs, exact token matching for codes (`finops_dp_`, `cost_center`, `JD-DE-L2`), and lightweight (`58 KB` index). Trade-off: lower semantic paraphrase recall vs. dense embeddings. |
| **Schema Contracts** | Pydantic v2 (`contracts/schemas.py`) | Plain Python `dict` / `dataclasses` | Runtime validation at ingestion boundaries prevents malformed profiles/docs from entering downstream feature or plan stages. |
| **PII Masking** | Regex pre-redaction prior to indexing | Post-retrieval filtering | Prevents raw PII from ever being persisted in `tfidf_index.joblib` or `corpus_metadata.json` (`pii_leakage_rate == 0.0`). |

---

## 3. Sample Observed Outputs (`case1_e2e_demo.py`, `vector_store.py`, `test_member1.py`)

### 3.1 Adhoc Document Reconciliation Results (`doc_reconciler.py`)
- **`EMP-1001` (`week1_kt_transcript_emp1001.md`):** Reconciled to **`JD-DE-L2`** (score `0.566`), extracted `["week1_unsaid_ops", "airflow", "data_governance_dpdp"]`, raw email/phone masked.
- **`EMP-3088` (`poc_architecture_brief_emp3088.md`):** Reconciled to **`JD-AI-POC-L3`** (score `0.6813`), extracted `["FastAPI", "Vector DB", "RAG Evaluation", "rbac_security"]`.
- **`EMP-2042` (`promotion_360_meeting_note_emp2042.txt`):** Reconciled to **`JD-STAFF-ARCH-L4`** (score `0.6584`), extracted `["ADR", "FinOps DR", "LLM Governance"]`.

### 3.2 Vector Store Retrieval Results (`14` indexed docs, `1098` vocab terms)
- **Query `"Airflow FinOps CAB cost_center"`:**
  1. `MOD-ONB-01` (`learning_module`, score `0.254`)
  2. `JD-DE-L2` (`job_description`, score `0.2338`)
  3. `DOC-WEEK1_KT_TRANSCRIPT_EMP1001` (`unstructured_doc`, score `0.1587`)
- **Query `"RAG vector RBAC"`:**
  1. `MOD-POC-02` (`learning_module`, score `0.2821`)
  2. `JD-AI-POC-L3` (`job_description`, score `0.2459`)
  3. `DOC-POC_ARCHITECTURE_BRIEF_EMP3088` (`unstructured_doc`, score `0.1521`)

### 3.3 Case 1 Onboarding Pathway & `EVT-CRUNCH-1001` Reschedule (`EMP-1001`)
- **Sequenced Pathway:** `MOD-GOV-DPDP` (`2.0h`, `ld_partner`, `>=85%`) → `MOD-ONB-01` (`3.5h`, `sme_assessor`, `>=80%`) → `MOD-ONB-02` (`2.5h`, `reporting_manager`, `>=80%`) → `MOD-ONB-03` (`4.0h`, `sme_assessor`, `>=75%`)
- **Event-Driven Reschedule (`EVT-CRUNCH-1001`: `6.0 → 1.5 hrs/wk` in Weeks 2–3, latency `0.051 ms`):**
  - **Week 1 (`normal`, `6.0h`):** `MOD-GOV-DPDP` (`2.0h`) + `MOD-ONB-01` (`3.5h`) + `MOD-ONB-02` (`0.5h`)
  - **Week 2 (`event_driven_crunch`, `1.5h`):** `MOD-ONB-02` (`1.5h`)
  - **Week 3 (`event_driven_crunch`, `1.5h`):** `MOD-ONB-02` (`0.5h`) + `MOD-ONB-03` (`1.0h`)
  - **Week 4 (`normal`, `6.0h`):** `MOD-ONB-03` (`3.0h` completed)
- **Unit Test Suite (`pytest members/member1_onboarding_conops/test_member1.py -v`):** **5 / 5 passed in 3.80s**.
