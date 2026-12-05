"""Post-Training Evaluation Rubric Mapper & Comparison Formatter (Member 3)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import LearningPlan, TimelineDiff


def extract_rubric_summary(plan: LearningPlan) -> list[dict[str, Any]]:
    """Return structured post-training rubric criteria for every module in a plan."""
    return [
        {
            "sequence_order": item.sequence_order,
            "module_id": item.module_id,
            "module_title": item.module_title,
            "rubric_id": item.rubric.rubric_id,
            "hands_on_deliverable": item.rubric.hands_on_deliverable,
            "pass_threshold_score": item.rubric.pass_threshold_score,
            "max_score": item.rubric.max_score,
            "reviewer_role": item.rubric.reviewer_role.value,
            "hitl_signoff_status": item.hitl_signoff_status,
        }
        for item in plan.modules
    ]


def format_plan_comparison_table(
    v1_plans: list[LearningPlan],
    v2_plans: list[LearningPlan],
    diffs: list[TimelineDiff],
) -> list[dict[str, Any]]:
    """Format Before (v1) vs After (v2) schedule comparisons for UI & PDF Report."""
    v2_by_emp = {p.employee_id: p for p in v2_plans}
    diff_by_emp = {d.employee_id: d for d in diffs}

    rows: list[dict[str, Any]] = []
    for p1 in v1_plans:
        p2 = v2_by_emp.get(p1.employee_id)
        diff = diff_by_emp.get(p1.employee_id)
        v1_end = p1.modules[-1].planned_end_date.isoformat() if p1.modules else "—"
        v2_end = p2.modules[-1].planned_end_date.isoformat() if (p2 and p2.modules) else v1_end
        total_shift_days = (
            (p2.modules[-1].planned_end_date - p1.modules[-1].planned_end_date).days
            if (p1.modules and p2 and p2.modules)
            else 0
        )
        reviewers = sorted({m.rubric.reviewer_role.value for m in p1.modules})
        rows.append(
            {
                "employee_id": p1.employee_id,
                "track": p1.track.value,
                "module_count": len(p1.modules),
                "old_weekly_hours": p1.weekly_bandwidth_hours,
                "new_weekly_hours": p2.weekly_bandwidth_hours if p2 else p1.weekly_bandwidth_hours,
                "v1_completion_date": v1_end,
                "v2_completion_date": v2_end,
                "total_shift_days": total_shift_days,
                "prerequisites_preserved": diff.prerequisites_preserved if diff else True,
                "sme_reviewers": ", ".join(reviewers),
            }
        )
    return rows
