"""Event-Driven Dynamic Schedule Recalculation Engine (Member 3)."""

from __future__ import annotations

import math
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.schemas import (
    LearningModule,
    LearningPlan,
    ModuleScheduleItem,
    ScheduleDisruptionEvent,
    TimelineDiff,
)

DEFAULT_OLTP_DB_PATH = REPO_ROOT / "storage" / "oltp" / "ld_operational.db"


def _ensure_plans_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS learning_plans (
            employee_id TEXT NOT NULL,
            plan_version INTEGER NOT NULL,
            plan_id TEXT NOT NULL,
            track TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            PRIMARY KEY (employee_id, plan_version)
        )
        """
    )


def _persist_plan_version(plan: LearningPlan, db_path: Path, is_active: bool) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        _ensure_plans_table(conn)
        if is_active:
            conn.execute(
                "UPDATE learning_plans SET is_active = 0 WHERE employee_id = ?",
                (plan.employee_id,),
            )
        conn.execute(
            """
            INSERT OR REPLACE INTO learning_plans
            (employee_id, plan_version, plan_id, track, is_active, created_at, plan_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan.employee_id,
                plan.plan_version,
                plan.plan_id,
                plan.track.value,
                1 if is_active else 0,
                plan.generated_at.isoformat(),
                plan.model_dump_json(),
            ),
        )
        conn.commit()


def verify_prerequisites_preserved(
    items: list[ModuleScheduleItem],
    modules_catalogue: list[LearningModule],
) -> bool:
    """Verify every scheduled module starts on/after all of its prerequisites end."""
    cat_map = {m.module_id: m for m in modules_catalogue}
    item_by_id = {it.module_id: it for it in items}
    for it in items:
        mod = cat_map.get(it.module_id)
        if not mod:
            continue
        for pre_id in mod.prerequisites:
            pre_item = item_by_id.get(pre_id)
            if pre_item and (
                pre_item.sequence_order >= it.sequence_order
                or pre_item.planned_end_date > it.planned_start_date
            ):
                return False
    return True


def apply_schedule_disruption(
    plan: LearningPlan,
    event: ScheduleDisruptionEvent,
    modules_catalogue: list[LearningModule],
    db_path: Path | None = None,
) -> tuple[LearningPlan, TimelineDiff]:
    """Recalculate module dates on schedule disruption without breaking prerequisites."""
    target_db = db_path or DEFAULT_OLTP_DB_PATH
    _persist_plan_version(plan, target_db, is_active=False)

    old_bw = max(0.5, float(plan.weekly_bandwidth_hours))
    new_bw = max(0.5, float(event.new_weekly_learning_hours))
    stretch_ratio = old_bw / new_bw

    new_items: list[ModuleScheduleItem] = []
    shifts: list[dict[str, Any]] = []
    cursor = plan.modules[0].planned_start_date if plan.modules else event.start_date

    for item in plan.modules:
        base_days = max(1, (item.planned_end_date - item.planned_start_date).days)
        overlaps = not (
            item.planned_end_date < event.start_date or item.planned_start_date > event.end_date
        )
        eff_days = max(base_days, math.ceil(base_days * stretch_ratio)) if overlaps else base_days

        new_start = max(cursor, item.planned_start_date)
        new_end = new_start + timedelta(days=eff_days)
        new_ckpt = new_end + timedelta(days=2)

        new_items.append(
            item.model_copy(
                update={
                    "planned_start_date": new_start,
                    "planned_end_date": new_end,
                    "evaluation_checkpoint_date": new_ckpt,
                }
            )
        )
        shifts.append(
            {
                "module_id": item.module_id,
                "baseline_days": base_days,
                "old_end_date": item.planned_end_date.isoformat(),
                "new_end_date": new_end.isoformat(),
                "delta_days": (new_end - item.planned_end_date).days,
                "old_checkpoint": item.evaluation_checkpoint_date.isoformat(),
                "new_checkpoint": new_ckpt.isoformat(),
            }
        )
        cursor = new_end

    prereqs_ok = verify_prerequisites_preserved(new_items, modules_catalogue)
    new_version = plan.plan_version + 1
    updated_plan = plan.model_copy(
        update={
            "plan_id": f"PLAN-{plan.employee_id}-V{new_version}",
            "plan_version": new_version,
            "generated_at": datetime.now(timezone.utc),
            "weekly_bandwidth_hours": new_bw,
            "rationale_summary": f"{plan.rationale_summary} | Adjusted for {event.event_id}: {event.reason}",
            "modules": new_items,
        }
    )
    _persist_plan_version(updated_plan, target_db, is_active=True)

    diff = TimelineDiff(
        plan_id=updated_plan.plan_id,
        employee_id=plan.employee_id,
        from_version=plan.plan_version,
        to_version=new_version,
        event_id=event.event_id,
        triggered_at=datetime.now(timezone.utc),
        old_weekly_hours=old_bw,
        new_weekly_hours=new_bw,
        module_shifts=shifts,
        prerequisites_preserved=prereqs_ok,
    )
    return updated_plan, diff
