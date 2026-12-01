"""
Shared Pydantic v2 Contracts for the L&D Competency, Onboarding & Career Progression Pipeline.
All 5 team members import from this module so Stage 1 -> Stage 2 -> Stage 3 -> Stage 4 -> Stage 5
integrate cleanly without schema mismatches.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class JourneyTrack(str, Enum):
    ONBOARDING = "new_hire_onboarding"
    PROMOTION = "internal_promotion"
    WORKSTACK_POC = "workstack_poc_shift"


class GovernanceRole(str, Enum):
    EMPLOYEE = "employee"
    MANAGER = "reporting_manager"
    LD_PARTNER = "ld_partner"
    SME_ASSESSOR = "sme_assessor"


class QualityStatus(str, Enum):
    PASSED = "PASSED"
    PASSED_WITH_MASKING = "PASSED_WITH_MASKING"
    QUARANTINED = "QUARANTINED"


class EmployeeProfile(BaseModel):
    record_id: str
    employee_id: str
    full_name: str
    track: JourneyTrack
    role_title: str
    current_jd_id: Optional[str] = None
    current_jd_version: Optional[str] = None
    target_jd_id: str
    target_jd_version: Optional[str] = None
    as_of_timestamp: datetime
    skills: Dict[str, float] = Field(
        default_factory=dict,
        description="Normalized proficiency 0.0 - 5.0 per skill",
    )
    resume_summary: str = ""
    interview_positives: List[str] = Field(default_factory=list)
    interview_gaps: List[str] = Field(default_factory=list)
    week1_unsaid_notes: List[str] = Field(default_factory=list)
    appraisal_ratings: List[float] = Field(default_factory=list)
    feedback_360_notes: List[str] = Field(default_factory=list)
    poc_brief_text: Optional[str] = None
    poc_deadline: Optional[date] = None
    pii_consent_granted: bool = True
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)


class UnstructuredDoc(BaseModel):
    doc_id: str
    employee_id: Optional[str] = None
    track: Optional[JourneyTrack] = None
    doc_type: str  # week1_kt_transcript | meeting_note | poc_brief | jd_guide
    source_system: str
    captured_at: datetime
    title: str
    content: str
    extracted_skills: List[str] = Field(default_factory=list)
    reconciled_jd_id: Optional[str] = None


class ScheduleFeed(BaseModel):
    employee_id: str
    as_of_timestamp: datetime
    base_weekly_learning_hours: float = 6.0
    rotational_shift_flag: bool = False
    approved_leave_days: int = 0
    high_load_windows: List[Dict[str, Any]] = Field(default_factory=list)
    effective_weekly_hours: float = 6.0


class QualityGateResult(BaseModel):
    record_id: str
    employee_id: str
    status: QualityStatus
    checked_at: datetime
    checks_passed: List[str] = Field(default_factory=list)
    failure_reasons: List[str] = Field(default_factory=list)
    pii_fields_masked: List[str] = Field(default_factory=list)
    quarantine_path: Optional[str] = None
    cleaned_profile: Optional[EmployeeProfile] = None


class FeatureVector(BaseModel):
    employee_id: str
    track: JourneyTrack
    feature_version: str = "v1.0.0"
    as_of_timestamp: datetime
    # Fitment & Gap features
    jd_skill_match_score: float = Field(ge=0.0, le=1.0)
    critical_skill_gap_count: int = Field(ge=0)
    interview_or_appraisal_gap_severity: float = Field(ge=0.0, le=1.0)
    week1_unsaid_delta_score: float = Field(ge=0.0, le=1.0)
    promotion_readiness_gap: float = Field(ge=0.0, le=1.0)
    workstack_delta_score: float = Field(ge=0.0, le=1.0)
    ramp_up_urgency_score: float = Field(ge=0.0, le=1.0)
    # Schedule & Capacity features
    weekly_available_hours: float = Field(ge=0.0)
    upcoming_high_load_days: int = Field(ge=0)
    # Leakage & Fairness guards
    excluded_future_outcome_fields: List[str] = Field(default_factory=list)
    fairness_neutralized_fields: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)


class EvaluationRubric(BaseModel):
    rubric_id: str
    module_id: str
    hands_on_deliverable: str
    pass_threshold_score: float = 4.0
    max_score: float = 5.0
    reviewer_role: GovernanceRole = GovernanceRole.SME_ASSESSOR
    criteria_breakdown: List[str] = Field(default_factory=list)


class LearningModule(BaseModel):
    module_id: str
    title: str
    track_tags: List[JourneyTrack]
    skills_covered: List[str]
    prerequisites: List[str] = Field(default_factory=list)
    duration_hours: float
    difficulty: str
    rubric: EvaluationRubric


class ModuleScheduleItem(BaseModel):
    sequence_order: int
    module_id: str
    module_title: str
    duration_hours: float
    planned_start_date: date
    planned_end_date: date
    evaluation_checkpoint_date: date
    rubric: EvaluationRubric
    hitl_signoff_status: str = "PENDING_HUMAN_REVIEW"


class LearningPlan(BaseModel):
    plan_id: str
    employee_id: str
    track: JourneyTrack
    plan_version: int = 1
    generated_at: datetime
    weekly_bandwidth_hours: float
    hitl_approval_required: bool = True
    hitl_approved_by: Optional[str] = None
    rationale_summary: str
    modules: List[ModuleScheduleItem] = Field(default_factory=list)


class ScheduleDisruptionEvent(BaseModel):
    event_id: str
    employee_id: str
    event_type: str  # release_crunch | poc_deadline_shift | approved_leave | shift_change
    occurred_at: datetime
    start_date: date
    end_date: date
    new_weekly_learning_hours: float
    reason: str


class TimelineDiff(BaseModel):
    plan_id: str
    employee_id: str
    from_version: int
    to_version: int
    event_id: str
    triggered_at: datetime
    old_weekly_hours: float
    new_weekly_hours: float
    module_shifts: List[Dict[str, Any]] = Field(default_factory=list)
    prerequisites_preserved: bool = True


class AuditLogEntry(BaseModel):
    log_id: str
    timestamp: datetime
    stage: str
    actor_role: GovernanceRole
    action: str
    record_id: str
    status: str
    details: Dict[str, Any] = Field(default_factory=dict)
