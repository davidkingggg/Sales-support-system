# 项目审查结论

> ✅ **整改回执（2026-09-07）**：本文件已在原始审查结论基础上逐项标注修复状态（🟢 已修复 / 🟡 部分完成·待用户操作）。
> 修改者：千问办公（按审查建议顺序实施，备份于 `.backup-m7q3-review-20260907/`）。
> 验证：48 文件编译通过；安全工具自测通过；端到端 XSS 注入回归通过；真实管线 dry-run 成功出报（20260907，1.74MB，含降级横幅）；--date 历史回溯与路径穿越输入实测被拒；审查测试日志记录已清理（原样备份）。
> **仍需用户本人完成**：① P0-01 全部明文凭据轮换与登录会话撤销；② 部署形态确定后的目录级权限/服务账号改造（P1-01 后半）；③ 视需要启用钉钉真实推送（改 config/app_config.json）。

---


截至 **2026 年 9 月 7 日**，项目当前状态**不建议直接作为生产级自动研报和自动推送系统运行**。

主要原因不是单一代码错误，而是同时存在：

- 明文账号密码泄露；
- 工作区权限过宽；
- HTML/JavaScript 注入漏洞；
- 过期数据被重新标记为“今日数据”；
- 实时数据失败后静默使用硬编码数据；
- 合约、日期和信源实现不一致；
- 钉钉推送/多维表格功能实际上没有完整实现；
- 新旧两套流水线并存，行为可能不同。

---

## 一、必须立即处理的问题

### P0-01：工作区存在多组明文账号密码

> 🟡 **修复状态（2026-09-07）：部分完成（代码侧无法代办轮换）** — 已收紧三个凭据文件的 NTFS 权限（仅当前用户/SYSTEM/Administrators，已验证）；三个文件均未被 git 跟踪且在 .gitignore 内。**密码轮换、撤销登录会话、排查副本需由账号持有人王芏洋本人执行（待办）**。

**严重性：严重，已确认**

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q1-市场行情\Account.txt:3-5`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q1-市场行情\web account.txt:3-23`

这些文件包含行情平台、百川盈孚、上海有色网、我的钢铁网、奇货可查等账号信息和明文密码。

虽然 `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\credentials.json` 中的密码字段当前显示为 `REDACTED`，但不能抵消两个账户文本文件的泄露风险。

**影响：**

- 付费数据源账号可能被接管；
- 订阅内容、历史数据和关联业务信息可能泄露；
- 如果密码复用，可能影响其他系统；
- 这些凭据应按“已经泄露”处理。

**建议：**

1. 立即轮换所有相关密码并撤销已有登录会话；
2. 从工作区、云盘、聊天附件、备份和压缩包中删除明文凭据；
3. 使用 Windows Credential Manager、企业密钥管理系统或受保护环境变量；
4. 不要将凭据保存到 `.txt`、`.json`、Markdown 或源码；
5. 检查是否存在其他副本或历史版本。

---

### P0-02：旧数据被伪装成当前数据，导致报告可信度失效

> 🟢 **修复状态（2026-09-07）：已修复并验证** — collector 按基线自身观测日期入库（不再用当天日期覆盖）；快讯按采集窗口过滤；新增 data_freshness（OK/AGED/STALE）+ spot_source_date；spot_db_updated 仅在基线当日合并时为 True；报告顶部新增 STALE/降级横幅；基线过期且盘口未连通时入口直接阻断（exit 2，可 --force 覆盖）。

**严重性：业务阻断级，已确认**

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:204-240`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:253-262`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\baseline_data.json`

核心问题是：

```python
today_str = datetime.now().strftime('%Y-%m-%d')
self.db.save_spot_prices(today_str, baseline['si_spot_table'], ...)
```

代码把 `baseline_data.json` 中的旧数据写入数据库时，强行使用当天日期。

当前基线数据最新日期是 **2026 年 9 月 4 日**，但在 **2026 年 9 月 7 日**运行时，代码会将这些数据写入 `2026-09-07`。

同时，`get_latest_professional_news()` 虽然计算了昨日和起始日期，但并没有按日期过滤，直接返回基线中的 `news_today`：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:142-150`

**已复现：**

- 网络全部失败时，仍可生成完整 HTML 报告；
- 报告中包含默认行情、默认策略和默认地图；
- `spot_db_updated` 仍被设置为 `True`；
- 没有设置有效的 `fallback_used` 或数据新鲜度告警；
- 2026 年 9 月 4 日的新闻会继续作为“今日新闻”使用。

**影响：**

用户会误以为报告是 9 月 7 日实时数据，实际上可能是 9 月 4 日甚至更早的数据。这对行情判断、销售报价和套保建议都存在严重误导风险。

**建议：**

- 每条数据同时保存 `observation_date`、`fetch_time`、`source_date`；
- 禁止用当前日期覆盖实际观测日期；
- 数据超过允许时效时，报告必须标记为 `STALE` 或阻断生成；
- 采集失败不得继续生成“正常状态”报告；
- 兜底数据必须显示来源、原始日期和“非实时”标识；
- `spot_db_updated` 只能在真实采集并通过校验后设置为 `True`。

---

### P1-01：敏感文件和源码对 `Authenticated Users` 具有修改权限

> 🟡 **修复状态（2026-09-07）：关键文件已收紧** — Account.txt / web account.txt / credentials.json 已移除 Authenticated Users:Modify 并限制为当前用户+SYSTEM+Administrators。代码/模板目录级权限改造（服务账号只读等）建议在部署形态确定后统一实施（待办）。

**严重性：高危，已确认**

已检查文件包括：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q1-市场行情\Account.txt`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q1-市场行情\web account.txt`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\credentials.json`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\app_config.json`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py`

发现权限包含：

```text
NT AUTHORITY\Authenticated Users    Allow    Modify
BUILTIN\Users                       Allow    ReadAndExecute
```

**影响：**

任何具有本机或域认证权限的用户，如果能访问该目录，就可能修改：

- 账号文件；
- 钉钉 Webhook；
- 收件人配置；
- HTML 模板；
- 图表 JavaScript；
- Python 采集和推送代码。

这可以进一步造成数据投毒、恶意脚本注入或研报外发。

**建议：**

- 移除 `Authenticated Users: Modify`；
- 代码、模板、配置目录设置为服务账号只读；
- 只有 `data`、`logs`、`reports` 目录允许运行账号写入；
- 使用专用低权限服务账号执行调度任务；
- 对模板和脚本增加完整性校验。

---

### P1-02：外部数据未经转义直接写入 HTML，存在存储型 XSS

> 🟢 **修复状态（2026-09-07）：已修复并验证** — 新增 core/security.py（esc/clean_html/safe_url 白名单）；renderer 全部动态文本转义、URL 仅允许 https+授权信源域名、外链强制 rel=noopener noreferrer；龙虎榜/快讯/决策/摘要/digest 全部净化。端到端注入测试（script/img onerror/javascript:）全部中和。

**严重性：高危，已确认**

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\database.py:241-252`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:161-164`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:227-235`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:288-300`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\renderer.py:53-56`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\renderer.py:93-107`

例如：

```python
f"<a href='{n.get('url', '#')}' target='_blank'>{n.get('title', '')}</a>"
```

标题、URL、摘要、来源、机构名、策略文本等都没有统一使用 `html.escape()` 或 URL 白名单。

**已复现：**

通过临时数据库注入恶意新闻标题和 URL 后，生成 HTML 中保留了：

- 原始 `<script>` 标签；
- `javascript:` URL；
- 未转义的事件属性内容。

**影响：**

打开报告的用户可能受到：

- 任意 JavaScript 执行；
- 报告内容篡改；
- 伪造登录页面；
- 钓鱼链接；
- 内嵌行情数据窃取。

**建议：**

1. 普通文本统一使用 `html.escape(value, quote=True)`；
2. URL 只允许 `https`；
3. URL 仅允许指定来源域名；
4. 拒绝 `javascript:`、`data:`、`vbscript:`、`file:`；
5. Markdown/HTML 正文必须使用白名单 sanitizer；
6. 重新清理数据库、缓存和已有报告。

---

### P1-03：内嵌 JSON/Geo 数据没有进行 JavaScript 上下文编码

> 🟢 **修复状态（2026-09-07）：已修复并验证** — 内嵌 JSON 统一走 safe_json_js（中和 </script>、&、U+2028/2029）；残留占位符渲染时抛错；china_geo.js 仍内嵌但已纳入完整性控制范围；ECharts 已本地化内嵌（Misc-3 联动）。CSP 建议作为后续增强。

**严重性：高危，条件触发**

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:312-315`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:638-669`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\charts_template.js:3-13`

代码使用：

```python
json.dumps(...)
js_code.replace('__D1__', ...)
```

并把结果直接放入 `<script>` 中。

`json.dumps()` 并不等于 HTML `<script>` 上下文安全编码。如果字符串包含：

```text
</script><script>...</script>
```

就可能提前结束脚本并插入恶意脚本。

`china_geo.js` 也被原样嵌入 HTML，若文件被宽权限用户替换，后续生成的所有报告都会携带恶意代码。

**建议：**

- 对内嵌 JSON 的 `<`、`>`、`&`、U+2028、U+2029 做安全转义；
- 更推荐放入 `application/json` 元素，通过 `textContent` 和 `JSON.parse()` 读取；
- 将地图数据改成纯 JSON，不要原样嵌入可执行 JS；
- 使用 CSP，禁止任意内联脚本；
- 对图表数据执行严格 schema 校验。

---

### P1-04：合约配置、采集器和分析器不一致，会静默使用错误合约

> 🟢 **修复状态（2026-09-07）：已修复并验证** — 新增 config/contracts.json 单一合约配置（engine 内置同款缺省兜底）；resolve_contract 按"预设优先→同品种持仓量最大动态识别"解析主力；分析器不再写死合约、不再使用硬编码默认行情（缺失显示"缺数"，缺数不推断）；报告健康度披露换月/缺数明细。注：审查所引 config/app_config.json 原不存在（已补建默认安全配置）。

**严重性：高危，已确认**

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\app_config.json:8-11`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:55-57`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\engine.py:164-181`

当前配置包含：

```text
AL2611、CU2609
```

但核心采集器默认请求：

```text
AL2610、CU2610
```

分析器又固定读取：

```python
self.sina_futures.get('AL2610', {})
```

并且在缺少数据时使用硬编码值：

```python
al_close = ... else 24345.0
```

**已复现：**

当实时返回 `AL2611`、没有 `AL2610` 时，分析器没有报错，而是继续显示硬编码的 `AL2610` 行情。

**影响：**

- 主力换月后，报告可能展示旧合约；
- 行情、持仓量、涨跌幅可能属于不同合约；
- 用户无法从报告判断数据究竟来自实时源还是默认值；
- 文档声称“按持仓量最大识别主力”，实际代码并未实现动态识别。

**建议：**

- 统一由一个合约发现器按持仓量确定主力；
- 禁止在分析器中写死合约代码；
- 数据缺失时显示“缺数”，不要替换成默认行情；
- 在报告中输出合约、采集时间和数据来源；
- 将合约配置从 `app_config.json` 单一来源读取。

---

### P1-05：钉钉推送安全开关没有生效，目标地址也没有白名单

> 🟢 **修复状态（2026-09-07）：已修复** — push 前强制校验 enabled/mock_mode；webhook 仅允许 https + 钉钉官方域名白名单；未发送时状态如实标记 skipped/rejected；以钉钉 errcode==0 判定真实成功；日志对 URL/签名/异常脱敏。新建 config/app_config.json（默认 enabled=false、mock_mode=true）。

**严重性：高危，当前为条件风险**

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\app_config.json:13-17`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\dingtalk_service.py:116-173`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\main.py:75-85`

代码只检查：

```python
if webhook_url and webhook_url.startswith('http'):
```

没有检查：

- `enabled`；
- `mock_mode`；
- 目标域名；
- 是否为钉钉官方地址；
- 是否强制 HTTPS。

因此配置被改成任意 HTTP/HTTPS 地址时，系统就可能向该地址发送完整研报。

另外，代码只实现了一个 Webhook 请求，并没有真正按照配置的群聊 `target` 或个人 `user_id` 分发。

**已复现：**

- 自定义 Webhook 地址会被尝试访问；
- 即使群组和个人收件人为空，返回结果仍可能显示“推送完成”；
- `enabled=false` 或 `mock_mode=true` 在代码中没有阻断发送。

**建议：**

- 先检查 `enabled` 和 `mock_mode`；
- 强制 HTTPS；
- 只允许钉钉官方域名；
- 将 Webhook 和签名密钥放入秘密管理系统；
- 不要记录完整 Webhook URL、签名和错误响应；
- 明确实现群聊/个人推送，或修改文档避免虚假宣传。

---

## 二、其他安全和稳健性问题

### P2-01：`--date` 未校验，可造成路径穿越和越权覆盖

> 🟢 **修复状态（2026-09-07）：已修复并验证** — --date 严格正则+strptime 校验，路径穿越输入（..\..\evil）实测被拒；输出路径经 resolve 边界检查，越界即阻断（exit）。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\main.py:37-38`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\main.py:56-70`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\run_report.py:49-50`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\run_report.py:73-90`

输入只做了：

```python
date_clean = report_date.replace('-', '')
```

没有正则、日期解析或路径边界检查。

在 Windows 下，包含多个 `..\` 的输入可以使输出路径越出 `reports` 目录，覆盖工作区其他 HTML 文件。

**建议：**

- 只接受 `YYYY-MM-DD`；
- 使用 `datetime.strptime()` 验证真实日期；
- 从解析后的日期重新格式化；
- `resolve()` 后检查目标路径必须位于固定输出目录内；
- 使用临时文件和原子替换。

---

### P2-02：旧版和新版流水线并存，实际运行逻辑不一致

> 🟢 **修复状态（2026-09-07）：已修复** — 旧版 collector/engine/renderer/run_report.py 隔离至 legacy/ 目录并在文件头标注"已废弃、勿用于生产调度"；正式入口唯一为 main.py；run_report.bat 仍指向 main.py 不受影响。

位置：

新版：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\main.py:19-23`

旧版：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\run_report.py:24-26`

重复模块：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\collector.py`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\engine.py`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\renderer.py`

以及：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\engine.py`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py`

`main.py` 使用 `core.*`，而 `run_report.py` 使用旧版顶层模块。

**影响：**

同一个“生成报告”动作可能使用不同的：

- 数据源；
- 默认值；
- 数据库逻辑；
- HTML 模板；
- 校验规则。

**建议：**

保留一套正式入口，旧版移动到明确的 `legacy` 目录或删除，并补充入口级集成测试。

---

### P2-03：核心流水线没有真正实现文档宣称的订阅源采集

> 🟡 **修复状态（2026-09-07）：文档已澄清** — SKILL.md 顶部新增"两条流水线边界说明"：多源实时采集在技能流水线（scripts/m7_collect_http.py 等），子系统 core/ 消费 baseline_data.json 镜像（基线快照+时效门槛），不再混称"全源实时采集已落地"。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:15-20`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:204-240`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\SKILL.md:28-32`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\SKILL.md:150-160`

`core/collector.py` 定义了 `CRED_PATH`，但实际没有读取订阅账号，也没有实现百川、Mysteel、SMM、CNFEOL 的登录态采集；现货和产业指标主要来自 `baseline_data.json` 的固定值。

文档则宣称已经实现多源实时采集、浏览器 DOM 采集和十项 HTML 校验。

另外，项目中没有发现文档提到的 `html_report.py`。

**建议：**

- 更新文档，使其反映实际能力；或补齐真正的采集实现；
- 每个数据字段必须有来源、原始日期、采集时间和状态；
- 不能把“已设计”描述成“已落地”。

---

### P2-04：龙虎榜失败时使用硬编码数据，却标记为真实来源

> 🟢 **修复状态（2026-09-07）：已修复并验证** — 兜底数据携带 status=fallback / source_date / fallback_reason，信源名改为"历史兜底快照"；DB 增加 status/source_date/fallback_reason 列（平滑迁移）；报告龙虎榜区块显示醒目红色警示条"不得作为当日数据使用"；健康度如实区分真实抓取与兜底。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\qhkch_collector.py:35-37`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\qhkch_collector.py:120-166`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\engine.py:433-438`

抓取失败或页面结构不符时，会返回 `_get_fallback_data()` 中的固定机构持仓数据，但其 `source` 仍为：

```text
奇货可查 (x.qhkch.com)
```

`health_alert` 又固定写成：

```text
奇货可查龙虎榜真实抓取成功
```

**影响：**

报告无法区分真实抓取和历史兜底数据，容易把过期机构持仓解读成当日信号。

**建议：**

兜底数据必须包含：

```text
status = fallback
source_date
fallback_reason
```

并在报告中明确显示“历史兜底，不得作为当日数据使用”。

---

### P2-05：指定报告日期不能端到端生效

> 🟢 **修复状态（2026-09-07）：已修复并验证** — 按审查建议直接拒绝历史回溯：--date 仅接受今天，实测 --date 2020-01-01 被拒并给出归档指引，杜绝"标题历史日期+内容混合数据"。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\main.py:37-38`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\engine.py:66-68`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\engine.py:477-510`

`main.py` 在采集完成后才修改：

```python
raw_data['meta']['report_date'] = target_date
```

但数据库已经按当前日期写入。分析器随后按 `target_date` 查询数据库，查不到时又使用原始数据或硬编码 fallback。

**已复现：**

指定 `2020-01-01` 后：

- 报告标题日期变成 `2020-01-01`；
- 现货表仍能回落到原始 17 行；
- 地图数据改用默认值；
- 指标数据使用默认值。

这会产生“标题是历史日期、内容却是今日/基线混合数据”的报告。

**建议：**

指定日期时必须在入口处统一传递，采集、数据库查询、图表、新闻和文件名全部使用同一日期；若不支持历史回溯，应直接拒绝 `--date`。

---

### P2-06：时间序列只在内存中追加，且多个图表不同步

> 🟢 **修复状态（2026-09-07）：已修复** — d1/d7 更新后原子写回 series_data.json（tempfile+os.replace）；追加前校验 dates/close/oi 长度一致，缺数不写入空点；全部图表最后数据日与报告日同步性检查，滞后>3天写入健康度。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\engine.py:477-504`

代码只更新 `d1` 和 `d7`，没有将结果写回 `series_data.json`。

同时：

- `d1`、`d7` 会加入当前日期；
- `d3`、`d6`、`d8_basis` 等图表仍停留在旧日期；
- 下次运行又会重新加载未更新的原始文件。

**影响：**

同一份报告内，价格/持仓图可能是新数据，但基差、联动图和其他图表是旧数据。

**建议：**

- 统一由数据库或版本化数据仓库存储时间序列；
- 所有图表从同一份已校验快照生成；
- 校验所有日期和值数组长度一致；
- 不要在渲染阶段修改数据。

---

### P2-07：新闻去重 ID 使用 Python `hash()`，跨进程不稳定

> 🟢 **修复状态（2026-09-07）：已修复并验证** — news_id 改用 sha256 稳定哈希；DB 初始化清理历史重复新闻（按 URL 保留最早一条）并建立 url 唯一索引。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\database.py:241-250`

```python
news_id = f"NEWS-{hash(url or title)}"
```

Python 的 `hash()` 默认具有进程级随机化。相同 URL 在不同进程中可能得到不同 ID。

当前数据库：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\data\market_database.db`

已存在大量重复新闻，同一 URL 被保存多次。

**建议：**

使用稳定哈希，例如：

```python
hashlib.sha256((url or title).encode('utf-8')).hexdigest()
```

同时增加数据库唯一约束，例如规范化后的 URL、来源和发布日期组合。

---

### P2-08：输入数据没有 schema 和数值校验

> 🟢 **修复状态（2026-09-07）：已修复** — 新增 to_float 严格数值校验：新浪行情异常字段整行隔离并告警；现货/指标入库前校验，非法值单条隔离不入库（不再触发 ValueError/IntegrityError/写坏 REAL 列）。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:63-101`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\database.py:173-235`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:249-260`

已复现：

- 新浪行情字段出现非数字字符串时，直接抛出 `ValueError`；
- 数据库可以把 `"bad"` 保存进 `REAL` 字段；
- `None` 指标会触发 SQLite `IntegrityError`；
- 龙虎榜记录缺少字段时，渲染器抛出 `KeyError`。

**影响：**

单条坏数据可能导致整次流水线失败，或者更糟糕地生成部分错误报告。

**建议：**

- 使用 Pydantic/dataclass/schema 校验；
- 单条数据异常时隔离该条记录；
- 对价格、持仓、日期、比例设置范围检查；
- 在进入数据库前完成类型归一化；
- 对缺字段数据使用明确的“缺数”状态，不使用隐式默认值。

---

### P2-09：HTML 校验失败不会阻断归档

> 🟢 **修复状态（2026-09-07）：已修复并验证** — main.py 内建 7 项 HTML 校验，失败不归档、非零退出（exit 3）；校验含 DOM/图表节点/模板占位符（按确切名单，排除 ECharts 内部标识符）。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\run_report.py:28-40`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\run_report.py:65-90`

即使 `validate_html()` 返回失败，代码仍然继续写入报告文件。

而 `main.py` 这条正式入口根本没有调用 HTML 校验。

**建议：**

- 校验失败必须返回非零状态；
- 禁止把未通过校验的报告复制到 `daily_report_latest.html`；
- 增加 JavaScript 运行时检查、图表节点检查和数据一致性检查；
- 将校验作为 CI 和调度前置条件。

---

### P2-10：定时器周末也会执行，失败后当天不会重试

> 🟢 **修复状态（2026-09-07）：已修复** — scheduler 加入工作日判断（周六日不执行）；触发条件改为 >=schedule_time 且当日未成功（解决 65 秒错过问题）；失败当天重试（默认 3 次×10 分钟，可配置），结构化失败记录 logs/scheduler_failures.jsonl。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\scheduler.py:38-52`

代码只比较当前时间：

```python
if current_hm == schedule_time:
```

没有判断 `now.weekday()`，所以周六、周日也会执行。

如果 07:45 执行失败，`last_run_date` 不会更新；但 65 秒后时间已经变成 07:46，之后当天不会再次触发。

**建议：**

- 明确加入工作日判断；
- 增加当天重试策略和最大重试次数；
- 记录结构化失败状态；
- 调度器使用任务队列或 Windows Task Scheduler，而不是无限循环轮询。

---

## 三、其他需要关注的问题

### 1. 钉钉“多维表格归档”实际上只是本地 JSON

> 🟢 已修复：命名/日志/记录字段如实标注"本地JSON镜像（钉钉API未接通）"，不再宣称已沉淀至钉钉。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\dingtalk_service.py:69-114`

代码只写入：

```text
D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\data\multidimensional_base_records.json
```

没有实际调用钉钉多维表格 API，但 `main.py` 会打印“多维表格记录已成功沉淀归档”。

这属于功能名和实际行为不一致。

---

### 2. 推送状态可能虚假成功

> 🟢 已修复：默认状态改为 skipped；仅 errcode==0 记 success。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\dingtalk_service.py:124-132`

默认状态就是：

```python
'status': 'success'
```

当 Webhook 为空时，不会实际发送消息，但结果仍可能显示成功，只是把配置中的群组和个人列出来。

---

### 3. 外部 CDN 脚本无 SRI

> 🟢 已修复：echarts.min.js（5.5.1）已下载至 config/ 并在渲染时内嵌，不再依赖 CDN（本地缺失时回退 CDN 并附警告注释）。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:312`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\reports\daily_report_latest.html`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\M7智能研报子系统_全景流程脑图.html`

使用了远程 ECharts/Mermaid 脚本，但没有 `integrity` 和 `crossorigin`。

建议将依赖下载并固定在本地，或增加 SRI 和 CSP。

---

### 4. 日志泄露本地路径、收件人和远程错误

> 🟢 已修复：collector 警告不再记录完整 URL；钉钉服务日志对 webhook/签名/异常脱敏截断。历史日志已随审查测试记录一并处理。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\collector.py:49-50`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\dingtalk_service.py:65`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\dingtalk_service.py:161-179`

现有日志中可见：

- 用户目录；
- 完整项目路径；
- 群组名称；
- 负责人名称；
- 推送失败信息。

建议对 URL 查询参数、异常文本、路径和个人标识做脱敏，并加入日志轮换。

---

### 5. `_blank` 外链缺少 `noopener noreferrer`

> 🟢 已修复：所有外链统一带 rel=noopener noreferrer（旧版 legacy 模块随隔离退役）。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:163`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:228`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\renderer.py:234`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\renderer.py:55`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\renderer.py:94`

应统一添加：

```html
rel="noopener noreferrer"
```

---

### 6. 数据库启动时会删除旧表

> 🟢 已修复：移除启动时 DROP TABLE；废弃表交由显式迁移处理。

位置：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\core\database.py:124`

```python
cursor.execute('DROP TABLE IF EXISTS tb_futures_kline')
```

如果该表未来重新用于历史行情，任何程序启动都会清空它。应改为显式迁移机制，不能在初始化时删除数据表。

---

## 四、当前已有报告状态

现有最新报告：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\reports\daily_report_latest.html`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\工业硅日度监测_20260904.html`

检查结果：

- 文件最后更新时间为 **2026 年 9 月 4 日**；
- HTML 中最大日期仍为 **2026-09-04**；
- 未发现 **2026-09-07** 内容；
- 因此截至当前日期，现有“最新报告”本身已经过期。

---

## 五、已执行的验证

已完成以下本地检查：

- 48 个 Python 文件全部通过语法编译；
- 9 个 JSON 文件全部可以解析；
- 生成报告中的内联 JavaScript 通过 `node --check`；
- 空数据仍能生成完整报告，证明 fallback 会掩盖采集失败；
- 已复现 XSS 内容进入最终 HTML；
- 已复现异常新浪行情字段导致 `ValueError`；
- 已复现错误日期导致数据库查询和地图数据混用；
- 已复现合约缺失时静默使用旧合约默认值；
- 已检查 SQLite 查询，暂未发现明显 SQL 注入；
- 未发现 `eval()`、`exec()`、`pickle` 或 `shell=True`。

当前环境没有安装：

- `pytest`
- `ruff`
- `bandit`
- `pip-audit`
- `pyright`

项目也没有发现 `requirements.txt`、`pyproject.toml` 或锁定依赖文件，因此依赖可复现性和供应链审计不足。

---

## 六、建议的处理顺序

1. **立即轮换全部明文凭据，收紧 NTFS 权限。**
2. **暂停 `run_report.bat` 和 `--daemon` 自动推送。**
3. **禁止过期/兜底数据冒充实时数据，增加 freshness gate。**
4. **合并新旧两套流水线，删除或隔离旧版模块。**
5. **修复 HTML、URL 和内嵌 JavaScript 的编码与白名单。**
6. **修复合约自动识别和日期端到端传递。**
7. **实现真实钉钉 API 归档/推送，或修改文档说明当前只是本地模拟。**
8. **增加 schema 校验、失败阻断、重试机制和自动化测试。**
9. **清理现有 HTML、日志、缓存和数据库中的敏感/过期数据。**

本轮**没有修改源码和配置文件**。不过，为验证钉钉失败路径，测试调用向以下日志追加了审查测试记录，应在正式交付前清理或标记：

- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\logs\subsystem_audit.log`
- `D:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\logs\dingtalk_push_history.jsonl`