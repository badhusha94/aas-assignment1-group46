"""Prerequisite-Aware DAG Learning Plan Generator (Member 3)."""

from __future__ import annotations

import math
import sys
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import (
    FeatureVector,
    JourneyTrack,
    LearningModule,
    LearningPlan,
    ModuleScheduleItem,
)


def topological_sort_modules(
    selected_modules: list[LearningModule],
    catalogue_by_id: dict[str, LearningModule],
) -> list[LearningModule]:
    """Expand transitive prerequisites and order modules via Kahn's algorithm."""
    needed: dict[str, LearningModule] = {}
    stack = list(selected_modules)
    while stack:
        mod = stack.pop()
        if mod.module_id in needed:
            continue
        needed[mod.module_id] = mod
        for pre_id in mod.prerequisites:
            if pre_id in catalogue_by_id:
                stack.append(catalogue_by_id[pre_id])

    indegree: dict[str, int] = {mid: 0 for mid in needed}
    dependents: dict[str, list[str]] = {mid: [] for mid in needed}

    for mid, mod in needed.items():
        for pre_id in mod.prerequisites:
            if pre_id in needed:
                dependents[pre_id].append(mid)
                indegree[mid] += 1

    queue = deque(sorted(mid for mid, deg in indegree.items() if deg == 0))
    ordered: list[LearningModule] = []

    while queue:
        cur = queue.popleft()
        ordered.append(needed[cur])
        for nxt in sorted(dependents[cur]):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    if len(ordered) != len(needed):
        raise ValueError("Cycle detected in learning module prerequisite DAG")

    return ordered


def generate_learning_plan(
    features: FeatureVector,
    modules: list[LearningModule],
    start_date: date | None = None,
) -> LearningPlan:
    """Generate a prerequisite-ordered, rubric-attached LearningPlan from a FeatureVector."""
    catalogue_by_id = {m.module_id: m for m in modules}
    missing = set(features.missing_skills)

    matched = [
        m
        for m in modules
        if features.track in m.track_tags and (set(m.skills_covered) & missing)
    ]
    if not matched:
        matched = [m for m in modules if features.track in m.track_tags]

    ordered = topological_sort_modules(matched, catalogue_by_id)
    bw = max(0.5, float(features.weekly_available_hours))
    cursor = start_date or date(2026, 12, 1)

    items: list[ModuleScheduleItem] = []
    for idx, mod in enumerate(ordered, start=1):
        days_needed = max(1, math.ceil((mod.duration_hours / bw) * 7))
        end_dt = cursor + timedelta(days=days_needed)
        items.append(
            ModuleScheduleItem(
                sequence_order=idx,
                module_id=mod.module_id,
                module_title=mod.title,
                duration_hours=mod.duration_hours,
                planned_start_date=cursor,
                planned_end_date=end_dt,
                evaluation_checkpoint_date=end_dt + timedelta(days=2),
                rubric=mod.rubric,
                hitl_signoff_status="PENDING_HUMAN_REVIEW",
            )
        )
        cursor = end_dt

    track_rationale = {
        JourneyTrack.ONBOARDING: "Onboarding ramp-up incorporating official JD gaps and Week-1 unsaid operational rules",
        JourneyTrack.PROMOTION: "Promotion readiness plan targeting L3 architecture trade-offs, DR FinOps, and ARB defense (HITL-reviewed)",
        JourneyTrack.WORKSTACK_POC: "High-urgency PoC ramp-up transitioning work-stack to Python, FastAPI, Vector DB, and RAG Evaluation",
    }[features.track]

    return LearningPlan(
        plan_id=f"PLAN-{features.employee_id}-V1",
        employee_id=features.employee_id,
        track=features.track,
        plan_version=1,
        generated_at=datetime.now(timezone.utc),
        weekly_bandwidth_hours=bw,
        hitl_approval_required=True,
        hitl_approved_by=None,
        rationale_summary=f"{track_rationale}. Missing skills addressed: {', '.join(features.missing_skills) or 'core track'}.",
        modules=items,
    )
