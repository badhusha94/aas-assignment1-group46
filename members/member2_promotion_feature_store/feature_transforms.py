"""Single-source-of-truth feature transform pipeline (zero training-serving skew)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from contracts.schemas import (
    EmployeeProfile,
    FeatureVector,
    JourneyTrack,
    ScheduleFeed,
    UnstructuredDoc,
)
from members.member2_promotion_feature_store.leakage_guard import strip_future_leakage

FAIRNESS_NEUTRALIZED_FIELDS = ["rotational_shift_flag", "approved_leave_days"]

_NEGATIVE_FEEDBACK_MARKERS = (
    "needs ",
    "need ",
    "gap",
    "lacks",
    "missing",
    "lost in",
    "weak",
    "limited",
    "concern",
    "risk",
    "before ",
    "insufficient",
    "probation",
)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        return date.fromisoformat(value.strip()[:10])
    return None


def _compute_high_load_days(high_load_windows: list[dict[str, Any]]) -> int:
    total_days = 0
    for window in high_load_windows:
        start_dt = _parse_date(window.get("start"))
        end_dt = _parse_date(window.get("end"))
        if start_dt is not None and end_dt is not None and end_dt >= start_dt:
            total_days += (end_dt - start_dt).days + 1
    return total_days


def _compute_gap_severity(profile: EmployeeProfile) -> float:
    """Compute normalized [0.0, 1.0] severity from interview gaps and negative 360 notes only."""
    negative_notes = sum(
        1
        for note in profile.feedback_360_notes
        if any(marker in note.lower() for marker in _NEGATIVE_FEEDBACK_MARKERS)
    )
    low_appraisal_penalty = 0.0
    if profile.appraisal_ratings:
        mean_rating = sum(profile.appraisal_ratings) / len(profile.appraisal_ratings)
        if mean_rating < 3.5:
            low_appraisal_penalty = (3.5 - mean_rating) / 3.5

    signal_count = len(profile.interview_gaps) + negative_notes
    if signal_count == 0 and low_appraisal_penalty == 0.0:
        return 0.0

    return round(_clamp01((signal_count / 5.0) + low_appraisal_penalty), 4)


def _compute_week1_unsaid_delta(
    profile: EmployeeProfile,
    matching_docs: list[UnstructuredDoc],
) -> float:
    kt_docs = [doc for doc in matching_docs if doc.doc_type == "week1_kt_transcript"]
    note_count = len(profile.week1_unsaid_notes)
    if note_count == 0 and not kt_docs:
        return 0.0
    score = 0.25 * note_count + 0.35 * len(kt_docs)
    return round(_clamp01(score), 4)


def _compute_workstack_delta(
    profile: EmployeeProfile,
    jd_skill_match_score: float,
) -> float:
    current_stack = profile.raw_metadata.get("current_stack")
    target_stack = profile.raw_metadata.get("target_stack")
    if isinstance(current_stack, list) and isinstance(target_stack, list) and target_stack:
        curr_tokens = {str(item).strip().lower() for item in current_stack}
        tgt_tokens = {str(item).strip().lower() for item in target_stack}
        overlap = sum(
            1
            for tgt in tgt_tokens
            if any(tgt in curr or curr in tgt for curr in curr_tokens)
        )
        stack_mismatch = 1.0 - (overlap / len(tgt_tokens))
        return round(_clamp01(0.5 * stack_mismatch + 0.5 * (1.0 - jd_skill_match_score)), 4)

    if profile.track == JourneyTrack.WORKSTACK_POC:
        return round(_clamp01(1.0 - jd_skill_match_score), 4)

    return 0.0


def _compute_ramp_up_urgency(profile: EmployeeProfile) -> float:
    if profile.poc_deadline is None:
        return 0.0
    days_remaining = (profile.poc_deadline - profile.as_of_timestamp.date()).days
    if days_remaining <= 0:
        return 1.0
    return round(_clamp01(1.0 - (days_remaining / 60.0)), 4)


def compute_features(
    profile: EmployeeProfile,
    target_jd: dict,
    schedule: ScheduleFeed,
    reconciled_docs: list[UnstructuredDoc] | None = None,
) -> FeatureVector:
    """Compute a skew-free, leakage-checked, fairness-neutralized FeatureVector.

    Both offline Parquet materialization and online OLTP serving call this exact function
    to guarantee abs(offline - online) < 1e-6.
    """
    clean_profile, stripped_future_fields = strip_future_leakage(profile, schedule)

    required_skills: dict[str, float] = {
        skill: float(req)
        for skill, req in target_jd.get("required_skills", {}).items()
    }
    total_required = sum(required_skills.values())
    if total_required > 0.0:
        matched_sum = sum(
            min(float(clean_profile.skills.get(skill, 0.0)), req)
            for skill, req in required_skills.items()
        )
        jd_skill_match_score = round(_clamp01(matched_sum / total_required), 6)
    else:
        jd_skill_match_score = 0.0

    critical_skill_gap_count = sum(
        1
        for skill, req in required_skills.items()
        if float(clean_profile.skills.get(skill, 0.0)) < req - 0.5
    )

    jd_missing_skills = {
        skill
        for skill, req in required_skills.items()
        if float(clean_profile.skills.get(skill, 0.0)) < req - 0.3
    }

    matching_docs = [
        doc
        for doc in (reconciled_docs or [])
        if doc.employee_id == clean_profile.employee_id
    ]
    reconciled_skill_set = {
        skill for doc in matching_docs for skill in doc.extracted_skills
    }
    missing_skills = sorted(jd_missing_skills | reconciled_skill_set)

    interview_or_appraisal_gap_severity = _compute_gap_severity(clean_profile)
    week1_unsaid_delta_score = _compute_week1_unsaid_delta(clean_profile, matching_docs)
    promotion_readiness_gap = round(_clamp01(1.0 - jd_skill_match_score), 4)
    workstack_delta_score = _compute_workstack_delta(clean_profile, jd_skill_match_score)
    ramp_up_urgency_score = _compute_ramp_up_urgency(clean_profile)

    weekly_available_hours = float(schedule.effective_weekly_hours)
    upcoming_high_load_days = _compute_high_load_days(schedule.high_load_windows)

    return FeatureVector(
        employee_id=clean_profile.employee_id,
        track=clean_profile.track,
        as_of_timestamp=clean_profile.as_of_timestamp,
        jd_skill_match_score=jd_skill_match_score,
        critical_skill_gap_count=critical_skill_gap_count,
        interview_or_appraisal_gap_severity=interview_or_appraisal_gap_severity,
        week1_unsaid_delta_score=week1_unsaid_delta_score,
        promotion_readiness_gap=promotion_readiness_gap,
        workstack_delta_score=workstack_delta_score,
        ramp_up_urgency_score=ramp_up_urgency_score,
        weekly_available_hours=weekly_available_hours,
        upcoming_high_load_days=upcoming_high_load_days,
        excluded_future_outcome_fields=stripped_future_fields,
        fairness_neutralized_fields=list(FAIRNESS_NEUTRALIZED_FIELDS),
        missing_skills=missing_skills,
    )
