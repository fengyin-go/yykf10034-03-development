"""赛程编排领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：
  - 确认赛程前必须读到与本场地点、时段一致的有效覆盖凭据
  - 确认赛程后自动更新排名统计的参赛场次
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class ScheduleService(BaseModuleService):
    MODULE = "schedule"
    ENTITY = "赛程单"
    OPERATION_TERM = "确认赛程"
    LIST_FIELDS = ["关联赛事", "轮次", "比赛日期", "比赛时间", "比赛场地", "对阵双方", "裁判人员", "赛程状态", "备注说明"]
    REQUIRED_FIELDS = ["关联赛事", "轮次", "比赛日期", "比赛时间", "比赛场地"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已结束"]
    ACTION_RULES = {"确认赛程": "已确认", "调整时间": "待确认", "标记结束": "已结束"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        # 开赛核验：只认与本场日期、时间、场地都对得上的有效覆盖凭据
        if action == "确认赛程" and entry.get("status") != "已结束":
            from app.services import coverage
            credential = coverage.active_credential_for_schedule(entry_id)
            if credential is None:
                latest = coverage.latest_credential_for_schedule(entry_id)
                if latest is not None:
                    _, why = coverage.validity(latest)
                    return None, f"覆盖凭据不可用：{why}。场次留在待确认"
                return None, "没有可用覆盖凭据，场次留在待确认"
            # 同一凭据已确认过的场次重复确认时不再累加跨模块统计
            if entry.get("status") == "已确认" and int(
                    entry.get("覆盖凭据", 0) or 0) == int(credential.get("id", 0)):
                return entry, (
                    f"赛程已确认 | 覆盖凭据 #{credential.get('id')} 已核验："
                    f"替补「{credential.get('替补医护', '')}」"
                    f"覆盖 {credential.get('覆盖时段', '')}"
                )
            entry["覆盖凭据"] = int(credential.get("id", 0))
            entry["替补医护"] = str(credential.get("替补医护", ""))

        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：确认赛程 → 更新排名统计参赛场次
        if action == "确认赛程":
            from app.services.cross_module import on_schedule_confirmed
            cross_logs = on_schedule_confirmed(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
