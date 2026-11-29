"""场边替补覆盖服务：按比赛场地和时间安排替补医护，并签发开赛覆盖凭据。

业务约束：
  - 一名替补医护在同一重叠时段只能为一场比赛形成开赛资格；
  - 凭据绑定签发时的比赛日期、比赛时间和比赛场地；
  - 赛程改期/换场地后，原凭据保留可查，但不能再用于新时段开赛；
  - 赛程编排确认开赛时必须读到与本场地点、时段完全一致的有效凭据。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.store import store

MODULE = "coverage"
ENTITY = "覆盖凭据"

STATUS_BOOKED = "已生效"
STATUS_VERIFIED = "已核验"
STATUS_CONFLICT = "已冲突"
STATUS_INVALID = "已失效"
STATUS_RELEASED = "已撤销"
ACTIVE_STATUSES = {STATUS_BOOKED, STATUS_VERIFIED}

# 可派的场边替补医护（医疗记录里出现过的医护 + 常驻替补）
SUBSTITUTE_MEDICS = ["陈医护", "张医生", "李护士", "王医生", "赵医生", "急诊队"]

_TIME_PART = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _clock(text: str) -> int | None:
    match = _TIME_PART.match(str(text or ""))
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def parse_slot(text: str) -> tuple[int, int] | None:
    """把「09:00-10:30」解析成分钟区间，无法解析时返回 None。"""
    parts = re.split(r"\s*(?:-|~|—|至)\s*", str(text or "").strip())
    if len(parts) != 2:
        return None
    start, end = _clock(parts[0]), _clock(parts[1])
    if start is None or end is None or end <= start:
        return None
    return start, end


def slots_overlap(left: str, right: str) -> bool:
    """两个「HH:MM-HH:MM」时段是否重叠；无法解析时退化为字符串相等。"""
    a, b = parse_slot(left), parse_slot(right)
    if a is None or b is None:
        return str(left).strip() == str(right).strip()
    return a[0] < b[1] and b[0] < a[1]


def _schedule_slot(schedule: dict[str, Any]) -> str:
    return f"{schedule.get('比赛日期', '')} {schedule.get('比赛时间', '')}".strip()


def _credential_slot(row: dict[str, Any]) -> str:
    return f"{row.get('比赛日期', '')} {row.get('比赛时间', '')}".strip()


def _medic_of(row: dict[str, Any]) -> str:
    return str(row.get("替补医护", "")).strip()


def _rows() -> list[dict[str, Any]]:
    return store.rows(MODULE)


def _find(row_id: int) -> dict[str, Any] | None:
    for row in _rows():
        if int(row.get("id", 0)) == int(row_id):
            return row
    return None


def _next_id() -> int:
    return max((int(row.get("id", 0)) for row in _rows()), default=0) + 1


def _linked_schedule(row: dict[str, Any]) -> dict[str, Any] | None:
    try:
        schedule_id = int(row.get("关联赛程", 0))
    except (TypeError, ValueError):
        return None
    return store.find("schedule", schedule_id)


def _same_slot_as_schedule(row: dict[str, Any], schedule: dict[str, Any]) -> bool:
    return (
        str(row.get("比赛日期", "")) == str(schedule.get("比赛日期", ""))
        and str(row.get("比赛时间", "")) == str(schedule.get("比赛时间", ""))
        and str(row.get("比赛场地", "")) == str(schedule.get("比赛场地", ""))
    )


def validity(row: dict[str, Any]) -> tuple[bool, str]:
    """返回凭据当前是否仍可用于开赛核验，以及原因。"""
    if row.get("status") == STATUS_RELEASED:
        return False, str(row.get("失效原因") or "替补安排已撤销")
    if row.get("status") == STATUS_CONFLICT:
        return False, str(row.get("失效原因") or "替补时段冲突，本场未形成开赛资格")
    if row.get("status") == STATUS_INVALID:
        return False, str(row.get("失效原因") or "覆盖凭据已失效")
    if row.get("status") not in ACTIVE_STATUSES:
        return False, f"凭据状态「{row.get('status', '')}」不可用于开赛"
    schedule = _linked_schedule(row)
    if schedule is None:
        return False, "关联赛程不存在或已归档"
    if not _same_slot_as_schedule(row, schedule):
        return False, (
            f"赛程已调整为 {_schedule_slot(schedule)} {schedule.get('比赛场地', '')}，"
            f"凭据覆盖的是 {_credential_slot(row)} {row.get('比赛场地', '')}"
        )
    return True, "有效"


def active_credential_for_schedule(schedule_id: int) -> dict[str, Any] | None:
    """找到某场次当前有效（且场地/时段仍对得上）的覆盖凭据。"""
    for row in _rows():
        if int(row.get("关联赛程", 0)) != int(schedule_id):
            continue
        if row.get("status") not in ACTIVE_STATUSES:
            continue
        valid, _ = validity(row)
        if valid:
            return row
    return None


def latest_credential_for_schedule(schedule_id: int) -> dict[str, Any] | None:
    candidates = [
        row for row in _rows()
        if int(row.get("关联赛程", 0)) == int(schedule_id)
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda row: int(row.get("id", 0)))


def _overlapping_credentials(medic: str, slot: str, schedule_id: int | None = None
                             ) -> list[dict[str, Any]]:
    overlaps: list[dict[str, Any]] = []
    for row in _rows():
        if row.get("status") not in ACTIVE_STATUSES:
            continue
        if _medic_of(row) != medic:
            continue
        if schedule_id is not None and int(row.get("关联赛程", 0)) == int(schedule_id):
            continue
        if not slots_overlap(_credential_slot(row), slot):
            continue
        valid, _ = validity(row)
        if not valid:
            continue
        overlaps.append(row)
    return overlaps


def _conflict_hint(rows: list[dict[str, Any]]) -> str:
    parts = []
    for row in rows:
        parts.append(
            f"赛程 {row.get('关联赛程')}（{row.get('对阵双方', '')}·{row.get('比赛场地', '')}"
            f" {_credential_slot(row)}）"
        )
    return "；".join(parts)


def create_arrangement(schedule_id: int, medic: str, operator: str = "值班医疗协调人"
                       ) -> tuple[dict[str, Any] | None, str]:
    """提交场边替补安排：重叠时段同一医护只会给一场形成开赛资格。"""
    schedule = store.find("schedule", int(schedule_id))
    if schedule is None:
        return None, f"赛程单 {schedule_id} 不存在或已归档"
    medic = str(medic or "").strip()
    if not medic:
        return None, "请先选择替补医护"
    if schedule.get("status") == "已结束":
        return None, "比赛已结束，不能再安排场边替补"
    if schedule.get("status") == "已确认":
        return None, "该场次已确认开赛，如需更换替补请先调整比赛时间"
    if not str(schedule.get("比赛日期", "")).strip() or not str(schedule.get("比赛时间", "")).strip():
        return None, "该场次缺少比赛日期或比赛时间，无法安排场边替补"
    if not str(schedule.get("比赛场地", "")).strip():
        return None, "该场次缺少比赛场地，无法安排场边替补"

    existing = active_credential_for_schedule(int(schedule_id))
    if existing is not None:
        return None, (
            f"该场次已有替补「{existing.get('替补医护', '')}」的覆盖凭据，"
            "如需更换请先撤销原安排"
        )

    slot = _schedule_slot(schedule)
    overlaps = _overlapping_credentials(medic, slot, schedule_id=int(schedule_id))
    now = _now()
    if overlaps:
        row = {
            "id": _next_id(),
            "status": STATUS_CONFLICT,
            "pending": False,
            "abnormal": True,
            "关联赛程": int(schedule_id),
            "关联赛事": str(schedule.get("关联赛事", "")),
            "轮次": str(schedule.get("轮次", "")),
            "对阵双方": str(schedule.get("对阵双方", "")),
            "比赛日期": str(schedule.get("比赛日期", "")),
            "比赛时间": str(schedule.get("比赛时间", "")),
            "比赛场地": str(schedule.get("比赛场地", "")),
            "覆盖时段": slot,
            "替补医护": medic,
            "生效状态": "冲突",
            "登记时间": now,
            "登记人": operator,
            "核验时间": "",
            "失效原因": (
                f"与{_conflict_hint(overlaps)}的「{medic}」安排时段重叠，"
                "重叠时段只能给一场形成开赛资格"
            ),
            "备注说明": "",
        }
        _rows().append(row)
        return row, (
            f"替补冲突：{medic} 在 {slot} 已被{_conflict_hint(overlaps)}占用，"
            "重叠时段只能给一场形成开赛资格，本场未取得开赛资格"
        )

    row = {
        "id": _next_id(),
        "status": STATUS_BOOKED,
        "pending": False,
        "abnormal": False,
        "关联赛程": int(schedule_id),
        "关联赛事": str(schedule.get("关联赛事", "")),
        "轮次": str(schedule.get("轮次", "")),
        "对阵双方": str(schedule.get("对阵双方", "")),
        "比赛日期": str(schedule.get("比赛日期", "")),
        "比赛时间": str(schedule.get("比赛时间", "")),
        "比赛场地": str(schedule.get("比赛场地", "")),
        "覆盖时段": slot,
        "替补医护": medic,
        "生效状态": "有效",
        "登记时间": now,
        "登记人": operator,
        "核验时间": "",
        "失效原因": "",
        "备注说明": "",
    }
    _rows().append(row)
    return row, (
        f"已为赛程 {schedule_id}（{schedule.get('比赛场地', '')} {slot}）"
        f"安排替补医护「{medic}」，覆盖凭据已生效"
    )


def release_arrangement(arrangement_id: int) -> tuple[dict[str, Any] | None, str]:
    """撤销尚未用于开赛核验的替补安排。"""
    row = _find(arrangement_id)
    if row is None:
        return None, f"替补安排 {arrangement_id} 不存在"
    if row.get("status") not in ACTIVE_STATUSES:
        return None, f"替补安排当前状态「{row.get('status', '')}」，无需撤销"
    schedule = _linked_schedule(row)
    if row.get("status") == STATUS_VERIFIED and schedule and schedule.get("status") == "已确认":
        return None, "该场次已确认开赛，不能直接撤销覆盖凭据，请先调整比赛时间"
    row["status"] = STATUS_RELEASED
    row["生效状态"] = "无效"
    row["pending"] = False
    row["失效原因"] = "值班医疗协调人撤销了该替补安排"
    row["备注说明"] = f"撤销时间：{_now()}"
    return row, f"已撤销「{row.get('替补医护', '')}」对赛程 {row.get('关联赛程')} 的替补安排"


def check_schedule(schedule: dict[str, Any]) -> dict[str, Any]:
    """核对某场次的覆盖凭据，供赛程编排确认开赛前读取。"""
    schedule_id = int(schedule.get("id", 0))
    latest = latest_credential_for_schedule(schedule_id)
    active = active_credential_for_schedule(schedule_id)
    history = [
        _credential_view(row)
        for row in _rows()
        if int(row.get("关联赛程", 0)) == schedule_id
    ]
    history.sort(key=lambda item: int(item.get("id", 0)), reverse=True)

    if schedule.get("status") == "已结束":
        can_confirm, reason = False, "比赛已结束"
    elif active is not None:
        can_confirm, reason = True, "有效覆盖凭据已就位，可确认开赛"
    elif latest is not None:
        valid, why = validity(latest)
        can_confirm, reason = False, why if not valid else "覆盖凭据不可用"
    else:
        can_confirm, reason = False, "没有可用覆盖凭据，场次留在待确认"

    credential = _credential_view(latest) if latest else None
    return {
        "schedule": dict(schedule),
        "credential": credential,
        "active_credential": _credential_view(active) if active else None,
        "can_confirm": can_confirm,
        "reason": reason,
        "history": history,
    }


def _credential_view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    valid, why = validity(row)
    schedule = _linked_schedule(row)
    return {
        "id": int(row.get("id", 0)),
        "关联赛程": int(row.get("关联赛程", 0)),
        "关联赛事": row.get("关联赛事", ""),
        "轮次": row.get("轮次", ""),
        "对阵双方": row.get("对阵双方", ""),
        "比赛日期": row.get("比赛日期", ""),
        "比赛时间": row.get("比赛时间", ""),
        "比赛场地": row.get("比赛场地", ""),
        "覆盖时段": row.get("覆盖时段", _credential_slot(row)),
        "替补医护": row.get("替补医护", ""),
        "status": row.get("status", ""),
        "生效状态": row.get("生效状态", ""),
        "有效": valid,
        "有效性说明": why,
        "登记时间": row.get("登记时间", ""),
        "登记人": row.get("登记人", ""),
        "核验时间": row.get("核验时间", ""),
        "失效原因": row.get("失效原因", ""),
        "当前赛程时段": _schedule_slot(schedule) if schedule else "",
        "当前赛程场地": str(schedule.get("比赛场地", "")) if schedule else "",
        "当前赛程状态": str(schedule.get("status", "")) if schedule else "",
    }


def schedule_checks() -> list[dict[str, Any]]:
    checks = [check_schedule(schedule) for schedule in store.rows("schedule")]
    checks.sort(key=lambda item: int(item["schedule"].get("id", 0)))
    return checks


def lookup_arrangements(schedule_id: int | None = None, medic: str | None = None,
                        include_invalid: bool = True) -> list[dict[str, Any]]:
    """值班医疗协调人按原比赛追溯：替补是谁、覆盖哪个时段、现在是否有效。"""
    items: list[dict[str, Any]] = []
    for row in _rows():
        if schedule_id is not None and int(row.get("关联赛程", 0)) != int(schedule_id):
            continue
        if medic and medic.casefold() not in _medic_of(row).casefold():
            continue
        view = _credential_view(row)
        if view is None:
            continue
        if not include_invalid and not view["有效"]:
            continue
        items.append(view)
    items.sort(key=lambda item: int(item["id"]))
    return items


def confirm_schedule(schedule_id: int, operator: str = "赛事经理"
                     ) -> tuple[dict[str, Any] | None, str]:
    """赛程编排确认开赛：只接受与本场地点、时段完全一致的有效覆盖凭据。"""
    schedule = store.find("schedule", int(schedule_id))
    if schedule is None:
        return None, f"赛程单 {schedule_id} 不存在或已归档"
    if schedule.get("status") == "已结束":
        return None, "比赛已结束，不能确认开赛"

    credential = active_credential_for_schedule(int(schedule_id))
    if credential is None:
        latest = latest_credential_for_schedule(int(schedule_id))
        if latest is not None:
            _, why = validity(latest)
            return None, (
                f"覆盖凭据不可用：{why}。该凭据不能用于当前场次，场次留在待确认"
            )
        return None, "没有可用覆盖凭据，场次留在待确认"

    # 防御性复核：同一医护在重叠时段不能同时拥有两张有效凭据
    others = _overlapping_credentials(
        _medic_of(credential), _credential_slot(credential), schedule_id=int(schedule_id))
    if others:
        credential["status"] = STATUS_CONFLICT
        credential["生效状态"] = "冲突"
        credential["abnormal"] = True
        credential["pending"] = False
        credential["失效原因"] = (
            f"与{_conflict_hint(others)}的时段重叠，重叠时段只能给一场形成开赛资格"
        )
        return None, (
            f"替补冲突：{_medic_of(credential)} 同时覆盖了其他场次，"
            "重叠时段只能给一场形成开赛资格，本场留在待确认"
        )

    # 已经用本凭据确认过的场次不重复确认，避免重复累加排名场次
    if schedule.get("status") == "已确认" and int(schedule.get("覆盖凭据", 0) or 0) == int(
            credential.get("id", 0)):
        return schedule, (
            f"赛程已确认 | 覆盖凭据 #{credential.get('id')} 已核验："
            f"替补「{_medic_of(credential)}」覆盖 {credential.get('覆盖时段', '')} "
            f"{credential.get('比赛场地', '')}"
        )

    from app.services import service_for
    schedule_service = service_for("schedule")
    if schedule_service is None:
        return None, "赛程编排服务未注册"
    entry, message = schedule_service.run_action(int(schedule_id), "确认赛程")
    if entry is None:
        return None, message

    credential["status"] = STATUS_VERIFIED
    credential["生效状态"] = "有效"
    credential["pending"] = False
    credential["abnormal"] = False
    credential["核验时间"] = _now()
    credential["核验人"] = operator
    entry["覆盖凭据"] = int(credential.get("id", 0))
    entry["替补医护"] = _medic_of(credential)

    detail = (
        f"已核对覆盖凭据 #{credential.get('id')}：替补「{_medic_of(credential)}」"
        f"覆盖 {credential.get('覆盖时段', '')} {credential.get('比赛场地', '')}，凭据有效"
    )
    return entry, f"赛程已确认 | {detail}"


def reschedule(schedule_id: int, match_date: str | None = None,
               match_time: str | None = None, venue: str | None = None
               ) -> tuple[dict[str, Any] | None, str]:
    """调整比赛日期/时间/场地：原时段凭据保留可查，但立即失效。"""
    schedule = store.find("schedule", int(schedule_id))
    if schedule is None:
        return None, f"赛程单 {schedule_id} 不存在或已归档"
    if schedule.get("status") == "已结束":
        return None, "比赛已结束，不能再调整时间"

    new_date = str(match_date or schedule.get("比赛日期", "")).strip()
    new_time = str(match_time or schedule.get("比赛时间", "")).strip()
    new_venue = str(venue or schedule.get("比赛场地", "")).strip()
    if not new_date or not new_time or not new_venue:
        return None, "比赛日期、比赛时间和比赛场地都不能为空"
    if parse_slot(new_time) is None:
        return None, "比赛时间需使用「HH:MM-HH:MM」格式，例如 14:00-15:30"

    old_slot = f"{_schedule_slot(schedule)} {schedule.get('比赛场地', '')}".strip()
    schedule["比赛日期"] = new_date
    schedule["比赛时间"] = new_time
    schedule["比赛场地"] = new_venue
    if schedule.get("status") == "已确认":
        schedule["status"] = "待确认"
        schedule["pending"] = True
    schedule.pop("覆盖凭据", None)
    schedule.pop("替补医护", None)
    schedule["备注说明"] = (
        f"由 {old_slot} 调整至 {new_date} {new_time} {new_venue}；原时段覆盖凭据不能用于新时段"
    )

    invalidated = invalidate_for_schedule(
        int(schedule_id),
        f"赛程由 {old_slot} 调整至 {new_date} {new_time} {new_venue}，"
        "原时段凭据不能用于新时段",
    )
    message = f"赛程已调整至 {new_date} {new_time} {new_venue}，场次回到待确认"
    if invalidated:
        message += f"；{invalidated} 张原时段覆盖凭据已失效（仍可从原比赛查询）"
    return schedule, message


def invalidate_for_schedule(schedule_id: int, reason: str) -> int:
    """赛程改期/换场地后作废关联凭据，保留原始覆盖时段供追溯。"""
    count = 0
    for row in _rows():
        if int(row.get("关联赛程", 0)) != int(schedule_id):
            continue
        if row.get("status") not in ACTIVE_STATUSES:
            continue
        row["status"] = STATUS_INVALID
        row["生效状态"] = "无效"
        row["pending"] = False
        row["失效原因"] = reason
        row["备注说明"] = f"失效时间：{_now()}"
        count += 1
    return count


def workbench() -> dict[str, Any]:
    """按比赛场地和时间汇总的场边替补工作台。"""
    schedules = store.rows("schedule")
    credentials = _rows()

    slots: dict[tuple[str, str], dict[str, Any]] = {}
    venue_index: dict[tuple[str, str, str], dict[str, Any]] = {}

    def slot_bucket(date: str, time: str) -> dict[str, Any]:
        key = (date, time)
        if key not in slots:
            slots[key] = {"日期": date, "时段": time, "venues": []}
        return slots[key]

    def venue_bucket(date: str, time: str, venue: str) -> dict[str, Any]:
        bucket = slot_bucket(date, time)
        key = (date, time, venue)
        if key not in venue_index:
            item = {"场地": venue, "场次": [], "历史凭据": []}
            venue_index[key] = item
            bucket["venues"].append(item)
        return venue_index[key]

    for schedule in schedules:
        date = str(schedule.get("比赛日期", ""))
        time = str(schedule.get("比赛时间", ""))
        venue = str(schedule.get("比赛场地", ""))
        if not date or not time:
            continue
        bucket = venue_bucket(date, time, venue)
        credential = active_credential_for_schedule(int(schedule.get("id", 0)))
        latest = latest_credential_for_schedule(int(schedule.get("id", 0)))
        shown = credential or latest
        view = _credential_view(shown)
        can_confirm = False
        reason = ""
        if schedule.get("status") == "已确认":
            reason = "赛程已确认"
        elif schedule.get("status") == "已结束":
            reason = "比赛已结束"
        elif credential is not None:
            can_confirm = True
            reason = "覆盖凭据有效，可确认开赛"
        elif latest is not None:
            reason = view["有效性说明"] if view else "覆盖凭据不可用"
        else:
            reason = "没有可用覆盖凭据，场次留在待确认"
        bucket["场次"].append({
            "type": "场次",
            "id": int(schedule.get("id", 0)),
            "关联赛事": schedule.get("关联赛事", ""),
            "轮次": schedule.get("轮次", ""),
            "对阵双方": schedule.get("对阵双方", ""),
            "比赛日期": date,
            "比赛时间": time,
            "比赛场地": venue,
            "赛程状态": schedule.get("status", ""),
            "替补医护": view["替补医护"] if view else "",
            "覆盖时段": view["覆盖时段"] if view else "",
            "凭据编号": view["id"] if view else None,
            "凭据状态": view["status"] if view else "",
            "凭据有效": bool(view["有效"]) if view else False,
            "可确认": can_confirm,
            "说明": reason,
            "凭据历史": view["有效性说明"] if view else "",
        })

    # 已改期的凭据：仍归到它当初覆盖的上午场地/时段，供追溯查询
    for row in credentials:
        view = _credential_view(row)
        if view is None:
            continue
        schedule = _linked_schedule(row)
        if schedule is not None and _same_slot_as_schedule(row, schedule):
            continue
        date = str(row.get("比赛日期", ""))
        time = str(row.get("比赛时间", ""))
        venue = str(row.get("比赛场地", ""))
        if not date or not time:
            continue
        bucket = venue_bucket(date, time, venue)
        bucket["历史凭据"].append({
            "type": "历史凭据",
            "凭据编号": view["id"],
            "关联赛程": view["关联赛程"],
            "关联赛事": view["关联赛事"],
            "对阵双方": view["对阵双方"],
            "替补医护": view["替补医护"],
            "覆盖时段": view["覆盖时段"],
            "比赛场地": view["比赛场地"],
            "凭据状态": view["status"],
            "凭据有效": view["有效"],
            "有效性说明": view["有效性说明"],
            "当前赛程时段": view["当前赛程时段"],
            "当前赛程场地": view["当前赛程场地"],
            "当前赛程状态": view["当前赛程状态"],
        })

    slot_list = []
    for bucket in slots.values():
        bucket["venues"].sort(key=lambda item: str(item["场地"]))
        for venue in bucket["venues"]:
            venue["场次"].sort(key=lambda item: int(item["id"]))
        slot_list.append(bucket)
    slot_list.sort(key=lambda item: (str(item["日期"]), str(item["时段"])))

    all_matches = [match for slot in slot_list for venue in slot["venues"]
                   for match in venue["场次"]]
    conflicts = [
        match for match in all_matches
        if match["凭据状态"] == STATUS_CONFLICT
    ]
    missing = [
        match for match in all_matches
        if match["赛程状态"] not in ("已确认", "已结束") and not match["凭据有效"]
    ]
    stats = {
        "时段数": len(slot_list),
        "场次数": len(all_matches),
        "有效凭据": sum(1 for match in all_matches if match["凭据有效"]),
        "替补冲突": len(conflicts),
        "缺少凭据": len(missing),
        "已确认": sum(1 for match in all_matches if match["赛程状态"] == "已确认"),
    }

    medics = list(dict.fromkeys(
        [medic for medic in SUBSTITUTE_MEDICS]
        + [str(row.get("医护人员", "")).strip() for row in store.rows("medical")
           if str(row.get("医护人员", "")).strip()
           and "样例" not in str(row.get("医护人员", ""))]
    ))

    return {
        "slots": slot_list,
        "medics": medics,
        "stats": stats,
        "conflicts": conflicts,
    }
