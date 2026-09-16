# 项目进展汇报（各窗口写入区）

> 用法：每个窗口在对应模块小节下追加进展（日期+提交号+一句话），不要改写他人段落。总窗口汇总后并入《GUI与CLI完善》任务分配表验收。

---

## M1 · 信息自动回填（窗口：本对话）

### 2026-09-15 · 确认闭环引擎已合入 main（`2ff83fa`）

**方案层（更早，已在 main 历史）**

- `368d4d6` 功能文档补入**采集任务配置层**：「M1采集配置」Base 双表（采集任务表 + 字段规则表），六项配置（采哪些群/启停/频率时间窗/抽取字段规则/目标表/推送对象）全部可查看可修改；改配置=改表格，不开发配置界面；推送边界=M1 闭环确认/纠错卡，主动推送归 M2。

**引擎实现（dev/gui-m1-backfill → main `2ff83fa`）**

- `1a4fd61` `m1 pending` / `m1 confirm --id [--field 列=值] [--operator]`：parse 自动登记待确认台账 `data/backfill_pending.json`（内容寻址 `BD-<sha1前8>` ID，重复解析零重入）；确认写**独立追加式流水** `data/backfill_records.json`（JSONL：id/time/source/confidence/fields/action=confirm|modify/operator），**不改 CRM Mock 底表**（评审修正 4）；重复 confirm 幂等不重记；`--field` 修正入账记 `modify`。
- 功能文档 §9 新增 **API 契约**：`GET /api/backfill/pending`、`POST /api/backfill/confirm` 完整 req/resp JSON 样例 + 幂等/404 语义——**M8 窗口照单接线大屏"待我处理"**（双路由、禁 302）。
- `976a3aa` 健壮性修复：数据文件损坏告警改走 stderr，保证 `--json` 模式 stdout 纯 JSON（网关机器消费契约）。

**验收状态**

- 任务书验收全过：`m1 parse → pending → confirm` 全链演示；流水追加不覆盖；幂等。
- 24 项报错/健壮性用例 **24/24 PASS**（在合并后的 main 上复跑）：空台账、未知 ID 退 1、缺参退 2、非法 `--field` 拒绝并列可修清单、坏行/损坏台账容错、小写与后缀 ID、JSON 流分离、py_compile、命名护栏 0 违规。

**协作提醒**

- ⚠️ `dev/gui-m2-alerts`（`d144d89`/`c210266`）曾因共享工作树整盘提交而**吸走一份旧版 M1 文件**；main 已是新版，M2 合 main 时其 m1.py 重复段直接丢弃（三方合并会自动保 ours），sales_cli 若冲突按"M6+M1 两块共存"手工解。
- M1 分支/工作树已清理；公共约定中的隔离方式（`git worktree .wt-*`）本次已实践。

**下一步（M1 后续开发）**

1. 建「M1采集配置」Base（钉钉 AI 表格，含一条真实采集任务演示行）
2. 消息解析 Agent（拉群消息→按模板抽取→置信度打分，dws `chat +chat-messages` 已验证可用）
3. 确认卡片接钉钉（低置信推卡片→confirm 入账，复用本引擎）
4. 排程：千问办公定时任务周期读配置表驱动采集

---

## M2 · 提醒引擎（窗口：本对话）

### 2026-09-15 · 预警查询与红灯区动作契约已合入 main（`b1b5880`）

**交付（任务分配表 §2 窗口 M2 四项全交）**

- `cli/commands/m2.py` 新增 `m2 alerts`：`--level red|amber|all`、`--format table|json`，复用 `scan_all_sla_rules()`，**只读不发推送**；`sales_cli.py` 追加 parser（6 行，只暂存本窗口 hunk）。
- 扫描结果统一补机读分级字段：`severity`（red=逾期/红灯/事件告警需立即处置，amber=临期提前跟进）+ `stage`（售前/售中/售后）；输出 `rule_id`(RM-xx) 与 `node_id`(PRE/SAL/POST-xx) 双标注，节点 ID 唯一取自《标准阶段与节点字典》；条数与既有字段不变，`m2 scan`/`m2 dispatch`/`/api/cockpit` 共用同一份。
- `M2-提醒引擎/功能文档.md` 新增 §6 红灯区动作契约：`GET /api/alerts`（与 CLI json 逐字段一致）、`POST /api/alerts/group` 拉群跟进（责任人+主管+跟单，宿主环境回传 `pending_dws` 计划）、发起审批按 **Q3 裁定**复用 `POST /api/action/ding` 的 todo 降级并预留 `routes.<RM-xx>.approval_template_id` 配置槽（响应只增 `approval` 段）；幂等定位键 `rule_id+node_id+entity+severity`。

**验收**

- 自研 21 项报错/健壮性用例 **21/21 PASS**（合并前后各跑一遍，脚本在 `AppData/Local/Temp/m2_robustness.py`，可用 `M2_REPO` 指向任意工作树复跑，未入库）。
- **修掉 2 个真实缺陷**：① 应收金额为 `None`/非数值时 f-string 抛 `TypeError`，**单行脏数据打挂整轮扫描**（连带大屏红灯区）→ `_money()` 降级"—" + `status` 判空；② 引擎异常时 traceback 污染 `--format json` 的 stdout → 按契约输出 `code=500`、traceback 只走 stderr、退出码 1。
- `test_ui_naming.py` 0 违规 + 双副本一致；`test_web_server.py` 10/10 PASS（其测试 7 会向钉钉主测试群真发一条 webhook，别无故重跑）。

**对 main 的影响（已核）**：改动仅限 M2 三文件；`cli/commands/m1.py` 与 M1 合并点 `2ff83fa` 逐字节一致，`m6.py` 一行未动；`sales_cli.py` 无重复段（`p_m1_pending/p_m1_confirm/p_m2_alerts/p_m5_quiz` 各 1 份，M1/M6/M2 共存）。

### 对 M1 段「协作提醒」的时间线澄清（证据在 reflog，不改他人段落，仅本段登记）

M1 段提到"`dev/gui-m2-alerts`（`d144d89`/`c210266`）整盘提交吸走旧版 M1 文件"——事故真实，但**肇因提交不是 M2 的交付提交**：

- `d144d89`（M2 交付）经核只含 3 个文件、`sales_cli.py` 仅 +6 行、**未触碰 `m1.py`**，其内不含任何 m1 parser 块（`git show d144d89:sales_cli.py` 计数为 0）。机制上用的是 `git apply --cached`（作用于 index=HEAD 态），工作区里他人的未提交改动无法混入。
- 真正吸走 M1 文件的是 **`c210266`（提交标题为"M5 新增…"，含 `m1.py +205`、`M1 功能文档 +69`、`data/backfill_records.json`）**：M5 窗口在共用主工作区里干活时，该工作区当时正好 checkout 在 `dev/gui-m2-alerts` 上，于是这笔 M5 提交被**建到了 M2 分支上**；随后已被 `reset` 撤下（reflog：`c210266` → `reset moving to d144d89`），**既不在 main 上、也不在任何分支**（`for-each-ref --contains` 为空，dangling）。M5 已把同一份工作重做到自己分支 `dev/gui-m5-quiz`（`63fa318`，尚未合 main），本次教训已被其自行纠正。
- 结论：M2 → main 的合并链是 `95faff8 → d144d89 → 46a8f8f → b1b5880`，未夹带 M1/M5 内容；main 的 M1 文件即 M1 窗口自己合并的版本。
- **根因与整改**：共用主工作区 + 各窗口不开 worktree，导致"A 的分支被 B 提交"。请所有未完工窗口迁到 `git worktree add .wt-gui-mX dev/gui-mX-*` 独立作业（M3/M4/M6/M7 已如此），提交前必查 `git branch --show-current` 与 `git status` 是否混有他人改动。
- 另需警惕：主工作区当前 `sales_cli.py` 是**陈旧副本**，缺 M6 已合并整段（`M6Subparsers` + `p_m6_ask/import/stats` 约 48 行）——谁整盘 add 该文件就会回退 M6 的 CLI。

### 遗留给其他窗口 / 待裁定

1. **M3**：驾驶舱 KPI `red_alerts_count`（按 level 含"红灯"字样，mock 下=2）与本窗口 `severity=red`（=4，含合同逾期跟进、物流事件告警）口径不一；建议红灯区列表与 KPI 统一按 `severity`，本窗口只登记差异未改 M3 文件。
2. **M8**：§6 三端点按契约接线（双路由、禁 302）；大屏红灯区过滤用 `severity`；审批按钮一期文案"待办承接"，二期回填 `template_id` 后切真实审批。
3. **分支清理**：`dev/gui-m2-alerts` 已全部在 main，因主工作区仍 checkout 在其上暂删不掉；其他窗口挪走后 `git branch -d dev/gui-m2-alerts` 即可。
4. **M2 一期实现**（方案 V2.1 §9 七步，与本 CLI 交付并行）：配置数据层 → GUI 配置台 → 引擎 dry-run → 真发 → 红灯区表 → 08:30 排程 → CRM 金额接入；当前 `m2 alerts` 读 Mock 端口，切 live 与读配置台规则表排在后续步骤。

### 2026-09-15 · 卡片模板 v2.1 + 方案 C 定稿已合入 main（`648e6d4`）

**交付（dev/M2-card-ux，4 提交，已评审合并、分支已删）**

- **卡片模板 v2.1**（功能文档 §4 重写）：一卡一决策（色标头 RM-xx+单号 → 摘要区对齐 severity/stage → 行动区两段式"建议动作 + 一键待办相关人员@名单"）；红灯/黄灯基准模板+事件变体；占位符清单 16 项（变量↔`scan_all_sla_rules` 字段映射）。
- **方案 C 全链路定稿**（§4.5，与领导讨论裁定）：纯本地 CLI（Windows 任务计划 08:30 dispatch + 11:00/17:00 poll）驱动，**AI 多维表格做结果台账不做触发器**（钉钉智能体/表格自动化触发链归二期）；短码 `RB-MMDD-序号` 三处锚点（卡片头/待办标题/流水主键）；`m2 poll` 三层锚定回收（①短码正则 ②`dws todo task get` 查 isDone=权威完成信号 ③软匹配兜底宁漏不错）；状态三值（待处理/有进展/已完成）+ messageId 水位防重。
- **真实演示资产**（`M2-提醒引擎/演示物料/`）：3+1 张样例卡片（红/黄/橙/v2.1 行动区，bizId 全登记）、演示待办 taskId `57155442234`（verified=true）、桌面端渲染截图；删除方式逐项登记于演示记录.md。

**Review**：两轮子代理评审——首轮 3 项问题（群推通道与 §2 矛盾 / pending_dws 与本地直调混淆 / poll 无出处）全部修复（`0820c5b`），复审 PASS 无新问题；合并后 main 回归（命名护栏 0 违规 + m2 alerts 4红/5全量正常）。

**下一步（§5.4 方案 C 落地四步）**：短码引擎 → 提醒流水表建表 → `m2 poll` 子命令 → Windows 任务计划注册。

---

## M7 · 扩展能力 / Q3 每日AI研报（窗口：本对话）

### 2026-09-07 · 按《项目审查结论》逐项整改（22 项已修复 + 2 项待用户，未提交 git）

**成果落点**

- `00-总体方案/review.md` 每个条目下已回填修复状态（🟢 已修复 / 🟡 需用户操作），文首加整改回执摘要；改前代码与日志备份在 `.backup-m7q3-review-20260907/`。
- 新增 `core/security.py`：HTML 转义、富文本白名单净化、URL 域名白名单、`<script>` 上下文安全 JSON 编码、严格数值校验、sha256 稳定 ID。

**数据可信度（P0-02，业务阻断级）**

- 基线数据按**自身观测日期**入库，不再用当天日期覆盖；新增 `data_freshness`（OK/AGED/STALE）与 `spot_source_date`；`spot_db_updated` 仅在基线为当日合并时置 True。
- 报告顶部新增 STALE（红）/ 降级（黄）横幅；基线过期且盘口未连通时入口直接阻断（exit 2）；数据降级时默认不推钉钉——均需 `--force` 才越过。
- 快讯按采集窗口过滤，窗口外不冒充今日；缺数一律渲染"缺数"，成本标尺与套保提示在缺数时不做推断。

**合约与推送（P1-04 / P1-05）**

- 新增 `config/contracts.json` 作合约单一来源；`resolve_contract()` 预设优先→同品种按持仓量最大动态识别主力并告警换月；分析器内硬编码默认行情全部移除。
- 钉钉推送先校验 `enabled`/`mock_mode`，Webhook 强制 https + 官方域名白名单，以 `errcode==0` 判定真实成败，未发送如实标 `skipped`/`rejected`，日志对 URL/签名/异常脱敏；补建此前并不存在的 `config/app_config.json`（默认关闭）。
- "多维表格归档"命名与日志改为"本地 JSON 镜像（钉钉 API 未接通）"，不再宣称已上云。

**安全与健壮性**

- 外部文本全量转义、URL 白名单、外链统一 `rel="noopener noreferrer"`；内嵌 JSON 走安全编码 + 渲染期占位符残留检查。
- 龙虎榜兜底数据带 `status/source_date/fallback_reason`（DB 三列平滑迁移），报告显红色警示条"不得作为当日数据使用"，健康度可区分真实抓取与兜底。
- `--date` 严格校验且仅接受今天（历史回溯、路径穿越实测被拒）；输出路径边界检查；`main.py` 内建 HTML 校验，失败不归档并非零退出。
- 调度器加工作日判断、触发条件改 `>=` 时刻（修掉"错过 65 秒当天不再跑"）、当天重试 3 次×10 分钟并落 `logs/scheduler_failures.jsonl`。
- `hash()` → sha256 稳定新闻 ID，DB 按 URL 去重 + 唯一索引；移除启动时 `DROP TABLE`；入库前数值校验、坏数据单条隔离。
- ECharts 5.5.1 下载至 `config/echarts.min.js` 并在渲染时内嵌，消除无 SRI 的 CDN 依赖。
- 旧版顶层 `collector/engine/renderer/run_report.py` 隔离到 `legacy/`（文件头标注已废弃），正式入口唯一为 `main.py`；审查测试写入的 3 条日志已剔除（原样备份）。

**验证结果**

- 48 个 Python 文件编译通过；安全工具自测全过；**端到端 XSS 注入回归通过**（临时库投毒 script / img onerror / javascript: 全部中和，STALE 与兜底横幅生效）。
- 真实管线 dry-run 出报成功：`reports/每日AI研报_20260907.html`（约 1.74 MB，含内嵌 echarts），HTML 校验 7 项通过；`--date 2020-01-01` 与 `..\..\evil` 均实测被拒。
- 整改后管线此后正常续跑（09-14 报告已产出），`core/security.py`、`legacy/`、`contracts.json`、`app_config.json` 复查仍在位。

**协作提醒**

- ⚠️ M7-Q3 目录整体在仓库中**仍是未跟踪状态**，本轮改动未提交 git：不会被分支切换弄丢，但也无版本保护。建议总窗口安排一笔"Q3 子系统 + 安全整改"独立提交，并先核对 `.gitignore` 已排除凭据（三个凭据文件已核实未被跟踪）。
- ⚠️ 审查报告对 `config/app_config.json` 的行号引用与实际不符（该文件此前并不存在），后续引用审查结论时以整改后实现为准。
- 本轮未触碰 M7 其他窗口文件与行情平台存量系统。

**下一步（M7 后续开发）**

1. 凭据轮换与登录会话撤销（**需王芏洋本人执行**）；目录级服务账号只读改造待部署形态确定后统一实施。
2. 报告内静态历史文案（如"09-02 口径"等写死表述）动态化，随信源日期自动更新。
3. 补 CSP 与图表数据 schema 校验（P1-03 的后续增强项）。
4. 如需真实云端归档与定向群/个人分发，须接通钉钉多维表格与开放平台 API（当前为本地镜像 + Webhook 单通道）。

---

## M3 · 领导驾驶舱（窗口：M3 专用对话）

### 2026-09-14 · 数据可信标注 `block-meta/v1` 已提交，待评审（`dev/gui-m3-trust` → `de3c144`）

**先史（已在 main）**：`15a2604` 驾驶舱数据扩展方案 V1.0 评审通过合入——四类新增数据（部门目标完成率 / 区域报价价差地图 / 业务员签单对比 / 产品产销存概览），架构选 **B 内部数据先行**（「M3驾驶舱」AI表格 Base 四表：目标 / 实绩 / 产销存 / 快照），CRM·ERP 授权后只换取数端、**口径与视图零改动**；排程 08:15 价差、08:45 完成率、每月 1 日产销存（错峰 M4 08:00 / M2 08:30）；四类异常作事件型规则 **RM-09~12 提交 M2 引擎**（本模块不另起引擎）；视图五项改造写成规格走 M8。正文见 `M3-领导驾驶舱/领导驾驶舱实现方案.md`，待确认项 Q1~Q6 已给默认倾向。

**本窗口交付（只改 `cli/commands/m3.py` + `M3-领导驾驶舱/功能文档.md`，严守任务书文件清单）**

- 六数据块（`kpis` / `swimlanes` / `receivable_board` / `customer_structure` / `red_alert_items` / `market_snapshot`）在顶层 `data_meta` 各带三元 meta：`source`（crm|erp|logistics|finance|market|mock）/ `updated_at` / `is_demo`，另加 `state`（ok|empty|error）+ 机读 `state_reason`（`NO_DATA_IN_PERIOD`|`FETCH_ERROR`|`SOURCE_UNAVAILABLE`）。
- 时点语义定死：`updated_at` = **数据本身时点**（CRM 仿真块取底表文件 mtime、行情块取现货观测日期），本次渲染时间看 `meta.generated_at`——防"更新时间"被误读成刚刷新过。
- STALE 沿用研报同一门槛（现货观测日期距今 **>3 自然日**），门槛值随包下发 `stale_threshold_days` 不让大屏硬编码；跨源过期/异常 → 顶层 `degraded: true` + `degraded_reasons[]` 供全局横幅；单块问题只用该块 `state`，**两级信号不混用**；行情库拿不到观测日期时按 stale 保守处理，不伪装实时。
- 顺带补齐两块此前只有静态样例的数据：`receivable_board`（账龄 0-30/31-60/61-90/90+ + 逾期 Top10）、`customer_structure`（分层 / 行业计数 + Top1·Top3 集中度，**只用签约额口径**，盈利性指标不出）。
- 功能文档 §5 写规范：字段口径、块-来源映射表、STALE 判定、**六区域空态/故障态文案表**（句式统一"暂无数据 · 原因 · 下一步"）+ 三条渲染纪律（stale 保留数值加角标、演示徽标不得占真实数据的视觉权重、空态保留骨架不塌布局）；原"下一步"顺延 §6。

**对 M8 的接口要点**：旧顶层键与 `kpis` 原字段**全保留**，`GET /api/cockpit` 同包自动带新字段，**不改网关即可接线**；契约版本 `meta.trust_schema = "block-meta/v1"`，前端遇不匹配版本应提示升级、勿静默丢标注。⚠️ 存量缺口（本窗口不越界改视图）：大屏现读 `kpis.total_receivables_text`、`market_snapshot.si_close` 等**已格式化字段**，而 view model 只出数值原值 → 这几个位置目前静默不更新，需 M8 补格式化字段或改读原值。

**验收**：`test_ui_naming.py` 0 违规 + 双副本一致｜`py_compile` 通过｜`test_web_server.py` 10/10 PASS｜正常 / STALE / 故障三路径 + 3 天边界（3 天整不过期、5 天触发）实测正确｜CRM 系五块 `is_demo:true` 全覆盖、行情块 `false`｜P3 自查 payload 无额度与盈利性明文。

**回应 M2 段"遗留给其他窗口"第 1 项（红灯口径不一）**：认同统一按 `severity`。现状确为两套口径——`m3.py` 的 `red_alerts_count` 按 `level` 含"红灯"字样（mock 下 2 件），M2 的 `severity=red` 为 4 件（含合同逾期跟进、物流事件告警）。因它直接改变大屏 KPI 数字（2→4）且属"红灯区数据源口径"（M3 职权），本窗口**未擅自改数**：待主人裁定后即改（过滤键 `level` 字样 → `severity=="red"`），改后 `red_alert_items` 数据块与 KPI 同源同一份 scan 结果，与 `m2 alerts --level red` 条数必然一致。

**协作提醒**：① 本窗口未碰 `sales_cli.py`（零冲突面），main 已到 `b1b5880`，合并前需 rebase；② worktree `.wt-gui-m3` 内有测试用的 `M7-扩展能力/Q3-每日AI研报/data/market_database.db` 副本（被 gitignore、未入库），清理用 `git worktree remove --force`；③ 认同 M2 的根因结论，本窗口全程 worktree 作业、提交前查 `git branch --show-current` 与 `git status`，未整盘 add；④ 本文件写入采用**只追加**方式（并行窗口同时在写，整文件重写会互相覆盖），建议后续窗口也如此。

**下一步（M3 后续开发，按方案 §9 排期）**：建「M3驾驶舱」Base 四表（含演示数据行）→ 完成率 / 价差 / 产销存计算脚本 → 三个排程 dry-run 先行 → RM-09~12 落 M2 配置 → M8 视图五项改造 → 周会场景演示验证 → 资产 ID 记录收尾。CRM / ERP 授权仍是外部依赖。

---

## M6 · 知识库导入与统计（窗口：本对话）

### 2026-09-15 · `m6 import` / `m6 stats` 已合入 main（`f88a0a3`）

**交付**（改动严格限于任务书清单：`cli/commands/m6.py`、`ports/knowledge_port.py`、`sales_cli.py` 的 m6 段 + 一个模块级小类）

- `m6 import --file <md> [--rebuild] [--level P0|P1|P2]`：**幂等入库三态**（同内容 `skipped` / 内容变更 `updated` / 新文件 `imported`）；`--rebuild` 不带 `--file` 时只重建索引。
- **P3 红线闸门**：入库前整篇扫描（成本公式/价格底线/底价/最低售价/授信额度/成本明细表/毛利测算/返利政策等），命中即**整篇拒绝**并给行号与命中词，涉密文档不落进检索区。
- `m6 stats` / `--json`：文档数（主语料区／导入区分列）、检索条目数、字符量、**密级分布**、索引更新时间、最近导入；检索统计含累计次数、命中率、**有效命中率**、未命中清单、高频问题 Top5。
- 检索命中自动登记 `data/knowledge_hits.jsonl`（追加式；大屏每次检索也计入，是周报补内容的数据源）。
- 端口向后兼容：`query()` 签名与既有字段不变，新增 `source_root` / `source_path`；`health_check` 增导入文档计数。

**验收**

- 任务书验收项：import 幂等 ✅、`m6 stats --json` 可解析 ✅；**自研 26 项自检全 PASS**，并在合并后的 main 上复核（含无 `资料/` 语料的降级场景，不崩、走空态）。
- 门槛：三文件 `py_compile` ✅；`test_ui_naming.py` 0 违规、双副本一致 ✅。
- 回归：裸问题 `m6 "421工业硅指标"` ✅、`ask` 位置与 `--query` 两种写法 ✅、`--top-k` 生效 ✅、`ports test knowledge` 就绪 ✅、网关 `/api/knowledge/search` 有结果且空查询走空态 ✅。
- **修掉 2 个真实缺陷**：① 冷启动首次入库只把新导入的 1 篇写进索引（应覆盖主语料区共 7 篇）→ 登记前统一走 `ensure_index()`；② `WEAK_TOP_SCORE` 常量漏导入，弱命中分支会抛 `NameError`。另纠正一处自检断言：`/api/health` 属 M8 交付项，不计入本窗口。

**两个设计取舍**

1. **保留裸问题即检索**：《CLI核心功能与操作全景总表》把 `m6 "<问题>"` 定为权威缺省用法，故用宽松子命令解析（未注册首 token 回退 `ask`）后再挂 `ask`/`import`/`stats`。顺带修好旧缺陷——`sales_cli.py` epilog 一直写着 `m6 ask --query ...`，旧 parser 无子命令，该写法此前跑不通。
2. **子命令 `--json` 用独立 dest**：Python 3.12 的子解析器会把自身默认值回写覆盖父命名空间，导致全局 `--json m6 ...` 被子命令默认值吃掉；改 `dest=m6_json` 后两种写法都生效。

**协作提醒（呼应 M2 段对陈旧副本的警告）**

- 本窗口全程在独立 worktree 开发，合并另开临时 worktree（`.wt-main-merge`）做 `--no-ff`，**未扰动主工作区他窗现场**；合并后 main 上 `sales_cli.py` 为 M1/M2/M6 三段共存，已复核 m6 段完好。
- ⚠️ 主工作区 `sales_cli.py` 仍是陈旧副本（缺 m6 段）：M4/M5/M7 未完工窗口**整盘 add 该文件即回退 M6 的 CLI**，提交前务必 `git merge main`（M1 `2ff83fa`、M2 `b1b5880` 已各自做到）。
- 另：本文件正被多窗口并发写，Edit 的读后校验反复撞车，M6 段以**只追加**方式写入。
- 分支与工作树已清理（`dev/gui-m6-import` 合并后删除）。

**移交 M8**

- 大屏检索结果出处仍硬编码 `资料/` 前缀；接口现已回传 `source_root` / `source_path`，接线后可正确区分「行业资料五册」与「导入文档」两类出处。

**待主人裁定（两项，均超本窗口文件清单故未擅动）**

1. `.gitignore` 增 `data/knowledge*/`：导入文档副本、索引、检索流水属运行时产物且含内部资料，不应入库（现靠人工不暂存兜底）。
2. `M6-Q&A知识库/QA知识库实现方案.md` §3.3 写的是「`M6-Q&A知识库/knowledge/` 镜像区」，实现落在主语料 `资料/` ＋ 导入区 `data/knowledge/`——改文档一行对齐，或改代码目录，二选一。

**下一步（M6 一期方案 §8 剩余步）**

1. 钉钉知识库空间/目录/成员建设（dws wiki + doc 写入），导入五册要点
2. 5.5 限内部章节单独成篇并节点级收紧权限
3. 问答流水 AI 表格（点踩转复核）与周五 17:00 周报 cron
4. 话术卡片 / 报价 FAQ / 流程制度收集清单发出后用 `m6 import` 入库

---

## M5 · 培训中心（窗口：本对话）

### 2026-09-15 · 考题随机化与按人审计已交付待评审（`dev/gui-m5-quiz` @ `b0fe3fa`，父 = 当前 main `b1b5880`；因 main 在交付期间连进 M1/M2 已两次重挂，最早提交为 `7c48aa1`）

**交付（任务分配表 §2 窗口 M5 三项全交，文件清单零越界）**

- `m5 quiz --random N`：题库 4→**16 题**（全部取自五册培训要点考题，覆盖 01~05 册），不放回随机抽取；`--random` 省值默认 5；可组合 `--book` 限册；N 超题量提示并全量抽取；非正数/空集明确报错；`--json` 带 `random` 标志。
- `m5 audit --name <姓名>`：**按人**四项硬指标逐项审计，新增演示学员档案 4 人（全过→准予结业；未过→列补学重测项+推钉钉提醒演示口径）；不带 `--name` 输出在册学员达标概览；未知姓名→明确报错并列在册名单、退出码 1 不崩溃；`--student` 保留为隐藏兼容别名。
- `sales_cli.py` 仅动 m5 段 parser（+`--random`/`--name`，7 行）。

**验收**（解包 `b0fe3fa` 至独立沙箱复验，与提交严格一致）：两次 `--random 5` 组合不同 ✓；`--book 03` 限册 ✓；未知姓名 rc=1 ✓；与 main 上 **M1/M2/M6 段共存**（`m1 pending`/`m2 alerts`/`m6 stats` 同跑 rc=0）✓；py_compile ✓；`test_ui_naming.py` 0 违规 ✓。

**事故认领与修复状态**（呼应 M2 段时间线澄清，定性正确、本窗口认账）：`c210266` 系本窗口裸 `git commit` 撞 M2 窗口同目录并发暂存/切分支所致；本窗口当晚即完成回退（`dev/gui-m2-alerts`→`d144d89`，M2 后续正常合入）与临时索引重建。**M6 段警告的"主工作区 sales_cli.py 陈旧副本缺 m6 段"同为本窗口修复期写回 `c210266` 副本所致——已恢复为 main 版本（M1/M2/M6 段齐全、py_compile 通过），隐患解除**。后续本窗口全程纯 plumbing（hash-object/commit-tree/update-ref），不再触碰共享工作区。

**遗留提请**：主工作区 HEAD 仍停 `dev/gui-m2-alerts`(`46a8f8f`)，其内容已全部在 main——待任一窗口挪走 checkout 后 `git branch -d`（M2 段已登记）；工作区另有 M1 窗口的 `m1.py`/功能文档陈旧 modified 副本（main 已是新版，可 `git checkout --` 丢弃）与 `.m6-progress-section.md` 临时文件、未跟踪的 `data/backfill_records.json`（内容同 main），请对应窗口收口。

**下一步**：等待评审，按合并顺序（M4 之后）合入 main；若合入前 main 再前进（如 M6 `f88a0a3` 落位），m5 段与他会话段落零重叠，直接 merge 即可；M8 收口接大屏考试中心"随机抽题/按人审计"时直接消费本分支 `--json` 输出。

---

## M4 · 客户画像（窗口：M4 专用对话）

### 2026-09-15 · 分层过滤与季度分层确认已交付待评审（`dev/gui-m4-tier` @ `53b2e74`，父 = 当前 main `b1b5880`）

> 分支起点是旧 main `95faff8`（交付提交 `b846497`），本次已 `git rebase main` 干净重挂（无冲突、`--stat` 相对 main 仅本窗口 3 文件 +308/−13），不再是携带陈旧 `sales_cli.py` 的危险分支。

**交付（任务分配表 §2 窗口 M4 三项全交，文件清单零越界：`cli/commands/m4.py`、`sales_cli.py` 仅 m4 段 +6 行、`M4-客户画像/功能文档.md`）**

- `m4 list --tier`：**分层口径归一**是这步的真实难点——CRM mock 存"战略客户"、M4 功能文档写"战略档"、任务书用裸名五级，三处形态不一。统一按前缀归一到 `战略/重点/潜力/观察/挽留`（三种写法都接受），识别不了的落"未分层"桶；计数表里有该桶，故 `--tier 未分层` 也放行，避免"能计数不能过滤"的口径裂缝。人类输出与 `--json` 同带**全量** `tier_counts`（不受分页/过滤影响）+ `tier_counts_sum_matches_total` 服务侧自洽断言，供大屏分层徽标直取。
- `m4 confirm-tier --quarter 2026Q3`：评分引擎按方案 §4.1 落地（规模40/趋势25/关系20/风险15，分档 战略≥85/重点≥70/潜力≥55/观察≥40/其余挽留；流失预警"高风险"直降挽留），与 CRM 当前层级做 diff，导出 `outputs/tier_confirmation_<季度>.json`（meta 含 rule/tier_counts/维持数，items 含 `current_tier / suggested_tier / direction / score / score_breakdown / evidence / decision` 空槽）。**只出清单**：不推送、不改写当前层级，确认动作留在钉钉待办/审批侧（走 M2 契约）——§4.2 的"系统建议＋领导拍板"闸门照此实现。
- 功能文档 §4 **API 契约**：`GET /api/customer/list`（`page` / `page_size` 1–100 钳制 / `tier` / `owner`），响应与 `m4 list --json` 同构、附完整 200 与 400（`invalid_tier`）样例、越界页返空集不报错、禁 302；§3 补分层口径段落。**本窗口未碰 `web_server.py`**，M8 照单接线。
- **P3 收口（越出任务书字面范围一笔，请评审确认）**：原 `get_customer_portrait()` 把 CRM 的 `credit_limit` / `credit_used` 明文整体带进画像，`m4 list --json` 与复用该函数的 `/api/customer/profile` 都在泄露授信额度，违公共约定第 7 条。已在该函数出口统一剥离——**一处改动同时收口 CLI 与 API**。

**验收**

- 任务书验收项：`各分层计数之和 = 总数` ✅（战略2＋重点4＋潜力0＋观察1＋挽留0＋未分层0 = 7 = 全量），逐层过滤条数与计数表逐项吻合。
- 门槛：`py_compile` ✅；`test_ui_naming.py` 0 违规 + 双副本一致 ✅。
- rebase 后复跑：本窗口全部命令（含 `战略客户`/`战略档` 兼容写法、非法值、非法季度）行为不变；`m1 pending` / `m2 alerts --format json` / `m6 stats` / `m3 export` 在同一条 `sales_cli.py` 上共存可跑（`m5 quiz --random` 目前 rc=2 系 M5 分支尚未合入 main，非本窗口影响）。
- **P3 端到端取证**：起真实网关打 `GET /api/customer/profile?id=CUST-1001` → HTTP 200、`credit_limit`/`credit_used`/额度数字 **0 命中**（收口前该接口原样透出额度明文）。

**对 M8 的接口要点**

- 分层徽标与列表同源：读 `tier_counts` 而非自行统计；`tier_canonical` 是机读键，`tier` 是展示原值，勿在网关重算归一逻辑。
- 若照单接线 `/api/customer/list`，请经 `get_customer_portrait()` 取数（P3 剥离的唯一收口点），**不要**绕过去直拼 CRM 原始记录。

**提请裁定 / 遗留**

1. **系统建议 5/7 家降档**（新疆大全·云南绿硅·佛山南海铝业 重点→潜力、新安化工 重点→观察、苏州世培 观察→挽留，仅两家战略维持）：说明 mock 里手工填的层级偏乐观、或阈值偏严。**建议先校准层级样例/阈值再采信**，这正是"建议值不自动生效"的理由；本窗口未反向调权重去凑现值。
2. **权重与阈值目前硬编码在 `m4.py`**：方案 §3.3 要求"改规则=改表格"，待「M4客户画像」AI 表格 Base 落地后从配置表读取（一期先常量可评审）。
3. **建议层级尚无 `分层结果表` 可写**：Base 四表未建，现每次调用即时计算；表三落地后 `confirm-tier` 应改读表 diff（输出结构已按 §3.2 字段命名预留）。
4. mock 数据缺"潜力/挽留"两家剧情（现各 0 家），补 2 家后五级过滤与红灯区演示才完整。

**协作提醒**

- 本窗口全程 `git worktree`（`.wt-gui-m4-tier`）作业，目录已写入 `.git/info/exclude` 不污染他窗 `git status`；未在主工作区做任何写入或 `git add`。
- `progress.md` 按只追加方式写入本段（先备份原文件），不改写他人段落。
- 评审通过后合并建议 `--no-ff`；工作树清理：`git worktree remove .wt-gui-m4-tier`（`outputs/` 已被 gitignore，清单文件不入库）。

**下一步（M4 一期方案 §9 剩余步）**

1. 建「M4客户画像」Base 四表＋配置表（内联 `--records`，Windows 下 `--records-file` 静默失败）
2. 评分结果回写分层结果表，`confirm-tier` 改读表出 diff；权重/阈值外置到配置表
3. 季度首周一 09:00 分层任务 + 每日 08:00 指标/预警扫描（错峰 M2 的 08:30）
4. 流失预警正式挂 M2 事件型规则（编号与 M2 预置序列对齐，勿与 RM-05 混淆）；360 卡进视图走 M8 分支

---

## M7 · Q3 每日AI研报 · 分析提示词升级（窗口：本对话，分支 `dev/M7-report-pro`）

### 2026-09-15 · 分析段落从规则套话升级为可核验的产业判断（`28208c7`，17 文件全在 Q3 目录内）

**交付**

- `analysis/硅产业术语与决策知识库.md`：基差与升贴水判定表（含"基差图口径 vs 实时基差"双口径、期现异常阈值）、421#/441#/553#/3303# 元素与价差含义（化学级 vs 合金级）、广期所主力与现货联动及传导次序（报价与基差先变→开炉订单后变）、挺价/买入与卖出套保/锁价/催款窗口的成立与失效条件（结合开工率与仓单语境）、套话禁用表、facts 字段契约、P1 与合规红线。行业事实逐条标注来源册；两册交割品级表述差异登记为待核，不自行裁定。
- `analysis/分析提示词_v2.md`：输入契约 + 输出 JSON schema + 九条硬规则 + V1→V2 真实数据写法对照 + 10 条自检清单；`analysis/定时任务消息_v2.txt` 为 07:45 调度消息的替换稿（含首遍出报→写 V2 草案→门禁→终版出报两段式，未擅自改线上任务）。
- `core/analysis_facts.py`：把当日采集/沉淀数据编成机读事实包（盘面 + MA5/MA20 与三态用语 + 期现价差双口径 + 分牌号均价 + 开工率/产能 + 注册仓单 + 成本带 + `derived` 唯一派生量），落盘 `data/analysis_facts_latest.json`。
- `core/analysis_gate.py`：出报门禁（三要素必含／正文每个数字必须落在 facts 或 derived 内／合规与套话禁用词／决策恰 4 条且必含失效条件／日期一致），通过才写 `config/analysis_overlay.json` 并带 facts 指纹。
- `core/engine.py` 装载保护：门禁通过 + 同日 + 指纹一致才启用 V2，数据重采即自动失效并回落规则模板、在数据健康度写明原因；`core/renderer.py` 新增「分析要点速读（期现价差·均线方向·锁价窗口·催款窗口）」区块，口径对齐 M3 驾驶舱「千问办公分析要点」，并标注分析引擎与免责声明。

**验证**

- 三期 A/B 并排留档 `analysis/AB对比_近3期_V1规则模板_vs_V2千问分析.md`（A 侧从该期已归档研报原文抽取）：三要素覆盖 V1 **2/3**（缺锁价、无均线）→ V2 **3/3**；数值 100% 可溯源；负例（基差 401→411）实测被门禁拦下不上版。
- `tests/test_analysis_v2.py` **10/10 通过**（含"自行做算术也得拒"、易变文案不改指纹、overlay 生命周期）。
- 端到端实跑：首遍出报→V2 草案→门禁→重出报，终版报告确认 `分析引擎: qwen-v2.0`、V2 段落生效、速读区块渲染、HTML 7 项校验通过。

**顺手修的真实缺陷**

- 现货与开工率原按报告日精确查询，基线观测常在 T-1 → 规格价差信号天天"缺数"；改为取「≤报告日最近观测日」并透传观测日期（`latest_spot_date_upto` / `latest_indicator_date`），段落须写"（09-14 观测）"，不把 T-1 当今日。
- facts 指纹原含生成时刻文案，导致"生成分析→重跑出报"两步永远不匹配、V2 永不上版；已剔除易变字段。

**待裁定 / 遗留**

1. **是否替换 07:45 定时任务消息**（启用 V2 链路，需你确认；文本已备好，涉及线上调度未擅自改）。
2. facts 需补 DMC/兰炭/钢招标价当日项，并接 M3/M2 的库存天数与账期敞口，让催款窗口从方向性提示升级为可指到客户。
3. 提示词中的阈值（成本带 8,400/9,000/9,600、基差异常阈值 800）为系统估算口径，待品种负责人校准。
4. 报告页头"现货/指数截至…09-02～09-03 晨"等静态历史文案仍写死，属上一轮登记的遗留项。

### 2026-09-15 · 复盘修正并合入 main（合并提交 `5066628`，分支尖 `1a6d3f0`）

- **07:45 调度消息已替换**为 V2 链路版（计划 `45 7 * * 1-5` 与模型 flash 保持不变）：首遍出报导出事实包 → 按提示词写产业分析草案 → `analysis_gate` 门禁 → 终版出报；新增前置护栏：若执行目录尚无 `core/analysis_gate.py`（主工作区未同步主干），第4-6步如实跳过并在汇报首行标注原因，不得改代码绕过。
- **复盘抓出两处真问题并已修**：① 装载语义原比对整包 facts 指纹，而工业硅盘中每跳都改收盘/基差/均线 → 终版出报永远回落规则模板；改为"装载时用当前事实包重跑门禁"，只拒真正失实的引用并原文列出是哪几个数字，未引用字段漂移不误杀；② 测试把合成 overlay 写进生产 `config/analysis_overlay.json` 且失败时不清理，已改临时路径隔离，断言文案对齐实际原因，**10/10 通过**；合并后在 main 上复跑 compile + tests 全绿。
- 顺带记录：今天 07:45 的 error 是 `Missed execution (reason: startup)`（机器/客户端未开），非流水线故障——印证《日报模板固化与云端定时方案》方案 A（开机自启+防休眠、漏跑提醒）的必要性。
- ⚠️ **待总窗口处置**：07:45 实际执行路径是主工作区 `M7-扩展能力/Q3-每日AI研报`，该工作区仍停在 `dev/gui-m2-alerts`，故 V2 文件尚未落地到那里（护栏会显式报"未启用"而非报错）。需要总窗口在收口时把主工作区切到 main（切分支前请照例先提示文件会变），或指定由我执行 `git checkout main -- "M7-扩展能力/Q3-每日AI研报"`（只动 Q3，但会把 Q3 文件留在 index，存在被他人整盘提交吸入的风险，故未擅自做）。

## 盘点 · CRM 手册节点盘点窗口（dev/crm-node-audit → main 26b5af1，2026-09-15）

- **交付**：①《标准阶段与节点字典》V1.1（内贸口径）；②M2《功能文档》§1/§1.1/§6 更新。四笔提交：20bab3e（盘点）/db18b48（文档）/ef29421（内贸收口·字典）/ad13eb5（内贸收口·M2）。
- **盘点结论（内贸链）**：已确认 10（PRE-02/03/04/06、SAL-01/03/06、POST-01/02/03）+ 预设 5（PRE-01/05、SAL-02/04/05）；外贸链证据全部降级为"跨域参照"，SAL-04 是唯一回退案例（§5 留痕两行）。新增 §2.1 32 模块三段归属+业务域列、§4.4 域内确认门禁。
- **内贸关键锚点**：RM-06←内销合同·实际回传日期+盖章附件；RM-01←内销发票·预计收款日期+工作台内销预收/尾款提醒；SAL-06←内销发票金蝶回传实际开票日期；SAL-03←发货单 SAP 实际出库数量回传锁定；RM-03←寄样单客户反馈/合作意向（内贸无客户级报价回复字段）。
- **跨窗口提示**：M2《功能文档》§1 已改为"字典节点 ID + 手册节点"双引用口径，且 §1.1 记录内贸 SAP/EAS 双分支取数差异（EAS 为 CRM 只读镜像，不得用 CRM 编辑时间当节点时间）——方案 C/卡片 v2 窗口引用节点口径时以字典 V1.1 为准。
- **P3**：授信与价格底线内容零写入（涉敏模块仅登记名称），提取手册的临时文件已移出工作区。

### 2026-09-15 · 方案 C 落地已合入 main（`5078774`，分支 dev/M2-plan-c 已删）

**交付（四步全落地）**

- **短码引擎** `m2_flow.next_alert_code`：`RB-MMDD-序号`，以流水台账为计数源（重跑不重号、跨日重置），同现于卡片头/待办标题/流水主键三处——即群消息与记录的可寻址锚点。
- **卡片模板 v2.1 渲染器** `render_alert_card`：按 §4.3 占位符映射填充，脏字段（无金额/无日期）降级"—"不崩；红/黄/橙三色标按 severity 与事件规则选择。
- **提醒流水表**：AI 表格 Base「M2 提醒引擎」真实建成（baseId `r1R7q3QmWe7wZA6Gi67pON7QJxkXOEP2` / 表 `rcAdoZE` / 14 字段），本地台账镜像 `data/port_state/alert_flow_ledger.json`（已 .gitignore）按单号幂等 upsert。
- **`m2 poll` 三层锚定回收**：②待办 `isDone` 为权威完成信号 → ①短码正则扫描 → ③软匹配（客户名为准、发言者消歧、多义不回填）；状态三值（待处理/有进展/已完成）+ messageId 水位防重。
- **`m2 schedule`**：Windows 任务计划注册（08:30 dispatch、11:00/17:00 poll），**默认不自动注册**，须显式 `--install`。
- `m2 dispatch` 改造：群卡片（webhook+@）→ 红灯建**真实待办**（标题含短码）→ 摘要进待办评论 → 流水落库；新增 `--dry-run` 严格零副作用。

**两轮 review 共 9 项发现，全部修复**（这是本轮真正的价值所在）

- 契约类（实测踩出）：AI 表格记录体键名是 `cells` 非 `fields`；create 返回 `newRecordIds` 非 `recordIds`（漏了会导致 recordId 丢失、poll 无法回填）；`+record-update` 存在**读回校验假阴性**（服务端已写入却报 mismatch），代码返回 `applied_unverified` 不谎报也不误判失败；宿主环境 `dws.cmd` 被子进程调用会以 **rc=0 打印交接占位符**，若不识别会误判"已送达"——现一律降级 pending。
- 设计类：群消息"已回款"原本可绕过待办权威层直接判完成（**越权**），现改为有待办的记录只记"完成待确认"、下轮 isDone 核实；软匹配原要求发言者=责任人，导致同事/领导代报永远匹配不上，改为客户名为准+发言者仅用于消歧。
- 健壮类：水位 set 乱序截断可能丢新键导致重放 → 改有序追加+尾部截断+原子写；消息时间未归一（毫秒/ISO 混用会使水位整体失效）→ `_norm_time` 统一，脏值不参与；无 messageId 用合成稳定键；recordId 回查原取首条可能**改错行** → 必须校验命中行确为该单号，多行/零命中一律放弃；已完成记录本轮不再被消息回填污染；dry-run 原会写水位与去重缓存 → 全部关闭。

**验证**：34 项用例（短码/模板/台账 7 + poll 三层 16 + AI 表格契约 5 + dry-run 零副作用 6）合并前后各跑一遍全过；命名护栏 0 违规；`m2 alerts` 4红/1黄回归；cockpit 红灯区 5 条 severity 齐全。与 CRM 窗口对 M2 §1/§1.1 的字典 V1.1 改动自动合并无冲突（两版内容均保留）。

**真实资产登记**（详见功能文档 §7.2，含删除方式）：Base + 表 + 连通性验证记录 recordId `amW6KAvqgt` + 演示待办 taskId `57155442234`。

**待你决定的一步**：`m2 schedule --install` 会真的注册 Windows 每日任务（08:30 起每天向主测试群推卡片并建待办），我**没有**擅自注册。要启用请在真实终端跑该命令，或让我来做。

**跨窗口提示**：live 接入时节点取数须按字典 V1.1 锚点（如 RM-06 用内销合同"实际回传日期+盖章附件"，EAS 为只读镜像不得用 CRM 编辑时间），当前实现读 Mock 端口。


---

## 总窗口 · 收口合并记录（2026-09-15）

- **三窗口合入 main**：`4c9903b` M3 block-meta/v1｜`91e1312` M4 分层过滤+季度确认（P3 收口含在内）｜`156101c` M5 随机抽题+按人审计。sales_cli.py 两次 auto-merge 无冲突，合并后六模块命令共存回归全绿（m1 pending/m2 alerts/m3 export/m4 list --tier/m5 quiz --random/m6 stats 各 --json 实测 rc=0），命名护栏 0 违规。
- **LLM 端口收编**：工作区未提交的 PORT-08（内网 vLLM Qwen3.8-27B-FP8）经实测（health 66ms、晨会抽取 3 条带节点 ID）后提交 `7912535`。
- **项目记录**：progress.md 与 0915 日报入库 `f9fd0e6`；根目录提词台重复副本删除（正本 汇报PPT/）。
- **清理**：丢弃主工作区陈旧回退副本（sales_cli.py 缺 m2 poll/schedule 段、m1.py 未含 stderr 修复——均为已合并内容的旧版）；六个分支（m1/m2/m3/m4/m5/M7-report-pro）核实全并入 main 后删除，三个 worktree 移除；.gitignore 补：base api.md（token 注记按凭据口径）、CRM 手册原件（19.9MB）、data/knowledge*（M6 提请裁定项照此收口）。
- **移交 M8（集成收口窗口）待办登记**：①按契约接线 /api/backfill/pending|confirm、/api/alerts（含 group/审批待办降级+template_id 槽）、/api/customer/list（经 get_customer_portrait 保 P3 剥离）、/api/health、/api/config/reload；②大屏按 block-meta/v1 渲染（演示徽标/更新时间/STALE 横幅/空态；红灯过滤统一 severity——M3 段 KPI 2 vs severity 4 口径待主人裁定后随接线定）；③M3 存量缺口：大屏读 total_receivables_text/si_close 等格式化字段而 view model 只出原值，接线时补格式化字段或改读原值；④大屏检索出处改读 source_root/source_path（M6 移交）。
- **其他挂起**：m2 schedule --install（真实注册 Windows 任务，等主人发话）；M4 权重阈值校准（5/7 家降档建议 vs mock 手工层级）；M6 QA 方案 §3.3 镜像目录口径一行文档对齐；M7 facts 补 DMC/兰炭当日项与阈值负责人校准；两册交割品级表述差异待核（M7 分析知识库登记）。

## 9. 运维与规则配置控制台窗口（dev/gui-control-config，2026-09-16 合入 main 4f6048e）

**依据**：《AI 销售中台·系统运维与规则配置控制台升级方案》（用户提供的 sales_control_gui_plan.md）三步规格书。

**交付**：
1. **配置底座**：`config_manager.py`（根级模块——方案原名 core/config_manager.py，因 ports/market_port 把 M7 研报的 core 包目录插到 sys.path 首位造成包名遮蔽，落地为根级模块）；`data/port_state/contacts_directory.json` 七人多维花名册（部门/职位/角色/负责品类/钉钉ID/手机号/在职与提醒开关）；`data/port_state/sla_rules_config.json` RM-01~07 阈值字典（advance_days / overdue_red_days / min_amount_threshold / overdue_days / stagnant_hours / respond_hours / followup_hours，含 is_enabled 与 severity_default）。强类型 dataclass 读写 + 原子落盘（tmpfile+os.replace）+ 进程内写锁；花名册保存自动派生 dingtalk_routes.json 的 contacts 映射（role 取 title 优先，原 4 人条目逐字节不变、新增张毅/桂凯/许凯涯）。
2. **m2.py 阈值解耦**：scan_all_sla_rules 现读配置（改阈值/启停即刻生效，无需重启）。判定信号优先取单据状态自带数值（"逾期超期N天"/"临期T-N" 正则提取），缺失再按日期推算——默认阈值下输出与硬编码版**逐字节一致**（5 条：RM-01 临期1红2 + RM-06 1 + RM-07 1）。阈值联动 T1~T5 实测：金额门槛2000万→3条、倒计时窗口[1]→临期消失、红灯天数10→逾期5天降黄灯、回传超期30天→RM-06消失、禁用RM-07→物流告警消失。
3. **sales_gui.py 四标签页重构**：⚡控制台与调度（8端口徽章+手动动作+自动轮询+彩色控制台）/ 🔌端口与数据源（模式热切换 set_port_mode 写盘、BaseURL/Token/通义千问 model/max_tokens/temperature 参数编辑、保存清缓存即刻生效）/ 👥通讯录与群聊（花名册增删改查+部门角色筛选+CSV导出、群聊资产 CRUD+连通测试）/ ⚙️规则与阈值（7 条规则启停/天数/金额/严重度卡片编辑、路由矩阵迁入）。**线程安全修复**：新增 ui_queue 把工作线程的 UI 更新投递回主线程执行、调度勾选状态主线程先捕获——根除原版工作线程直调 BooleanVar.get()/root.after 的跨线程 Tcl 隐患。
4. **文档**：M2 功能文档 §8 登记阈值外置口径与验证记录。

**验证**：m2 scan/alerts 前后逐字节一致；dispatch/poll --dry-run 零副作用回归；GUI 冒烟（四页签/端口编辑器三种形态/规则卡片/花名册筛选/路由矩阵/界面调阈值→预警即时变动）；test_ui_naming 0 违规；py_compile 全过。

**遗留与注记**：
- RM-02~05 阈值已预置但扫描引擎未实现（对应单据源未接通，与字典口径一致，配置就绪待接通即启用）；
- ports_config.yaml 经界面写盘会丢失注释（yaml.safe_dump 固有），仓库保留注释正本，运行时写盘后注释不再回补；
- 方案 §三 的 web_server.py `/api/config/*` 管理端点不在本次三步任务范围，未实现（GUI 直连 config_manager 已闭环）。
