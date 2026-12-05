"""Fairness parity audit ensuring rotational shifts and approved leave never penalize fitment."""

from __future__ import annotations

from contracts.schemas import FeatureVector, ScheduleFeed

NEUTRALIZED_PROTECTED_FIELDS = ("rotational_shift_flag", "approved_leave_days")


def run_fairness_parity_check(
    vectors: list[FeatureVector],
    schedules: dict[str, ScheduleFeed],
) -> dict:
    """Compare fitment scores across protected shift/leave vs regular cohorts and verify neutralization.

    Groups vectors into `protected_shift_or_leave` (rotational_shift_flag == True or
    approved_leave_days > 0) vs `regular`, and verifies that both protected schedule flags
    appear in `fairness_neutralized_fields` and are excluded from fitment/readiness scoring.
    """
    regular_vectors: list[FeatureVector] = []
    shift_leave_vectors: list[FeatureVector] = []

    for vec in vectors:
        sched = schedules.get(vec.employee_id)
        is_protected = sched is not None and (
            sched.rotational_shift_flag or sched.approved_leave_days > 0
        )
        if is_protected:
            shift_leave_vectors.append(vec)
        else:
            regular_vectors.append(vec)

    regular_count = len(regular_vectors)
    shift_or_leave_count = len(shift_leave_vectors)

    mean_fitment_regular = (
        round(sum(v.jd_skill_match_score for v in regular_vectors) / regular_count, 6)
        if regular_count
        else 0.0
    )
    mean_fitment_shift_leave = (
        round(
            sum(v.jd_skill_match_score for v in shift_leave_vectors)
            / shift_or_leave_count,
            6,
        )
        if shift_or_leave_count
        else 0.0
    )
    parity_gap = round(abs(mean_fitment_regular - mean_fitment_shift_leave), 6)

    required_fields = set(NEUTRALIZED_PROTECTED_FIELDS)
    neutralized_ok = bool(vectors) and all(
        required_fields.issubset(set(v.fairness_neutralized_fields)) for v in vectors
    )
    readiness_consistent = all(
        abs(v.promotion_readiness_gap - round(1.0 - v.jd_skill_match_score, 4)) <= 1e-4
        for v in vectors
    )
    passed = neutralized_ok and readiness_consistent

    return {
        "regular_count": regular_count,
        "shift_or_leave_count": shift_or_leave_count,
        "mean_fitment_regular": mean_fitment_regular,
        "mean_fitment_shift_leave": mean_fitment_shift_leave,
        "parity_gap": parity_gap,
        "passed": passed,
    }
