# AIML ZG509 – Assignment 1: Enterprise AI-Enabled L&D Competency, Onboarding & Career Progression Pipeline

**Course:** Architecting AI Systems (AIML ZG509) — BITS Pilani WILP  
**Weightage:** EC1 (10 Marks)  
**Team Size:** 5 Individual Contributors (2-Day Sprint)  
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
| **Validation & Quality Gates** | Python 3.10+ & **Pydantic v2** + Custom DPDP PII Scrubber | Schema, range, format, conflict & completeness checks (`T1 Ch. 5`) |
| **Multi-Layer Storage** | **Bronze** (Raw JSON + SHA-256), **Silver** (Apache Parquet via PyArrow), **OLAP** (DuckDB), **OLTP** (SQLite/SQLAlchemy), **Vector/Doc Store** (TF-IDF / Cosine Index with provenance) | Data Lakes vs Warehouses, RDBMS/OLTP, Columnar Parquet, Vector Stores (`CS3 Slide 46–49`) |
| **Unified Feature Store** | Shared Python `compute_features()` + Offline Parquet + Online SQLite/API + `feature_registry.json` | Eliminates training-serving skew; point-in-time `as_of_timestamp` prevents leakage (`CS3 Fig. M2-18`) |
| **Plan & Schedule Engine** | Prerequisite DAG Topological Scheduler + Rubric Mapper + Event-Driven Timeline Recalculator | Top-down/hybrid decisioning with Human-in-the-Loop (HITL) approval (`CS2/CS3`) |
| **Serving & Demo UI** | **FastAPI** REST API + **Streamlit** Interactive Demo Dashboard | Model serving as API (`CS3 Slide 58`) |
| **Orchestration, Versioning & Drift** | Python DAG Orchestrator + Operations Store (`storage/ops/`) + Dataset/Plan Version Registry + PSI/Slippage Drift Monitor + Prometheus metrics | Pipeline Operations Store & Observability (`CS3 Fig. M2-20`), Git/DVC/MLflow concepts (`CS3 Slide 54`) |

---

## 3. Team of 5 — Independent Ownership & Folder Structure

```text
assignment1/
├── contracts/                     # Shared Pydantic v2 data contracts (DO NOT break interfaces)
│   └── schemas.py
├── data/                          # Realistic synthetic datasets & adhoc KT/PoC documents
│   ├── profiles/                  # Case 1, Case 2, Case 3, Case 4 + batch cohort
│   ├── catalogues/                # Learning modules (with prerequisite DAG & rubrics) & Versioned JDs
│   ├── schedules/                 # HRMS leave/shift/sprint feeds & disruption events
│   └── adhoc_docs/                # Week-1 KT transcripts, Slack notes, PoC briefs
├── docs/
│   └── html/                      # Visual HTML guides to understand assignment, stack & 2-day plan
├── members/
│   ├── member1_conops_governance/ # [15%] CONOPS, 4 Personas, RBAC, HITL, DPDP Policy, Metrics
│   ├── member2_ingestion_quality/ # [30%] Multi-source Ingestion, Bronze/Silver/OLAP/Vector/OLTP, Quality Gates & PII Scrubbing
│   ├── member3_feature_store/     # [20%] Unified Feature Store, Fitment/Capacity Features, Skew/Leakage/Fairness Guards
│   ├── member4_plan_schedule_engine/ # [20%] Prerequisite DAG Plan Generator, Rubric Mapper, Event-Driven Schedule Recalc
│   └── member5_orchestration_demo_report/ # [15%] End-to-End DAG Orchestrator, Versioning, Drift Monitor, FastAPI/Streamlit UI, PDF Report
├── storage/                       # Runtime multi-layer storage directories (gitignored artifacts)
├── requirements.txt
└── README.md
```

---

## 4. Quick Start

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

---

## 5. Git Workflow for the 5 Contributors

1. Clone the repository from `https://github.com/badhusha94/<repo-name>.git`
2. Each member creates their own feature branch:
   - `git checkout -b feat/member1-conops`
   - `git checkout -b feat/member2-ingestion-dq`
   - `git checkout -b feat/member3-feature-store`
   - `git checkout -b feat/member4-plan-engine`
   - `git checkout -b feat/member5-orchestrator-ui`
3. Work **inside your assigned `members/memberX_*/` folder** and import shared models from `contracts/schemas.py`.
4. Never commit `team_prompts/` or lecture `.pptx`/`.docx`/`.pdf` files (already excluded in `.gitignore`).
5. Open Pull Requests into `main` at Day 1 End (Interface Integration) and Day 2 Midday (Full Demo Freeze).
