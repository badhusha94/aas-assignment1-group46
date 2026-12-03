# OpenSpec · Member 1: Case 1 (New-Hire Onboarding) + CONOPS & Unstructured KT/Vector Reconciler

**Owner:** Member 1 — Kaviya M. | **Git Branch:** `feat/member1-onboarding-conops` | **Demo Slot:** `0:00 – 0:55`  
**Rubric Ownership:** Problem Formulation & CONOPS (**15%**) + Unstructured Adhoc/Vector Store (**part of 30% Data Pipeline**)

---

## 1. Context & Objective (Why This Matters)
Static enterprise training catalogues fail new hires because official Job Descriptions omit practical **"unsaid" Week-1 realities** (e.g., internal Airflow DAG naming prefixes, Monday CAB sign-offs, FinOps cost tags).  
You own:
1. **The system-wide CONOPS & Success Metrics** defining boundaries, personas, run modes, and Human-in-the-Loop (HITL) rules across all 3 journeys.
2. **The Unstructured Document Reconciler & TF-IDF Vector Store** that parses messy Week-1 KT transcripts, 360 notes, and PoC briefs, links them to formal JDs with source provenance, and indexes them for semantic retrieval.
3. **End-to-End Trace of Case 1 (`EMP-1001` — Aarav Mehta)** so you understand and demonstrate the entire pipeline from raw Week-1 notes to disrupted schedule `v2`.

---

## 2. Scope & Boundaries
- **In Scope (Your Folder Only):** `members/member1_onboarding_conops/`
  - `conops_spec.md`
  - `metrics_spec.json`
  - `doc_reconciler.py`
  - `vector_store.py`
  - `case1_e2e_demo.py`
  - `test_member1.py`
- **Out of Scope (Do Not Edit):** `contracts/schemas.py`, `data/`, or other `members/member*` folders.

---

## 3. Inputs & Shared Contracts
- **Contracts (`contracts/schemas.py`):** `EmployeeProfile`, `UnstructuredDoc`, `JourneyTrack`, `GovernanceRole`
- **Data Files:**
  - `data/profiles/case1_newhire_onboarding.json` (`EMP-1001`)
  - `data/adhoc_docs/week1_kt_transcript_emp1001.md`
  - `data/adhoc_docs/poc_architecture_brief_emp3088.md`
  - `data/adhoc_docs/promotion_360_meeting_note_emp2042.txt`
  - `data/catalogues/job_descriptions.json` & `data/catalogues/learning_modules.json`
  - `data/schedules/schedule_disruption_events.json` (`EVT-CRUNCH-1001`)

---

## 4. Functional & Interface Specification (Exact Signatures)

### 4.1 `conops_spec.md` & `metrics_spec.json`
- **CONOPS (`T1 Ch. 4`, `CS2/CS3`):**
  - **3 Employee Journeys:** New-Hire Onboarding, Internal Promotion, Work-Stack / PoC Shift.
  - **4 Personas & Boundaries:** `employee`, `reporting_manager`, `ld_partner`, `sme_assessor`.
  - **3 Run Modes:**
    - `Batch`: pre-joining prep & periodic promotion sweeps.
    - `On-Demand`: Week-1 check-in plan generation, promotion nominations, PoC tagging.
    - `Event-Driven`: real-time schedule recalculation on HRMS/sprint disruptions.
  - **Explicit "Must-Not-Do" Guardrails:**
    1. Never auto-approve promotions or fail probation (AI recommends/drafts; humans approve).
    2. Never index raw PII into vector embeddings or analytics.
    3. Never penalize approved leave or rotational shifts in fitment/readiness scores.
    4. Never allow future post-training outcomes into offline features.
- **`metrics_spec.json`:** Concrete targets for Business (plan relevance $\ge 85\%$, skill lift $\ge +1.0$), ML/AI (retrieval Recall@3 $\ge 0.85$, zero skew $< 10^{-6}$, fairness parity diff $\le 0.05$), and NFRs (schedule update latency $< 500\text{ ms}$, $100\%$ auditability).

### 4.2 `doc_reconciler.py`
```python
def parse_and_reconcile_adhoc_docs(
    adhoc_dir: Path | None = None,
    jd_catalogue_path: Path | None = None,
) -> list[UnstructuredDoc]:
```
- Reads every `.md`/`.txt` file in `data/adhoc_docs/` (defaulting to repo root `data/adhoc_docs/`).
- Detects employee ID (`EMP-1001`, `EMP-2042`, `EMP-3088`), `track`, `source_system`, and `captured_at` provenance.
- Extracts normalized skill/requirement tags:
  - `EMP-1001` (`finops_dp_`, `CAB`, `cost_center`, `quarantine`) → `["apache_airflow", "week1_unsaid_ops"]`, `reconciled_jd_id="JD-DE-L2"`
  - `EMP-2042` (`ADR`, `Multi-Region DR`, `LLM`, `ARB`) → `["system_architecture_tradeoffs", "multi_region_dr_finops", "llm_rag_governance", "executive_stakeholder_comms"]`, `reconciled_jd_id="JD-ARCH-L3"`
  - `EMP-3088` (`FastAPI`, `Vector`, `RAG Evaluation`, `DPDP`) → `["python", "fastapi", "vector_databases", "rag_evaluation", "llm_rag_governance"]`, `reconciled_jd_id="JD-POC-GENAI"`

### 4.3 `vector_store.py`
```python
def build_vector_index(
    jd_catalogue_path: Path | None = None,
    modules_catalogue_path: Path | None = None,
    adhoc_docs: list[UnstructuredDoc] | None = None,
    output_dir: Path | None = None,
) -> Path:

def retrieve_similar_docs(
    query: str,
    top_k: int = 3,
    index_dir: Path | None = None,
) -> list[dict]:
```
- Uses `sklearn.feature_extraction.text.TfidfVectorizer` + cosine similarity (100% deterministic offline, zero API key failures).
- Persists index + metadata (`doc_id`, `doc_type`, `source_system`, `reconciled_jd_id`, `text_snippet`) under `storage/vector/`.
- Each dict returned by `retrieve_similar_docs` contains `{"doc_id", "doc_type", "score", "source_system", "reconciled_jd_id", "snippet"}`.

### 4.4 `case1_e2e_demo.py`
```python
def run_case1_onboarding_walkthrough() -> dict:
```
- Loads `EMP-1001` (`case1_newhire_onboarding.json`), reconciles `week1_kt_transcript_emp1001.md`, queries `retrieve_similar_docs("Airflow FinOps CAB cost_center")`, and produces a complete structured summary of Case 1's inputs → gaps → target modules (`MOD-GOV-DPDP` → `MOD-ONB-01` → `MOD-ONB-02` → `MOD-ONB-03`) → `EVT-CRUNCH-1001` impact.

---

## 5. Acceptance Scenarios (Given / When / Then)

- **Scenario 1 — Week-1 Unsaid Reconciliation:**  
  **GIVEN** `data/adhoc_docs/week1_kt_transcript_emp1001.md`  
  **WHEN** `parse_and_reconcile_adhoc_docs()` runs  
  **THEN** an `UnstructuredDoc` for `EMP-1001` is returned with `reconciled_jd_id == "JD-DE-L2"` and `"week1_unsaid_ops"` in `extracted_skills`.

- **Scenario 2 — Vector Store Retrieval with Provenance:**  
  **GIVEN** `build_vector_index()` has indexed JDs, modules, and adhoc docs  
  **WHEN** `retrieve_similar_docs("Airflow legacy prefix cost_center CAB", top_k=3)` is called  
  **THEN** the top results include both the Week-1 KT transcript and `MOD-ONB-01` with cosine `score > 0.1` and non-empty `source_system`.

- **Scenario 3 — CONOPS & Metrics Completeness:**  
  **GIVEN** `conops_spec.md` and `metrics_spec.json`  
  **WHEN** reviewed against Rubric Component 1  
  **THEN** all 3 journeys, 4 personas, 3 run modes, HITL/must-not-do rules, and Business/ML/NFR metrics are explicitly specified.

---

## 6. Verification & 2-Day Task Checklist
Run your tests from repo root:
```bash
python3 -m pytest -v members/member1_onboarding_conops/test_member1.py
```
- **Day 1:** Author `conops_spec.md` + `metrics_spec.json`; implement `doc_reconciler.py`, `vector_store.py`, `case1_e2e_demo.py`, and `test_member1.py`.
- **Day 2:** Merge PR `feat/member1-onboarding-conops → main`; deliver CONOPS + Case 1 section for PDF report; record `0:00–0:55` demo opening.
