# Member 1: New-Hire Onboarding Lead + CONOPS & Unstructured KT/Vector Reconciler

**Branch:** `feat/member1-onboarding-conops`  
**Demo Slot:** 0:00 – 0:55

## Your T-Shaped Ownership (End-to-End Journey + Architecture Pillar)
- **Vertical Business Journey:** **Case 1 — New-Hire Onboarding (`EMP-1001` Aarav Mehta)** end-to-end (from raw resume + interview feedback + Week-1 unsaid KT transcript → Onboarding Plan & SME Rubrics → `EVT-CRUNCH-1001` 6.0 → 1.5 hrs/wk schedule shift).
- **Shared Architecture Pillar:**
  1. **CONOPS & Problem Framing (`conops_spec.md`, `metrics_spec.json`)**: 3 journeys, 4 personas, Batch/On-Demand/Event-Driven run modes, Business/ML/NFR metrics, and "Must-Not-Do" boundaries.
  2. **Unstructured Doc Reconciler & Vector Store (`doc_reconciler.py`, `vector_store.py`)**: Parses Week-1 KT transcripts & PoC briefs (`data/adhoc_docs/`), indexes JDs/rubrics/KT docs into a `scikit-learn` TF-IDF cosine Vector Store (`storage/vector/`), and reconciles "unsaid" operational rules (`finops_dp_`, Monday CAB, `cost_center`) against formal JDs with source provenance.

## Files to Implement
- `conops_spec.md` & `metrics_spec.json`
- `doc_reconciler.py`
- `vector_store.py`
- `case1_e2e_demo.py` (traces Aarav Mehta end-to-end!)
- `test_member1.py`
