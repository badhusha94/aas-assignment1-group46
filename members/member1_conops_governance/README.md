# Member 1: Problem Formulation, CONOPS, RBAC & DPDP Governance (15% + DPDP Cross-Cut)

**Git Branch:** `feat/member1-conops`  
**Demo Slot:** 0:00 – 0:55

## Responsibilities
1. **CONOPS Specification (`conops_spec.md`)** across all 3 employee journeys:
   - New-Hire Onboarding (resume, interview feedback, JD, Week-1 unsaid notes)
   - Internal Promotion & Role Growth (current vs target JD, appraisals, 360 notes)
   - Work-Stack & Assignment / PoC Shifts (current stack, PoC brief, tight delivery window)
2. **Personas, HITL & Must-Not-Do Guardrails (`rbac_policy.py`)**:
   - Enforce field-level visibility for `employee`, `reporting_manager`, `ld_partner`, `sme_assessor`.
   - Enforce HITL rule: AI recommends/drafts; human approves — never auto-approve promotions or fail probation.
3. **DPDP Act (2023) Compliance (`dpdp_compliance.py`)**:
   - Purpose limitation, explicit consent check (`pii_consent_granted`), retention rules, audit trail helper.
4. **Measurable Success Metrics (`metrics_spec.json`)**:
   - Business, ML/AI, and NFR metrics (plan relevance, rubric clarity, schedule-update latency, skill lift, shift/leave fairness parity, auditability).
5. **Run Modes & Stakeholder Flows**:
   - Batch vs On-Demand vs Event-Driven sequence diagrams (for Report Section 1).

## Starter Files to Implement
- `rbac_policy.py` (function `filter_payload_for_role(payload: dict, role: GovernanceRole) -> dict`)
- `hitl_guard.py` (ensures no automated promotion approval / probation failure)
- `conops_spec.md` & `metrics_spec.json`
- `test_member1.py`
