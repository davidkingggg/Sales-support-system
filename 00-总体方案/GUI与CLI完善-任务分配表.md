# GUI 与 CLI 完善 · 模块任务分配表（多窗口并行执行用）

**依据**：《GUI与CLI完善方案》V1.1 二期+三期
**用法**：每个窗口领一个模块段落开工；窗口 prompt 可直接粘贴本文件对应小节。
**版本**：V1.0（2026-09-14）

---

## 0. 全体窗口公共约定（必读）

1. **分支**：各窗口从最新 main 开自己的分支 `dev/gui-m1-backfill` ~ `dev/gui-m8-frontend`；开工前 `git pull` / `git rebase main`（main 可能被其他窗口推进）。
2. **只改本段"文件清单"列出的文件**，越界改动评审时退回。**dashboard.html 一律不许碰**（归 M8 窗口统一收口，含双副本同步规则）。
3. **提交格式**：`<模块> 新增/更新：<一句话>`，一笔做完一笔提交。
4. **验收门槛（每个窗口通用）**：`python -X utf8 test_ui_naming.py` 0 违规；改动文件 `py_compile` 通过；本段"验收标准"逐条满足。
5. **接口契约交付**：需要上新 API 的模块，把 req/resp JSON 样例写进本模块功能文档的"API 契约"小节，M8 窗口照单接线——模块窗口不直接改 web_server.py（除 M2/M4 各允许一行注册，见各段说明）。
6. **禁 302**：任何路由变更用服务端别名，不做 HTTP 重定向。
7. **P3 红线**：任何输出/接口不得出现成本、底价、授信明文。

---

## 1. 窗口分配总表

| 窗口 | 分支 | 任务摘要 | 核心交付 |
|------|------|----------|----------|
| M1 | dev/gui-m1-backfill | 待办确认闭环（CLI 引擎+流水存储） | m1 pending / m1 confirm + backfill_records 流水 |
| M2 | dev/gui-m2-alerts | 预警查询命令 + 拉群契约 | m2 alerts + 红灯区动作契约 |
| M3 | dev/gui-m3-trust | 数据可信标注（源/时间/演示/STALE） | cockpit 数据块 meta 规范 |
| M4 | dev/gui-m4-tier | 画像过滤与分层确认 | m4 list --tier / m4 confirm-tier |
| M5 | dev/gui-m5-quiz | 考题随机化与按人审计 | m5 quiz --random / audit --name |
| M6 | dev/gui-m6-import | 知识库导入与统计 | m6 import / m6 stats |
| M7 | dev/gui-m7-dryrun | 研报演练模式 | m7 run --dry-run |
| M8 | dev/gui-m8-frontend | **集成收口（最后执行）** | 路由接线+大屏改造+入口规范+冒烟测试 |

**执行顺序**：M1~M7 可完全并行（互不依赖、不改同一文件区域）；M8 等前七个全部合并后启动。

---

## 2. 各窗口任务书

### 窗口 M1 · 智能录入确认闭环

**分支**：`dev/gui-m1-backfill`
**目标**：让"待我处理"的确认/修正有真实的引擎落点（大屏按钮由 M8 接线）。

任务：
1. `cli/commands/m1.py` 新增子命令：
   - `m1 pending`——列出待确认抽取项（来源/置信度/要素摘要）；
   - `m1 confirm --id <ID> [--field k=v ...]`——确认入账；`--field` 支持修正后入账。
2. 确认动作写**独立追加式流水** `data/backfill_records.json`（每行一条：id/time/source/confidence/fields/action=confirm|modify/operator），**不改 CRM Mock 底表**（评审修正 4）。
3. `sales_cli.py` 为两个子命令加 parser（只加自己段落，勿动他人）。
4. 在 `M1-信息自动回填/功能文档.md` 写"API 契约"小节：`GET /api/backfill/pending` 与 `POST /api/backfill/confirm` 的 req/resp JSON 样例（M8 照单实现）。

文件清单：`cli/commands/m1.py`、`sales_cli.py`（仅追加）、`M1-信息自动回填/功能文档.md`、`data/backfill_records.json`（新建）。
验收：`m1 parse → m1 pending → m1 confirm` 全链演示通过；流水文件追加不覆盖；幂等（重复 confirm 同一 id 不产生重复行）。

### 窗口 M2 · 预警查询与红灯区动作契约

**分支**：`dev/gui-m2-alerts`

任务：
1. `cli/commands/m2.py` 新增 `m2 alerts`：查询当前预警清单，参数 `--level (red|amber|all)`、`--format (table|json)`；复用 scan 引擎，只读不发推送。
2. 输出按《标准阶段与节点字典》节点 ID 对齐（RM-xx 与 PRE/SAL/POST 双标注）。
3. `sales_cli.py` 加 parser。
4. `M2-提醒引擎/功能文档.md` 写"红灯区动作契约"：拉群跟进（拉取责任人+主管+跟单）与发起审批（先待办降级，Q3 裁定）两动作的入参出参 JSON——审批预留 `template_id` 配置槽。

文件清单：`cli/commands/m2.py`、`sales_cli.py`（仅追加）、`M2-提醒引擎/功能文档.md`。
验收：`m2 alerts --level red --format json` 输出可被 jq 解析；与 `m2 scan` 条数一致。

### 窗口 M3 · 数据可信标注规范

**分支**：`dev/gui-m3-trust`

任务：
1. `cli/commands/m3.py` / cockpit view model：每个数据块（KPI/泳道/回款/客户结构/红灯）附带 `source`（crm|erp|logistics|finance|market|mock）、`updated_at`、`is_demo` 三元 meta。
2. STALE 判定推广：行情类数据带 `stale` 标志（口径沿用研报 STALE 门槛），过期时 view model 顶层加 `degraded: true` + 原因。
3. 空态/错误态规范：在 `M3-领导驾驶舱/功能文档.md` 定义每个区域的空态文案（"暂无数据 · 原因 · 下一步"）与接口故障态文案——M8 照此渲染。

文件清单：`cli/commands/m3.py`、`M3-领导驾驶舱/功能文档.md`。
验收：`m3 export --json` 每个数据块含三元 meta；mock 数据 `is_demo:true` 全覆盖。

### 窗口 M4 · 画像过滤与分层确认

**分支**：`dev/gui-m4-tier`

任务：
1. `m4 list --tier (战略|重点|潜力|观察|挽留|all)` 按分层过滤。
2. `m4 confirm-tier --quarter 2026Q3`：导出分层建议清单（系统建议 vs 当前层级 diff），输出待领导确认的清单文件 `outputs/tier_confirmation_<季度>.json`——确认动作本身在钉钉审批/待办（走 M2 契约），CLI 只出清单。
3. `M4-客户画像/功能文档.md` 写 `/api/customer/list` 分页契约（page/page_size/tier 过滤）。

文件清单：`cli/commands/m4.py`、`sales_cli.py`（仅追加）、`M4-客户画像/功能文档.md`。
验收：tier 过滤结果与全量 list 自洽（各分层计数之和=总数）。

### 窗口 M5 · 考题随机化与按人审计

**分支**：`dev/gui-m5-quiz`

任务：
1. `m5 quiz --random N`：从题库随机抽 N 题（默认 5），`--book` 可限定册。
2. `m5 audit --name <姓名>`：按学员输出 4 项硬指标达标审计（现有 audit 的参数化）。
3. `sales_cli.py` 加 parser。

文件清单：`cli/commands/m5.py`、`sales_cli.py`（仅追加）。
验收：`--random 5` 两次抽题组合不同；`audit --name` 对不存在姓名给出明确错误而非崩溃。

### 窗口 M6 · 知识库导入与统计

**分支**：`dev/gui-m6-import`

任务：
1. `m6 import --file <md路径> [--rebuild]`：文档入库/重建索引（走 ports/knowledge_port 现有加载机制）。
2. `m6 stats`：文档数/条目数/最近检索命中统计（命中数据若有流水表则读，无则先输出文档数与索引规模）。
3. `sales_cli.py` 加 parser。

文件清单：`cli/commands/m6.py`、`ports/knowledge_port.py`（如需扩展）、`sales_cli.py`（仅追加）。
验收：import 幂等（重复导入不产生重复条目）；`m6 stats --json` 可解析。

### 窗口 M7 · 研报演练模式

**分支**：`dev/gui-m7-dryrun`

任务：
1. `m7 run --dry-run`：走完整采集+计算+渲染流水线，但**不推送、不覆盖正式归档报告**（输出到 `reports/dryrun_<date>.html`），并在控制台横幅标注"演练模式"。
2. `sales_cli.py` 加参数。

文件清单：`cli/commands/m7.py`、`M7-扩展能力/Q3-每日AI研报/main.py`（如需传入 dry_run）。
验收：dry-run 后正式报告文件 mtime 不变；钉钉无任何推送。

### 窗口 M8 · 集成收口（最后执行，等 M1~M7 全合并）

**分支**：`dev/gui-m8-frontend`

任务：
1. **路由接线**：按 M1/M2/M4 功能文档的 API 契约，在 `web_server.py` 实现 `/api/backfill/pending|confirm`、`/api/alerts`、`/api/customer/list`、`/api/health`（版本+各端口模式）、`/api/config/reload`；全部双路由风格、禁 302。
2. **大屏改造**（dashboard.html + M8 副本双同步，test_ui_naming 会查）：
   - "待我处理"卡片接真实确认（M1 API）；
   - 红灯区补"拉群跟进"、审批按 Q3 降级为待办（M2 契约）；
   - 按 M3 规范渲染演示徽标 / 更新时间角标 / STALE 降级横幅 / 空态与故障态。
3. **CLI 入口规范**（三期）：`sales_cli.py web`（gui 保留别名）+ `sales_cli.py ops-gui`（拉起 sales_gui.py）。
4. **配置外置**：`config/web_server.yaml`（端口/钉钉路由/mock-live 标志），启动读取。
5. **sales_gui 收口**：移除与大屏重复的业务触发按钮，保留端口/调度/诊断/全量 CLI 快捷入口。
6. **护栏补齐**：`test_cli_smoke.py`（九命令组各跑一条，断言退出码+输出非空）；全量回归（naming + 网关 10 项 + 冒烟；comprehensive 测试 9 若推钉钉，改 no_push 参数后再跑）。

文件清单：`web_server.py`、`dashboard.html`、`M8-前端展示/综合概念视图.html`、`sales_cli.py`、`sales_gui.py`、`config/web_server.yaml`（新建）、`test_cli_smoke.py`（新建）、`M8-前端展示/功能文档.md`。
验收：方案 V1.1 二期+三期验收标准全满足；全量测试 PASS。

---

## 3. 冲突热点与合并顺序

- `sales_cli.py` 是唯一多窗口共改文件：各窗口**只追加自己的 parser 段**，合并按 M1→M2→M4→M5→M6→M7 顺序逐个 merge，文本冲突概率极低。
- `cli/commands/mX.py`、各模块功能文档：一一对应窗口，零冲突。
- `dashboard.html`/`web_server.py`：仅 M8 窗口触碰。
- 合并规则沿用协作规范：各窗口完成→评审→合 main；M8 开工前 rebase 最新 main。
