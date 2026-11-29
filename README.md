# 赛事编排协作台

赛事经理、裁判组和参赛队伍协同编排赛程、登记比赛成绩、处理争议申诉并生成最终排名。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 赛事管理 | `event` | 赛事 | 赛事名称、赛事类型、主办单位 |
| 参赛队伍 | `team` | 队伍 | 队伍名称、队长姓名、成员数量 |
| 赛程编排 | `schedule` | 赛程单 | 关联赛事、轮次、比赛日期 |
| 成绩登记 | `score` | 成绩单 | 关联赛程、队伍名称、得分项 |
| 排名统计 | `ranking` | 排名单 | 关联赛事、队伍名称、总积分 |
| 争议申诉 | `protest` | 申诉单 | 申诉队伍、关联赛程、申诉理由 |
| 场地管理 | `venue` | 场地 | 场地名称、场地类型、容纳人数 |
| 裁判管理 | `referee` | 裁判 | 裁判姓名、裁判级别、擅长项目 |
| 器材管理 | `equipment` | 器材 | 器材名称、规格型号、持用数量 |
| 志愿者管理 | `volunteer` | 志愿者 | 姓名、性别、联系电话 |
| 媒体管理 | `media` | 媒体申请 | 媒体名称、采访类型、申请日期 |
| 直播管理 | `broadcast` | 直播单 | 关联赛程、直播平台、解说人员 |
| 开闭幕式 | `ceremony` | 仪式单 | 仪式类型、举办日期、举办场地 |
| 兴奋剂检测 | `doping` | 检测单 | 受检队伍、受检人员、检测项目 |
| 医疗保障 | `medical` | 医疗记录 | 患者姓名、所属队伍、伤病类型 |
| 场边替补 | `coverage` | 覆盖凭据 | 关联赛程、替补医护、覆盖时段、有效期 |
| 安保管理 | `security` | 安保单 | 安保区域、安保人员、执勤时段 |
| 票务管理 | `ticket` | 票务单 | 关联场地、票种类型、发行数量 |
| 赞助商管理 | `sponsor` | 赞助单 | 赞助商名称、赞助金额、赞助形式 |
| 队伍报到 | `team_checkin` | 报到单 | 队伍名称、报到日期、报到人员 |
| 证书制作 | `certificate` | 证书单 | 获奖队伍、证书类型、颁发日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 后端各业务模块位于 `backend/app/services/`，业务字段及动作由各服务声明。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 场边替补覆盖

赛前医疗保障除了医疗记录，还需要按比赛场地和时间安排场边替补。安排成功后由
`app/services/coverage.py` 签发一张「覆盖凭据」，赛程编排确认开赛时只认这张凭据：

- 时段按 `比赛日期 + 比赛时间（HH:MM-HH:MM）+ 比赛场地` 绑定；同一名替补在重叠时段
  只能给一场形成开赛资格，后提交的场次记为「已冲突」，留在待确认。
- 赛程调整比赛日期、时间或场地后，原凭据保留可查但立即变为「已失效」，不能用于新时段。
- 赛程编排确认开赛（`POST /api/schedule/{id}/actions` 的「确认赛程」）会先读取有效凭据；
  没有可用凭据时返回失败，场次保持待确认。
- 页面：`医疗保障 → 场边替补`（导航「场边替补」，路由 `/coverage`）是按场地/时段
  汇总的替补视图；「赛程编排」页下方是确认开赛时的覆盖凭据核对面板。

| 接口 | 说明 |
| --- | --- |
| `GET /api/coverage/workbench` | 按场地/时段汇总的替补视图、场次与凭据状态 |
| `POST /api/coverage/arrangements` | 提交替补安排 `{values:{关联赛程, 替补医护}}` |
| `GET /api/coverage/arrangements?schedule_id=` | 从原比赛追溯替补、覆盖时段、当前是否有效 |
| `GET /api/coverage/schedule/{id}/check` | 确认开赛前读取的凭据核对结果 |
| `POST /api/coverage/schedule/{id}/confirm` | 按有效凭据确认开赛 |
| `POST /api/coverage/schedule/{id}/reschedule` | 调整日期/时间/场地并作废原时段凭据 |
