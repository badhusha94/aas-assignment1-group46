# Member 3: Feature Engineering, Unified Feature Store & Skew/Leakage/Fairness Guards (20%)

**Git Branch:** `feat/member3-feature-store`  
**Demo Slot:** 1:55 – 2:45

## Responsibilities
1. **Unified Transformation Logic (`feature_transforms.py`)**:
   - Single `compute_features(profile, jd, schedule, docs)` function shared identically by Offline Batch and Online Serving (guaranteeing **Zero Training-Serving Skew**).
   - Compute Fitment & Gap features: `jd_skill_match_score`, `critical_skill_gap_count`, `interview_or_appraisal_gap_severity`, `week1_unsaid_delta_score`, `promotion_readiness_gap`, `workstack_delta_score`, `ramp_up_urgency_score`.
   - Compute Schedule & Capacity features: `weekly_available_hours`, `upcoming_high_load_days`, `missing_skills`.
2. **Data Leakage Prevention (`leakage_guard.py`)**:
   - Enforce point-in-time `as_of_timestamp` cutoff; strip and log any `future_*` fields (`future_post_training_score`, `future_promotion_outcome`, `future_poc_outcome`) from `batch_cohort.json`.
3. **Fairness & Bias Safeguards (`fairness_audit.py`)**:
   - Neutralize `rotational_shift_flag` and `approved_leave_days` so employees on shifts or leave are NEVER penalized in readiness/fitment scores; emit parity report.
4. **Unified Feature Store & Registry (`feature_store.py`, `feature_registry.json`)**:
   - Materialize Offline Feature Table (`storage/silver/offline_features.parquet`) and Online Feature Store (`storage/oltp/ld_operational.db`), plus a `verify_offline_online_parity()` test proving `abs(offline - online) < 1e-6`.

## Starter Files to Implement
- `feature_transforms.py`
- `leakage_guard.py`
- `fairness_audit.py`
- `feature_store.py`
- `feature_registry.json`
- `test_member3.py`
