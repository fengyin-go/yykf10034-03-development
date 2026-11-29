"""业务路由汇总：专用路由（如覆盖凭据工作台）先注册，避免被 /api/{module} 动态路径截走。"""
from __future__ import annotations

from app.routers import coverage, resource

ROUTERS = [coverage, resource]
