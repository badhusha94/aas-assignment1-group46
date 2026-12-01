# Member 2: Internal Promotion Lead + Unified Feature Store & Skew/Leakage/Fairness Engine

**Branch:** `feat/member2-promotion-features`  
**Demo Slot:** 1:55 – 2:50

## Your T-Shaped Ownership (End-to-End Journey + Architecture Pillar)
- **Vertical Business Journey:** **Case 2 — Internal Promotion (`EMP-2042` Priya Nair)** end-to-end (current `JD-DE-L2` vs target `JD-ARCH-L3`, appraisals `[4.2, 4.5, 4.4]`, 360/mentor notes, ARB readiness gap, `EVT-TRAVEL-2042` disruption, and Human-in-the-Loop ARB approval).
- **Shared Architecture Pillar:**
  1. **Unified Feature Store (`feature_transforms.py`, `feature_store.py`, `feature_registry.json`)**: Single `compute_features()` shared identically by Offline Parquet (`storage/silver/offline_features.parquet`) and Online SQLite (`storage/oltp/ld_operational.db`), proving **zero training-serving skew** (`verify_offline_online_parity()`).
  2. **Data Leakage & Fairness Guards (`leakage_guard.py`, `fairness_audit.py`)**: Point-in-time `as_of_timestamp` cutoff stripping `future_*` outcomes from `batch_cohort.json`, plus neutralizing `rotational_shift_flag` and `approved_leave_days` from fitment/readiness scores.
  3. **HITL Promotion Guard (`hitl_guard.py`)**: Enforces that AI recommends prep plans only and never auto-approves promotions or fails probation.

## Files to Implement
- `feature_transforms.py`, `feature_store.py`, `feature_registry.json`
- `leakage_guard.py`, `fairness_audit.py`, `hitl_guard.py`
- `case2_e2e_demo.py` (traces Priya Nair end-to-end!)
- `test_member2.py`
