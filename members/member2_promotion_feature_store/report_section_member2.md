# Section 3: Unified Feature Store, Skew/Leakage/Fairness Guards & Case 2 (Internal Promotion)

**Owner:** Member 2 (`feat/member2-promotion-features`)  
**Rubric Alignment:** Component 3 — Feature Store & Skew/Leakage Prevention (**20%**) + HITL Promotion Governance  
**Course Alignment:** `CS3 Fig. M2-18` (Unified Feature Store), `T1 Ch. 5–6` (Data Leakage & Governance)

---

## 1. Architecture Overview: Single-Source-of-Truth Feature Store

To eliminate training-serving skew, data leakage, and shift/leave bias across all three L&D journeys (`new_hire_onboarding`, `internal_promotion`, `workstack_poc_shift`), Member 2 implemented a **Unified Feature Store** (`members/member2_promotion_feature_store/`) governed by `feature_registry.json` (`v1.0.0`).

| Store / Guard Layer | Implementation | Storage / Contract | Guarantee |
|---|---|---|---|
| **Single Transform Path** | `feature_transforms.compute_features()` | Shared by Offline batch & Online serving | Zero training-serving skew (`abs(offline - online) < 1e-6`) |
| **Offline Feature Store** | `feature_store.materialize_offline_features()` | Apache Parquet (`storage/silver/offline_features.parquet`) | Columnar point-in-time batch snapshots (6 records materialized) |
| **Online Feature Store** | `feature_store.write_online_features()` / `get_online_features()` | SQLite OLTP (`storage/oltp/ld_operational.db`, table `online_features`) | Low-latency real-time lookup keyed by `employee_id` |
| **Parity Verifier** | `feature_store.verify_offline_online_parity()` | Compares 9 numeric features across Parquet & SQLite | Flags `skew_detected = True` if `max_abs_diff >= 1e-6` |
| **Leakage Guard** | `leakage_guard.strip_future_leakage()` | Strips `future_*` keys from `raw_metadata`; enforces `schedule.as_of_timestamp <= profile.as_of_timestamp` | Zero future-outcome or future-schedule leakage |
| **Fairness Audit** | `fairness_audit.run_fairness_parity_check()` | Verifies `rotational_shift_flag` & `approved_leave_days` neutralization | Shift/leave flags adjust pacing only, never fitment or readiness |
| **HITL Guard** | `hitl_guard.validate_hitl_action()` | Blocks `AUTO_APPROVE_PROMOTION`, `AUTO_FAIL_PROBATION`, `None` / unauthorized roles | Human `reporting_manager` or `ld_partner` review mandatory |

---

## 2. Feature Metadata Registry (`feature_registry.json` · `v1.0.0`)

**Entity Key:** `employee_id` | **Point-in-Time Key:** `as_of_timestamp` | **Skew Tolerance:** `1e-6`

| Feature Name | Dtype | Range / Values | Group | Skew Checked | Fairness Neutralized | Definition & Source Formula |
|---|---|---|---|---|---|---|
| `jd_skill_match_score` | `float64` | `[0.0, 1.0]` | `fitment_and_gap` | Yes | Yes | Weighted coverage `sum(min(emp_skill, req_skill)) / sum(req_skill)` against target JD |
| `critical_skill_gap_count` | `int64` | `>= 0` | `fitment_and_gap` | Yes | Yes | Count of required JD skills where `emp_skill < req_skill - 0.5` |
| `interview_or_appraisal_gap_severity` | `float64` | `[0.0, 1.0]` | `fitment_and_gap` | Yes | Yes | Normalized severity from `interview_gaps`, negative `feedback_360_notes`, and appraisal ratings `< 3.5` |
| `week1_unsaid_delta_score` | `float64` | `[0.0, 1.0]` | `fitment_and_gap` | Yes | Yes | Signal strength (`> 0.0`) from `week1_unsaid_notes` and reconciled `week1_kt_transcript` docs |
| `promotion_readiness_gap` | `float64` | `[0.0, 1.0]` | `fitment_and_gap` | Yes | Yes | Normalized readiness shortfall `round(1.0 - jd_skill_match_score, 4)` |
| `workstack_delta_score` | `float64` | `[0.0, 1.0]` | `fitment_and_gap` | Yes | Yes | Combined `current_stack` vs `target_stack` mismatch and JD skill gap |
| `ramp_up_urgency_score` | `float64` | `[0.0, 1.0]` | `fitment_and_gap` | Yes | Yes | Deadline urgency computed from `poc_deadline` relative to `as_of_timestamp.date()` |
| `weekly_available_hours` | `float64` | `>= 0.0` | `schedule_and_capacity` | Yes | No | `schedule.effective_weekly_hours` from HRMS schedule feed |
| `upcoming_high_load_days` | `int64` | `>= 0` | `schedule_and_capacity` | Yes | No | Sum of inclusive day spans across `schedule.high_load_windows` |
| `missing_skills` | `list[string]` | Skill IDs | `governance_and_routing` | No | Yes | Union of JD skills `< req_skill - 0.3` and reconciled `UnstructuredDoc.extracted_skills` |
| `excluded_future_outcome_fields` | `list[string]` | `future_*` keys | `governance_and_routing` | No | No | Audit list of `future_*` keys stripped by `strip_future_leakage()` before transform |
| `fairness_neutralized_fields` | `list[string]` | Protected keys | `governance_and_routing` | No | Yes | Protected attributes `["rotational_shift_flag", "approved_leave_days"]` excluded from fitment |

---

## 3. Case 2 End-to-End Trace: Internal Promotion (`EMP-2042` — Priya Nair)

### 3.1 Business Context & Inputs
- **Transition:** Senior Data Engineer (`JD-DE-L2`, `v2026.1`) $\rightarrow$ Senior AI Systems Architect (`JD-ARCH-L3`, `v2026.1`).
- **Structured Signals (`case2_internal_promotion.json`):** Strong baseline in `python` (`4.5`), `sql` (`4.6`), and `feature_store` (`3.8`), with consistent appraisals (`[4.2, 4.5, 4.4]`), but capability shortfalls against L3 requirements in `system_architecture_tradeoffs` (`2.4` vs `4.5`), `multi_region_dr_finops` (`2.1` vs `4.0`), `llm_rag_governance` (`2.0` vs `4.0`), `executive_stakeholder_comms` (`2.3` vs `4.0`), and `dpdp_data_governance` (`3.1` vs `4.0`).
- **Unstructured & Schedule Signals:** Reconciled Pre-ARB 360 meeting note (`promotion_360_meeting_note_emp2042.txt`, `DOC-2042-360`) confirms ARB SLA/FinOps framing, multi-region DR ADR, and LLM/RAG governance gaps. HRMS feed (`hrms_schedule_feeds.json`) records `effective_weekly_hours = 6.0`, `approved_leave_days = 1`, and a 4-day Quarter-End FinOps Audit window (`2026-12-21` to `2026-12-24`).

### 3.2 Computed Feature Vector & Upskilling Plan (`PLAN-EMP-2042-V1`)
Running `python -m members.member2_promotion_feature_store.case2_e2e_demo` yields:
- `jd_skill_match_score`: `0.691228` (`promotion_readiness_gap`: `0.3088`)
- `critical_skill_gap_count`: `5`
- `interview_or_appraisal_gap_severity`: `0.6` (driven by 3 negative 360/mentor calibration notes)
- `weekly_available_hours`: `6.0` | `upcoming_high_load_days`: `4`
- `missing_skills`: `["dpdp_data_governance", "executive_stakeholder_comms", "llm_rag_governance", "multi_region_dr_finops", "system_architecture_tradeoffs"]`
- **Recommended Modules (`hitl_approval_required = True`):** `MOD-GOV-DPDP` $\rightarrow$ `MOD-PRM-01` $\rightarrow$ `MOD-PRM-02` $\rightarrow$ `MOD-PRM-03` (each gated with `PENDING_HUMAN_REVIEW` and SME/Manager rubric sign-off).

---

## 4. Verification Proof: Zero Skew, Zero Leakage, Fairness & HITL

| Verification Check | Observed Result (from `case2_e2e_demo.py` & `pytest`) | Status |
|---|---|---|
| **Offline/Online Skew Parity** (`EMP-1001`, `EMP-2042`, `EMP-3088`) | `max_abs_diff = 0.0` across all 9 numeric features (`< 1e-6`); `skew_detected = False` | PASS |
| **Injected Skew Detection** (`test_parity_check_detects_injected_skew`) | `+0.05` online SQLite drift immediately triggers `skew_detected = True` | PASS |
| **Future Leakage Guard** (`batch_cohort.json` `EMP-5001..5003`) | Stripped `future_post_training_score`, `future_promotion_outcome`, `future_poc_outcome`; mutating `future_*` values yields identical features; newer schedule timestamp raises `ValueError` | PASS |
| **Shift & Leave Fairness Parity** (`run_fairness_parity_check`) | `regular_count = 2`, `shift_or_leave_count = 4`, `passed = True`; counterfactual shift/leave injection produces identical `jd_skill_match_score` & `promotion_readiness_gap` | PASS |
| **HITL Promotion Guard** (`validate_hitl_action`) | `AUTO_APPROVE_PROMOTION` (`actor_role=None`), `AUTO_FAIL_PROBATION`, and `EMPLOYEE` role raise `PermissionError`; `GovernanceRole.MANAGER` & `GovernanceRole.LD_PARTNER` return `True` | PASS |
| **Automated Test Suite** (`test_member2.py`) | `7/7` Member 2 tests passing (`12/12` full repository suite passing) | PASS |
