# Member 3: Work-Stack / PoC Shift Lead + DAG Plan, Rubric & Dynamic Schedule Engine

**Branch:** `feat/member3-poc-plan-schedule`  
**Demo Slot:** 2:50 – 3:50

## Your T-Shaped Ownership (End-to-End Journey + Architecture Pillar)
- **Vertical Business Journey:** **Case 3 — Work-Stack & Rapid PoC Shift (`EMP-3088` Rohan Kulkarni)** end-to-end (Java/Spring → Python/FastAPI/Vector DB/RAG Eval in 4 weeks, tight PoC brief reconciliation, and `EVT-POC-3088` deadline compression).
- **Shared Architecture Pillar:**
  1. **Prerequisite DAG Plan Generator (`plan_generator.py`)**: Selects modules by track & `missing_skills`, topologically sorts along `prerequisites` (Kahn's algorithm), and computes dates from `weekly_available_hours`.
  2. **Post-Training Evaluation Rubric Mapper (`rubric_mapper.py`)**: Binds hands-on deliverables, pass thresholds (`>= 4.0/5.0`), SME/Manager reviewers, and `PENDING_HUMAN_REVIEW` status.
  3. **Event-Driven Dynamic Schedule Engine (`schedule_engine.py`)**: Processes `ScheduleDisruptionEvent` payloads (e.g., `6.0 → 1.5 hrs/wk`), shifts dates/checkpoints without breaking prerequisites, persists `plan_version = 2`, and emits `TimelineDiff` (`v1 → v2`) across all 3 cases!

## Files to Implement
- `plan_generator.py`, `rubric_mapper.py`, `schedule_engine.py`
- `case3_e2e_demo.py` (traces Rohan Kulkarni + generates before/after comparisons for Cases 1–3!)
- `test_member3.py`
