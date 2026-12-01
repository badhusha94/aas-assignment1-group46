# Member 4: Customised Plan, Evaluation Rubric & Dynamic Schedule Engine (20%)

**Git Branch:** `feat/member4-plan-engine`  
**Demo Slot:** 2:45 – 3:50

## Responsibilities
1. **Prerequisite-Aware Plan Generator (`plan_generator.py`)**:
   - Select relevant modules from `data/catalogues/learning_modules.json` based on `FeatureVector.missing_skills` and `track` (Cases 1, 2, 3).
   - Topologically sort modules along their `prerequisites` DAG so no module is scheduled before its prerequisite.
   - Assign `planned_start_date`, `planned_end_date`, and `evaluation_checkpoint_date` using `weekly_available_hours`.
2. **Post-Training Evaluation Rubric Mapper (`rubric_mapper.py`)**:
   - Attach concrete `EvaluationRubric` (hands-on task / PoC demo deliverable, numeric pass threshold e.g. `4.0/5.0`, designated `reviewer_role` SME/Manager, and `PENDING_HUMAN_REVIEW` HITL sign-off state) to every scheduled module.
3. **Event-Driven Dynamic Schedule Engine (`schedule_engine.py`)**:
   - Ingest `ScheduleDisruptionEvent` payloads from `data/schedules/schedule_disruption_events.json` (e.g., `EVT-CRUNCH-1001` reducing bandwidth from `6.0 hrs/wk` to `1.5 hrs/wk`).
   - Recalculate remaining module end dates & evaluation checkpoints without breaking any prerequisite DAG edges.
   - Persist `plan_version = 2` and emit a structured `TimelineDiff` (`v1 -> v2`) comparing Cases 1–3 before and after disruption!

## Starter Files to Implement
- `plan_generator.py`
- `rubric_mapper.py`
- `schedule_engine.py`
- `test_member4.py`
