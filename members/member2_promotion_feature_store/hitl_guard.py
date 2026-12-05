"""Human-in-the-Loop (HITL) promotion & probation governance guard."""

from __future__ import annotations

from contracts.schemas import GovernanceRole, LearningPlan

BLOCKED_AUTOMATED_ACTIONS = frozenset(
    {"AUTO_APPROVE_PROMOTION", "AUTO_FAIL_PROBATION"}
)
ALLOWED_HITL_ROLES = frozenset(
    {GovernanceRole.MANAGER, GovernanceRole.LD_PARTNER}
)
HITL_VIOLATION_MESSAGE = (
    "HITL Violation: Human manager/L&D review required; "
    "AI never auto-approves promotions or fails probation."
)


def validate_hitl_action(
    plan: LearningPlan,
    action: str,
    actor_role: GovernanceRole | None,
) -> bool:
    """Enforce HITL governance: block automated HR decisions and unauthorized actor roles.

    Args:
        plan: Learning plan subject to governance review.
        action: Requested governance action string.
        actor_role: Role of the actor initiating the action (None for automated AI/system calls).

    Returns:
        True if the action is permitted for the given human governance role.

    Raises:
        PermissionError: On automated HR actions or missing/unauthorized governance roles.
    """
    normalized_action = action.strip().upper()
    if (
        normalized_action in BLOCKED_AUTOMATED_ACTIONS
        or actor_role is None
        or actor_role not in ALLOWED_HITL_ROLES
    ):
        raise PermissionError(HITL_VIOLATION_MESSAGE)

    return bool(plan.plan_id)
