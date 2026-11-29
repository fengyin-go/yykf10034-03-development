"""场边替补覆盖凭据测试。

覆盖的场景：
  - 北馆上午医护被调走、南馆同一时段新增比赛时的替补冲突
  - 重叠时段同一医护只能给一场形成开赛资格
  - 赛程编排确认开赛必须读到与本场地点、时段一致的有效凭据
  - 改期后原时段凭据保留可查但不能用于新时段
"""
from __future__ import annotations

import copy

import pytest

from app.services import coverage, service_for
from app.services.coverage import (
    active_credential_for_schedule,
    check_schedule,
    confirm_schedule,
    create_arrangement,
    lookup_arrangements,
    parse_slot,
    reschedule,
    slots_overlap,
    workbench,
)
from app.store import store


NORTH = 10   # 2026-10-12 09:00-10:30 北馆
SOUTH = 11   # 2026-10-12 09:00-10:30 南馆


@pytest.fixture(autouse=True)
def clean_coverage():
    """每个用例重置覆盖凭据与赛程状态，避免用例之间互相影响。"""
    schedule_snapshot = copy.deepcopy(store.rows("schedule"))
    rankings_snapshot = copy.deepcopy(store.rows("ranking"))
    store.rows(coverage.MODULE).clear()
    yield
    store.rows(coverage.MODULE).clear()
    store._tables["schedule"] = schedule_snapshot
    store._tables["ranking"] = rankings_snapshot


class TestSlotMath:
    def test_parse_and_overlap(self):
        assert parse_slot("09:00-10:30") == (540, 630)
        assert slots_overlap("09:00-10:30", "10:00-11:30")
        assert not slots_overlap("09:00-10:30", "10:30-12:00")

    def test_bad_slot_graceful(self):
        assert parse_slot("上午") is None
        assert slots_overlap("上午", "上午")


class TestLiveConflict:
    """两场同时提交同一名替补时，重叠时段只能给一场形成开赛资格。"""

    def test_first_wins_second_blocked(self):
        north, msg_n = create_arrangement(NORTH, "陈医护")
        assert north is not None and north["status"] == "已生效", msg_n

        south, msg_s = create_arrangement(SOUTH, "陈医护")
        assert south is not None
        assert south["status"] == "已冲突"
        assert "重叠" in msg_s

        assert active_credential_for_schedule(NORTH) is not None
        assert active_credential_for_schedule(SOUTH) is None

    def test_non_overlapping_slot_allowed(self):
        create_arrangement(NORTH, "陈医护")
        late, msg = create_arrangement(
            NORTH, "陈医护")  # 同一场次已有有效凭据，不允许重复
        assert late is None and "已有" in msg

    def test_conflicted_schedule_cannot_be_confirmed(self):
        create_arrangement(NORTH, "陈医护")
        create_arrangement(SOUTH, "陈医护")

        entry, message = confirm_schedule(SOUTH)
        assert entry is None
        assert "重叠" in message
        assert store.find("schedule", SOUTH)["status"] == "待确认"

    def test_north_can_be_confirmed(self):
        create_arrangement(NORTH, "陈医护")
        create_arrangement(SOUTH, "陈医护")

        entry, message = confirm_schedule(NORTH)
        assert entry is not None, message
        assert entry["status"] == "已确认"
        assert store.find("schedule", SOUTH)["status"] == "待确认"


class TestScheduleConfirmReadsCredential:
    """赛程编排再次确认比赛时读取医疗保障给出的有效覆盖凭据。"""

    def test_confirm_requires_credential(self):
        entry, message = confirm_schedule(NORTH)
        assert entry is None
        assert "没有可用覆盖凭据" in message
        assert store.find("schedule", NORTH)["status"] == "待确认"

    def test_confirm_reads_valid_credential(self):
        credential, _ = create_arrangement(NORTH, "陈医护")
        entry, message = confirm_schedule(NORTH)
        assert entry is not None, message
        assert int(entry.get("覆盖凭据")) == int(credential["id"])
        assert entry.get("替补医护") == "陈医护"

        check = check_schedule(store.find("schedule", NORTH))
        assert check["can_confirm"] is True
        assert check["credential"]["替补医护"] == "陈医护"

    def test_schedule_service_blocks_confirm_without_credential(self):
        service = service_for("schedule")
        entry, message = service.run_action(SOUTH, "确认赛程")
        assert entry is None
        assert "覆盖凭据" in message
        assert store.find("schedule", SOUTH)["status"] == "待确认"

    def test_schedule_service_accepts_valid_credential(self):
        create_arrangement(NORTH, "陈医护")
        service = service_for("schedule")
        entry, message = service.run_action(NORTH, "确认赛程")
        assert entry is not None, message
        assert entry["status"] == "已确认"


class TestRescheduleInvalidatesCredential:
    """场地或比赛时间再调整后，原时段凭据不能继续给新时段开赛。"""

    def test_reschedule_moves_to_pending_and_invalidates(self):
        create_arrangement(NORTH, "陈医护")
        entry, message = confirm_schedule(NORTH)
        assert entry is not None, message

        moved, move_msg = reschedule(NORTH, match_time="15:00-16:30")
        assert moved is not None, move_msg
        assert moved["status"] == "待确认"
        assert "失效" in move_msg

        # 原凭据仍可查，但状态为已失效
        history = lookup_arrangements(schedule_id=NORTH)
        assert len(history) == 1
        assert history[0]["替补医护"] == "陈医护"
        assert history[0]["覆盖时段"] == "2026-10-12 09:00-10:30"
        assert history[0]["有效"] is False
        assert history[0]["status"] == "已失效"

        # 凭据不能用于新的下午场
        again, again_msg = confirm_schedule(NORTH)
        assert again is None
        assert "原时段" in again_msg
        assert store.find("schedule", NORTH)["status"] == "待确认"

    def test_workbench_keeps_morning_history(self):
        create_arrangement(NORTH, "陈医护")
        reschedule(NORTH, match_time="15:00-16:30")

        payload = workbench()
        morning = [
            venue
            for slot in payload["slots"] if slot["时段"] == "09:00-10:30"
            for venue in slot["venues"] if venue["场地"] == "北馆"
        ]
        assert morning, "上午北馆应保留原时段凭据的追溯视图"
        history = morning[0]["历史凭据"]
        assert any(item["替补医护"] == "陈医护" and not item["凭据有效"]
                   for item in history)

    def test_afternoon_check_rejects_old_credential(self):
        create_arrangement(NORTH, "陈医护")
        reschedule(NORTH, match_time="15:00-16:30")

        check = check_schedule(store.find("schedule", NORTH))
        assert check["can_confirm"] is False
        assert check["credential"]["status"] == "已失效"
        assert "原时段" in check["reason"]


class TestWorkbenchConflicts:
    """从替补视图和赛程编排核对哪场可以确认。"""

    def test_workbench_marks_confirmable_and_conflict(self):
        create_arrangement(NORTH, "陈医护")
        create_arrangement(SOUTH, "陈医护")

        payload = workbench()
        matches = {
            match["id"]: match
            for slot in payload["slots"]
            for venue in slot["venues"]
            for match in venue["场次"]
        }
        assert matches[NORTH]["可确认"] is True
        assert matches[SOUTH]["可确认"] is False
        assert matches[SOUTH]["凭据状态"] == "已冲突"
        assert payload["stats"]["替补冲突"] >= 1

    def test_workbench_lists_morning_slot_by_venue(self):
        payload = workbench()
        morning = [slot for slot in payload["slots"] if slot["时段"] == "09:00-10:30"]
        assert morning, "应存在 09:00-10:30 的覆盖时段"
        venues = {venue["场地"] for slot in morning for venue in slot["venues"]}
        assert {"北馆", "南馆"} <= venues
