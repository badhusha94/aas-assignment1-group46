# Member 2 Demo Segment Script (`1:55 – 2:50` · 55 Seconds)

**Speaker:** Member 2  
**Storyboard Slot:** `1:55 – 2:50` (following Member 4's Quarantine & Storage proof)  
**Focus:** Unified Feature Store (`CS3 Fig. M2-18`) + Case 2 Internal Promotion (`EMP-2042` Priya Nair)  
**Pre-Run Command (before recording or live in terminal / Streamlit Tab 3):**
```bash
python -m members.member2_promotion_feature_store.case2_e2e_demo
python -m pytest -v members/member2_promotion_feature_store/test_member2.py
```

---

## Beat-by-Beat Narration & Screen Actions (55 Seconds Total)

### `1:55 – 2:10` (15s) · Case 2 Story & Readiness Gap (`EMP-2042` Priya Nair)
- **On Screen:** Open Streamlit **Tab 3 (Case 2 Promotion & Feature Store)** or display `priya_features` from `case2_e2e_demo.py`.
- **Narration:**
  > "Now let's look at Case 2: Priya Nair (`EMP-2042`), a Senior Data Engineer (`JD-DE-L2`) nominated for Senior AI Systems Architect (`JD-ARCH-L3`). Our unified `compute_features()` pipeline combines her skills, appraisals, 360 mentor notes, and HRMS calendar — computing a `0.691228` JD match score, a `0.3088` readiness gap, and `5` critical skill gaps across DR FinOps, LLM/RAG governance, DPDP, and ARB executive framing."

### `2:10 – 2:25` (15s) · Zero Training-Serving Skew (`0.0` Diff)
- **On Screen:** Highlight `parity_results` for `EMP-1001`, `EMP-2042`, `EMP-3088` (Offline Silver Parquet vs Online SQLite OLTP).
- **Narration:**
  > "To eliminate training-serving skew per `CS3 Fig. M2-18`, both offline Silver Parquet materialization and online SQLite OLTP serving share the exact same `compute_features()` transformation and `feature_registry.json` contract. Running `verify_offline_online_parity()` across all three flagship employees proves `max_abs_diff = 0.0` — well under our `1e-6` threshold."

### `2:25 – 2:40` (15s) · Leakage Rejection & Shift/Leave Fairness Parity
- **On Screen:** Show `leakage_stripped` (`EMP-5001..5003`) and `fairness_report` (`passed: true`).
- **Narration:**
  > "Second, `strip_future_leakage()` enforces point-in-time `as_of_timestamp` ordering and strips future trap fields like `future_post_training_score` and `future_promotion_outcome` from `batch_cohort.json` before any score is calculated. Third, `run_fairness_parity_check()` verifies across 4 shift/leave employees and 2 regular employees that `rotational_shift_flag` and `approved_leave_days` adjust weekly capacity only — never penalizing fitment or readiness."

### `2:40 – 2:50` (10s) · HITL Promotion Guard & Handoff to Member 3
- **On Screen:** Highlight `hitl_check` (`auto_approve_blocked: true`, `PLAN-EMP-2042-V1` modules `MOD-GOV-DPDP` → `MOD-PRM-01..03`) and `7/7` passing tests.
- **Narration:**
  > "Finally, our `validate_hitl_action()` guard blocks `AUTO_APPROVE_PROMOTION` with a `PermissionError` — AI only drafts Priya's `PLAN-EMP-2042-V1` upskilling path, while her human manager and ARB retain sole approval authority. Over to Member 3 for prerequisite DAG scheduling and live disruption recalculation."

---

## Live Recording Checklist
- [ ] Verify `storage/silver/offline_features.parquet` and `storage/oltp/ld_operational.db` are freshly populated via `case2_e2e_demo.py`.
- [ ] Confirm terminal font size is readable (`>= 14pt`) if showing CLI JSON/pytest output alongside Streamlit Tab 3.
- [ ] Keep total segment under **55 seconds** (`1:55` to `2:50`) to stay within the `4m 45s` team video budget.
