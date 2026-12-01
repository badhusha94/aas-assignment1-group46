# Short-Notice PoC Architecture Brief — EMP-3088 (Rohan Kulkarni)
Source: Jira EPIC-AI-441 / Rapid AI Innovation Lab
Captured: 2026-11-24T09:20:00+05:30
Target Deadline: 2026-12-22

Objective:
Deliver a working Enterprise L&D Knowledge Assistant PoC in 4 weeks.
Rohan is transitioning temporarily from Java 17 / Spring Boot / PostgreSQL to:
- Python 3.11 + FastAPI (typed REST microservices)
- Vector Database chunking & RBAC metadata-filtered retrieval
- Automated RAG Evaluation (groundedness, faithfulness, Recall@5)
- India DPDP Act compliance: PII must be masked BEFORE embedding/indexing.

Constraint:
Zero tolerance for unverified automated HR decisions; all assistant outputs must cite source documents and route to human reviewers.
