# Concept of Operations (CONOPS) — AI-Enabled L&D Competency, Onboarding & Career Progression System

**Reference Alignment:** `T1 Ch. 4` (Problem Framing & CONOPS), `CS2` (Human-Centered AI Governance), `CS3` (Vector Store & Adhoc Document Reconciliation)  
**Owner:** Member 1 — Onboarding & CONOPS Pillar

---

## 1. System Purpose & Problem Framing
Enterprise Learning & Development (L&D) plans frequently fail because official Job Descriptions (JDs) lag behind day-to-day team practices—such as internal DAG naming prefixes (`finops_dp_`), FinOps `cost_center` tagging, or Monday CAB release sign-offs—and static plans break when production crunch events occur.  
This system unifies structured HR/L&D profiles with unstructured knowledge-transfer (KT) transcripts, PoC architecture briefs, and 360 calibration notes using deterministic TF-IDF reconciliation and Human-in-the-Loop (HITL) governance.

---

## 2. Supported Employee Journeys

| Journey Track | Contract Enum | Representative Case | Core Objective |
|---|---|---|---|
| **1. New-Hire Onboarding** | `JourneyTrack.ONBOARDING` | `EMP-1001` (Aarav Mehta → `JD-DE-L2`) | Reconcile Week-1 KT "unsaid" operational rules with JD & interview gaps, sequence `MOD-GOV-DPDP` → `MOD-ONB-01..03`, and dynamically adapt to `EVT-CRUNCH-1001` (`6.0 → 1.5 hrs/wk`). |
| **2. Career Progression / Promotion** | `JourneyTrack.PROMOTION` | `EMP-2042` (`JD-STAFF-ARCH-L4`) | Extract panel feedback (`ADR`, `FinOps DR`, `LLM Governance`) from 360 meeting notes and align rubric-backed readiness evidence for SME/Manager review. |
| **3. Work-Stack / PoC Shift** | `JourneyTrack.POC_SHIFT` | `EMP-3088` (`JD-AI-POC-L3`) | Parse PoC architecture briefs (`FastAPI`, `Vector DB`, `RAG Evaluation`, RBAC) to rapidly bridge batch engineers onto GenAI/RAG work-stacks. |

---

## 3. Personas & Governance Roles (`GovernanceRole`)

1. **`employee` (Learner / Engineer)**  
   - Views personalized learning roadmap, time-boxed weekly schedule, and transparent rationale ("why this module, from which KT line/JD").  
   - Flags workload conflicts, approved leave, or rotational shifts without penalty.
2. **`reporting_manager` (Engineering / People Manager)**  
   - Reviews AI-proposed skill gaps and crunch-adjusted plans (`EVT-CRUNCH-*`).  
   - Approves timeline shifts, signs off on operational readiness modules, and retains final authority over probation/performance decisions.
3. **`ld_partner` (L&D Program Partner)**  
   - Curates learning module catalogues, monitors cross-org skill lift and fairness parity, and audits JD-to-KT drift across teams.
4. **`sme_assessor` (Subject-Matter Expert / Architecture Reviewer)**  
   - Evaluates practical capstones, ADR/DR tabletops, and RAG/Airflow rubrics; AI only surfaces evidence and rubrics, never final pass/fail grades.

---

## 4. Human-in-the-Loop (HITL) Posture
- **Recommend & Explain, Never Decide:** Every recommended module or gap is accompanied by source provenance (`source_file`, `source_system`, `captured_at`, similarity score).
- **Mandatory Sign-Off Gates:** Promotion calibration, probation outcomes, and high-stakes rubric evaluations require explicit human confirmation (`reporting_manager`, `sme_assessor`, `ld_partner`).
- **Override & Feedback Loop:** Managers and learners can reprioritize or defer modules; overrides are logged for 100% auditability and rubric calibration.

---

## 5. System Run Modes

| Run Mode | Trigger | Latency / SLA | Primary Pipeline Actions |
|---|---|---|---|
| **Batch** | Nightly scheduled sync | < 15 min full catalogue refresh | Re-ingest JDs, module catalogues, and adhoc docs; rebuild TF-IDF vector index (`storage/vector/`); recompute cohort readiness metrics. |
| **On-Demand** | Manager / Learner / L&D request | < 2 s query / plan preview | Run `retrieve_similar_docs()` against vector index; inspect `UnstructuredDoc` deltas and rubric alignment for a specific employee. |
| **Event-Driven** | HR/Calendar webhook (e.g., `EVT-CRUNCH-1001`, leave, PoC kickoff) | **< 500 ms** schedule update | Re-allocate weekly learning hours (`6.0 → 1.5 hrs/wk`), defer non-critical electives while preserving mandatory governance (`MOD-GOV-DPDP`), and notify manager. |

---

## 6. Operational Constraints
- **DPDP & PII Hygiene:** All unstructured transcripts and notes must pass regex/entity PII redaction (`raw_content_pii_redacted`) *before* vector indexing or persistence.
- **Determinism & Reproducibility:** TF-IDF vector indexing (`scikit-learn`) uses fixed normalization, vocabulary sorting, and persisted artifacts under `storage/vector/` for repeatable retrieval.
- **Lineage & Provenance:** Every `UnstructuredDoc` preserves `doc_id`, `source_file`, `source_system`, `captured_at`, and `reconciled_jd_id`.
- **Fairness Across Schedules:** High-load windows, approved leave, and rotational shifts adjust capacity (`weekly_learning_hours`) rather than penalizing readiness scores.

---

## 7. Explicit "Must-Not-Do" Boundaries
1. **Must NOT auto-approve promotions:** Promotion readiness requires human panel (`reporting_manager` + `sme_assessor`) sign-off; AI only synthesizes 360 evidence and skill gaps.
2. **Must NOT fail probation:** The system is strictly formative and developmental; it must never automatically trigger or recommend probation failure.
3. **Must NOT index raw PII:** Raw personal emails, phone numbers, government IDs, or unredacted HR identifiers must never enter `storage/vector/` or feature logs.
4. **Must NOT penalize approved leave or rotational shifts:** Capacity drops due to approved leave, on-call rotations, or release crunches (`EVT-CRUNCH-1001`) must rescale deadlines fairly without lowering competency scores (`parity diff <= 0.05`).

---

## 8. Data Source Mapping (Structured vs. Unstructured / Semi-Structured)

| Category | Source Type | Examples in Pipeline | Target Store / Contract |
|---|---|---|---|
| **Job Descriptions & Competency Matrices** | Structured JSON | `data/catalogues/job_descriptions.json` (`JD-DE-L2`, `JD-AI-POC-L3`, `JD-STAFF-ARCH-L4`) | Vector Store + Silver Catalogue |
| **Learning & Rubric Catalogues** | Structured JSON | `data/catalogues/learning_modules.json` (`MOD-GOV-DPDP`, `MOD-ONB-01..03`) | Vector Store + OLTP Plan Engine |
| **Employee Profiles, Leave & Crunch Events** | Structured JSON (HRMS / Calendar) | `data/profiles/case1_newhire_onboarding.json` (`EMP-1001`, `EVT-CRUNCH-1001`) | `EmployeeProfile` + Feature Store |
| **Week-1 KT Transcripts & Unsaid Notes** | Unstructured Markdown | `data/adhoc_docs/week1_kt_transcript_emp1001.md` | `UnstructuredDoc` → Vector Store |
| **PoC / Assignment Architecture Briefs** | Semi-Structured Markdown | `data/adhoc_docs/poc_architecture_brief_emp3088.md` | `UnstructuredDoc` → Vector Store |
| **Appraisal & 360 Calibration Notes** | Unstructured Text | `data/adhoc_docs/promotion_360_meeting_note_emp2042.txt` | `UnstructuredDoc` → Vector Store |
| **Resumes & Interview Feedback** | Semi-Structured Text | Candidate skills verified & interview gap severities | `EmployeeProfile` + Feature Store |

---

## 9. Stakeholder & End-to-End Flow

```mermaid
flowchart LR
    A["Adhoc KT / PoC / 360 Docs"] --> B["doc_reconciler.py (PII Redact + Skill Extract)"]
    C["JD & Module Catalogues"] --> D["vector_store.py (TF-IDF Index)"]
    B --> D
    B --> E["Reconciled UnstructuredDoc (JD-DE-L2)"]
    F["EmployeeProfile + EVT-CRUNCH-1001"] --> G["case1_e2e_demo.py (Feature & Plan Trace)"]
    D --> G
    E --> G
    G --> H["HITL Review: reporting_manager & sme_assessor"]
```
