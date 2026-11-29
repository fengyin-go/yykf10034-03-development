"""场边替补覆盖工作台接口：按场地/时段排班、追溯凭据、确认开赛核验。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionPayload, ActionResult, EntryPayload
from app.services import coverage

router = APIRouter(prefix="/api", tags=["场边替补覆盖"])


def _result(entry: dict | None, message: str) -> ActionResult:
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/coverage/workbench")
def coverage_workbench() -> dict[str, object]:
    """按比赛场地和时间汇总的场边替补工作台。"""
    return coverage.workbench()


@router.get("/coverage/arrangements")
def coverage_arrangements(
    schedule_id: int | None = Query(default=None),
    medic: str | None = Query(default=None),
    include_invalid: bool = Query(default=True),
) -> dict[str, object]:
    """值班医疗协调人追溯：替补是谁、覆盖哪个时段、现在是否有效。"""
    items = coverage.lookup_arrangements(
        schedule_id=schedule_id, medic=medic, include_invalid=include_invalid)
    return {"items": items, "total": len(items)}


@router.get("/coverage/schedule/{schedule_id}/check")
def coverage_schedule_check(schedule_id: int) -> dict[str, object]:
    """赛程编排确认前读取的覆盖凭据核对结果。"""
    from app.store import store
    schedule = store.find("schedule", schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail=f"赛程单 {schedule_id} 不存在或已归档")
    return coverage.check_schedule(schedule)


@router.post("/coverage/arrangements", response_model=ActionResult)
def create_coverage_arrangement(payload: EntryPayload) -> ActionResult:
    """提交场边替补安排；重叠时段同一医护只能给一场形成开赛资格。"""
    values = payload.values
    try:
        schedule_id = int(values.get("关联赛程") or 0)
    except (TypeError, ValueError):
        return ActionResult(ok=False, message="关联赛程编号无效")
    entry, message = coverage.create_arrangement(
        schedule_id,
        str(values.get("替补医护", "")),
        str(values.get("登记人") or "值班医疗协调人"),
    )
    return _result(entry, message)


@router.post("/coverage/arrangements/{arrangement_id}/release", response_model=ActionResult)
def release_coverage_arrangement(arrangement_id: int) -> ActionResult:
    entry, message = coverage.release_arrangement(arrangement_id)
    return _result(entry, message)


@router.post("/coverage/schedule/{schedule_id}/confirm", response_model=ActionResult)
def confirm_schedule_with_coverage(schedule_id: int, payload: ActionPayload) -> ActionResult:
    """赛事经理确认开赛：必须读到与本场地点、时段一致的有效覆盖凭据。"""
    entry, message = coverage.confirm_schedule(
        schedule_id, str(payload.remark or "赛事经理"))
    return _result(entry, message)


@router.post("/coverage/schedule/{schedule_id}/reschedule", response_model=ActionResult)
def reschedule_with_coverage(schedule_id: int, payload: EntryPayload) -> ActionResult:
    """调整比赛时间/场地：原时段凭据保留可查但立即失效。"""
    values = payload.values
    entry, message = coverage.reschedule(
        schedule_id,
        str(values.get("比赛日期") or "") or None,
        str(values.get("比赛时间") or "") or None,
        str(values.get("比赛场地") or "") or None,
    )
    return _result(entry, message)
