# AIML ZG509 – Assignment 1: Enterprise AI-Enabled L&D Competency, Onboarding & Career Progression Pipeline

**Course:** Architecting AI Systems (AIML ZG509) — BITS Pilani WILP  
**Weightage:** EC1 (10 Marks)  
**Team Size:** 5 Individual Contributors (T-Shaped 2-Day Sprint)  
**GitHub Profile:** [https://github.com/badhusha94](https://github.com/badhusha94)

---

## 1. Project Overview

This repository implements an end-to-end **Data & Feature Pipeline + Working Prototype** for an enterprise Learning & Development (L&D) Competency, Onboarding & Career Progression System across three real employee journeys:

1. **New-Hire Onboarding** — Resume, interview feedback (positives & gaps), official JD, and Week-1 "unsaid" practical expectations (KT transcripts, legacy quirks, stakeholder handoffs).
2. **Internal Promotion & Role Growth** — Current vs. target JD & competency matrix, past appraisals, project delivery history, and 360/mentor feedback.
3. **Work-Stack & Assignment Shifts (Temporary Projects / PoCs)** — Current tech stack, short-notice PoC/assignment brief, target cloud/platform/framework, and tight delivery window.
4. **Malformed / Quarantine Validation (Case 4)** — Intentionally flawed records (missing JD version, exposed PII, contradictory feedback, missing schedule feeds) demonstrating automated Quality Gates & DPDP compliance.

---

## 2. Technology Stack (Aligned with Class Materials)

| Pipeline Layer | Selected Technology | Course Alignment (`CS1–CS3`, `Session 4`) |
|---|---|---|
| **Validation & Quality Gates** | Python 3.10+ & **Pydantic v2** + Custom DPDP PII Scrubber & RBAC Policy | Schema, range, format, conflict & completeness checks (`T1 Ch. 5`) |
| **Multi-Layer Storage** | **Bronze** (Raw JSON + SHA-256), **Silver** (Apache Parquet via PyArrow), **OLAP** (DuckDB), **OLTP** (SQLite/SQLAlchemy), **Vector/Doc Store** (`scikit-learn` TF-IDF / Cosine Index with provenance) | Data Lakes vs Warehouses, RDBMS/OLTP, Columnar Parquet, Vector Stores (`CS3 Slide 46–49`) |
| **Unified Feature Store** | Shared Python `compute_features()` + Offline Parquet + Online SQLite + `feature_registry.json` | Eliminates training-serving skew; point-in-time `as_of_timestamp` prevents leakage (`CS3 Fig. M2-18`) |
| **Plan & Schedule Engine** | Prerequisite DAG Topological Scheduler + Rubric Mapper + Event-Driven Timeline Recalculator | Top-down/hybrid decisioning with Human-in-the-Loop (HITL) approval (`CS2/CS3`) |
| **Serving & Demo UI** | **FastAPI** REST API + **Streamlit** Interactive Demo Dashboard | Model serving as API (`CS3 Slide 58`) |
| **Orchestration, Versioning & Drift** | Python DAG Orchestrator + Operations Store (`storage/ops/`) + Dataset/Plan Version Registry + Drift Monitor + Prometheus `/metrics` | Pipeline Operations Store & Observability (`CS3 Fig. M2-20`), Git/DVC/MLflow concepts (`CS3 Slide 54`) |

---

## 3. T-Shaped Team Split (Vertical Journey + Shared Architecture Pillar)

Every contributor owns **one complete end-to-end business case** (so everyone understands the full assignment!) **plus one core architecture pillar**:

| Member | Contributor | Vertical Business Journey (E2E) | Core Architecture Pillar | Folder & Branch |
|---|---|---|---|---|
| **Member 1** | **Kaviya M.** | **Case 1: New-Hire Onboarding** (`EMP-1001` Aarav) | **CONOPS + Unstructured Week-1 KT Reconciler & Vector Store** | `members/member1_onboarding_conops/` (`feat/member1-onboarding-conops`) |
| **Member 2** | **Navin Balaji S.** | **Case 2: Internal Promotion** (`EMP-2042` Priya) | **Unified Feature Store + Skew/Leakage/Fairness + HITL Guard** | `members/member2_promotion_feature_store/` (`feat/member2-promotion-features`) |
| **Member 3** | **Ghumare Avishkar Rajendra** | **Case 3: Work-Stack / PoC Shift** (`EMP-3088` Rohan) | **Prerequisite DAG Plan Generator + Rubric Mapper + Schedule Diff Engine** | `members/member3_poc_plan_schedule/` (`feat/member3-poc-plan-schedule`) |
| **Member 4** | **Yuwaraj T. K.** | **Case 4: Adversarial Quarantine** (`EMP-9901..9903`) | **Bronze/Silver/OLAP/OLTP Storage + Quality Gates + DPDP PII & RBAC** | `members/member4_quarantine_storage_dq/` (`feat/member4-quarantine-storage-dq`) |
| **Member 5** | **Badhusha** | **Production Cohort** (`batch_cohort.json`) | **DAG Orchestrator + Version/Rollback Registry + Drift Monitor + FastAPI/Streamlit UI** | `members/member5_orchestration_ui_drift/` (`feat/member5-orchestrator-ui`) |

---

## 4. Quick Start & Git Workflow

```bash
# 1. Create & activate environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Validate shared contracts & synthetic dataset
python3 -m pytest

# 3. Open the Assignment Understanding HTML Portal
open docs/html/index.html
```

1. Pull `main` and checkout your feature branch (`feat/memberX-...`).
2. Work inside your assigned `members/memberX_*/` folder and import shared models from `contracts/schemas.py`.
3. Never commit `team_prompts/` or lecture `.pptx`/`.docx`/`.pdf` files (already excluded in `.gitignore`).
4. Merge via PRs at Day 1 End (Interface Integration) and Day 2 Midday (Demo Freeze).
