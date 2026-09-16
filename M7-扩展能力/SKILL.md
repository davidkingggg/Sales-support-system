---
name: m7-daily-report
name_en: Daily AI Market Report (M7-Q3)
name_zh: 每日AI研报（硅产业链）
description: Executes the daily AI market research report workflow for the silicon industry chain (M7-Q3) - Sina futures daily K-lines, market platform APIs, subscribed-source page scraping (Baichuan/SMM/Mysteel via browser DOM, never touch API auth), SPOT CHECK reconciliation, ECharts HTML report generation, validation and delivery. Use when the user asks to generate or run the daily market report, or mentions M7-Q3, 每日AI研报, 硅产业链日报, 工业硅/硅铁/有机硅行情日报.
description_en: Executes the daily AI market research report workflow for the silicon industry chain (M7-Q3) - Sina futures daily K-lines, market platform APIs, subscribed-source page scraping (Baichuan/SMM/Mysteel via browser DOM, never touch API auth), SPOT CHECK reconciliation, ECharts HTML report generation, validation and delivery. Use when the user asks to generate or run the daily market report, or mentions M7-Q3, 每日AI研报, 硅产业链日报, 工业硅/硅铁/有机硅行情日报.
description_zh: 执行硅产业链每日AI研报工作流（M7-Q3）：新浪期货日K、行情平台API、订阅源页面抓取（百川/SMM/Mysteel 浏览器DOM，严禁碰接口鉴权）、SPOT CHECK对账、ECharts HTML报告生成、校验与交付。当用户要求生成/跑每日市场研报、今日研报，或提到 M7-Q3、每日AI研报、硅产业链日报、工业硅/硅铁/有机硅行情日报时使用。
argument-hint: Say "生成今日研报", optionally with report date or output path
argument-hint-en: Say "生成今日研报", optionally with report date or output path
argument-hint-zh: 直接说"生成今日研报"，可附报告日期或输出路径
user-invocable: true
version: 1.0.0
---

# M7-Q3 每日AI研报 · 输出工作流文档

> 版本 V1.0（2026-09-02，依据 2026-09-01 实际跑通的全链路整理）
> 适用范围：硅产业链每日研报（工业硅 / 硅铁深度 + 有机硅外贸 + 深加工品种）
> 关联方案：`M7-扩展能力/Q3-每日AI研报/每日AI研报输出方案.md`（本文件是其执行层的操作手册）

> ⚠ **两条流水线边界说明（2026-09-07 审查 P2-03 澄清）**
> - **技能流水线（本文件描述）**：`skills/m7-daily-report/scripts/` 下的 `m7_collect_http.py`（并行HTTP直取）+ `m7_merge_to_db.py`（合并落盘 baseline_data.json）+ `m7tmp_gen_report5.py` + `html_report.py`（10项校验），具备真实多源采集（新浪/百川/铁合金在线/奇货可查 HTTP 直取；Mysteel/SMM 浏览器 DOM 补抓）。
> - **子系统常驻流水线**：`Q3-每日AI研报/main.py` + `core/*`。其 `core/collector.py` **不直接抓取订阅源**，而是消费合并脚本产出的 `config/baseline_data.json` 镜像（现货/指标为基线快照，带时效门槛与 STALE 标注）；快讯/龙虎榜有内置兜底并显式标注。
> - "多源实时采集"能力在技能流水线；子系统侧如实按"基线快照 + 实时期货盘口"表述，不得混称"已实现全源实时采集"。
> - 旧版顶层模块（collector/engine/renderer/run_report）已隔离至 `Q3-每日AI研报/legacy/`，勿用于生产调度。

---

## 一、工作流总览

```
① 期货数据采集（新浪日K，C层）
② 平台数据采集（现有行情平台 /api）
③ 订阅源页面采集（百川/SMM/Mysteel，浏览器登录态 + DOM 读取）
④ 数据落盘（m7tmp_data/ 统一暂存）
⑤ 指标计算与 SPOT CHECK（单源 R dict + 程序对账）
⑥ HTML 报告生成（m7tmp_gen_report5.py，ECharts + 内嵌数据）
⑦ 校验（html_report.py --validate-html，10 项静态检查）
⑧ 浏览器渲染验证（本地 http.server + 逐图检查）
⑨ 交付（outputs/ + 文件卡片）
```

执行时长：数据 10-15 分钟（订阅源页面逐页抓取为主），生成与校验 2 分钟。

---

## 二、数据采集清单（每日执行）

### ① 期货日K（新浪，免费，无需登录）

| 合约 | 用途 | 接口 |
|---|---|---|
| SI2611 / SF2611 | 主力深度监测 | `https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/InnerFuturesNewService.getDailyKLine?symbol={合约}` |
| AL2611 / PS2611 / CU2611 | 下游联动（铝合金/多晶硅/铜箔） | 同上 |

**坑与规则**（已踩过，勿重复）：
- 请求必须带 `Referer: https://finance.sina.com.cn/futures/`，否则返回 `(null)`
- `SI8888` 等主连指数不可用，主力合约须按**持仓量最大**识别（当前 SI2611 / SF2611）
- 返回 JSON 字段：`v`=成交量、`p`=持仓量、`s`=结算价、`c`=收盘价
- 主力会随时间换月，每次执行前核对持仓量

### ② 现有行情平台（免费，只读）

| 接口 | 内容 |
|---|---|
| `https://wljlp47f.qwenwork.host/api/overview` | 42 品类行情快照（含涨跌信号、MA、7/30日涨跌） |
| `/api/news` | 资讯库（project + company 两类，带原文 URL） |
| `/api/series?category={品类名}` | 价格序列（**中文品类名须 URL 编码**） |

用途：441# 现货、DMC 双口径之一、多晶硅基准价、有机硅全品种表、快讯链接。

### ③ 订阅源页面采集（浏览器自动化，需保持登录态）

| 源 | 页面路径 | 抓取内容 |
|---|---|---|
| **百川盈孚** | `baiinfo.com/guichanye/jinshugui` → 分规格新闻页 `news/11378/{id}/2o` | 金属硅 441#/421#/553#/3303# 分区域价格表 + 当日均价 + 日评 |
| | `baiinfo.com/youjiguichanye/youjiguizhongjianti` → `news/23856/{id}/7k` | DMC 五区域价格表 + 市场均价 + 日评 |
| | `baiinfo.com/tansuchanye/zhenzhuangjiao` | 针状焦熟焦/生焦均价 + 日评 |
| | `baiinfo.com/shiyou/shiyoujiao` | 石油焦市场均价 + 日评 |
| | `baiinfo.com/tansuchanye/shimodianji` | 石墨电极价格区间/均价 + 日评 |
| **上海有色 SMM** | `hq.smm.cn/copper` | 1#电解铜价格/升贴水 |
| | `hq.smm.cn/aluminum` | ADC12 铝合金全区域 + 进口 CIF |
| **我的钢铁 Mysteel** | `thj.mysteel.com/p/{日期}/硅铁价格汇总.html` | 硅铁 75#/72# 分产区价格与涨跌 |
| | `thj.mysteel.com/a/{id}/硅铁产区产量开工率.html` | 月度产能利用率/产量 |
| | `thj.mysteel.com/a/{id}/工业硅周度开工率.html` | 工业硅分省开工率（周频） |
| | `lantan.mysteel.com` | 兰炭价格指数 + 电石企业采购价快讯 |

**页面抓取规则**（用户定调，红线）：
- **只读页面 DOM**（`document.body.innerText` 定位表格段），**严禁碰接口鉴权瞎试**（百川接口用未知自定义 header，试错没有意义）
- 执行纪律：同一方法最多试 3 次，总尝试 ≤10 次，不行就换路
- Mysteel 频繁访问会触发网易易盾验证码（依次点击指定汉字），出现时需人工介入后继续
- SMM 锂电铜箔加工费为付费会员内容（当前账号不可见，报告如实标注）

### ④ 一次性静态资产

- 中国地图 GeoJSON：`geo.datav.aliyun.com/areas_v3/bound/100000_full.json`（已 slim 后存 `m7tmp_china_slim.json`，576KB，内嵌进 HTML）
- 汇率：`api.frankfurter.app/latest?from=USD&to=CNY`（ECB 口径，每日取一次）

---

## 三、数据落盘结构（m7tmp_data/）

```
m7tmp_data/
  m7tmp_{合约}.txt          # 新浪日K原始返回（SI/SF/AL/PS/CU 全合约）
  m7tmp_overview.json       # 平台 overview
  m7tmp_news.json           # 平台资讯
  m7tmp_ser_{品类}.json     # 平台价格序列（441#/基准价/DMC）
  m7tmp_subscribed.json     # ★ 三订阅源结构化数据（人工/AI 从页面整理）
  m7tmp_china_slim.json     # 地图 GeoJSON（静态，不用每天拉）
  m7tmp_gen_report5.py      # ★ 报告生成器（当前版本）
```

`m7tmp_subscribed.json` 结构：
```json
{
  "baiinfo_silicon": {"avg", "avg_chg", "comment", "spec": {"441#": {"区域": [低,高,均价]}}},
  "baiinfo_dmc": {"market_avg", "range", "regions": {"华东": [低,高,均价]}, "comment"},
  "smm": {"cu": {"avg","chg"}, "adc12": {"全国", "进口CIF美元"}},
  "mysteel": {"sifei": {"产区": {"宁夏75": 6100}, "产区涨跌"}, "sifei_op": {产能利用率等}, "lantan": {...}, "si_op": {分省开工率}},
  "upstream": {"zhenzhuangjiao", "shiyoujiao", "shimodianji"}
}
```

---

## 四、报告结构（V5 定稿：品种自上而下）

```
〇 数据健康度（付费墙/验证码/数据分歧声明）
一 每日市场总览（期货表 + 带链接快讯）
二 工业硅（D1 深度）
   2.1 期货价格与持仓（130日价+持仓图 / 期现基差图 / 月度均价图 / 仓单周度图）
   2.2 现货分规格分区域表（百川）+ 分区域均价地图
   2.3 供应：开工率地图（Mysteel 周度）+ 分省解读
   2.4 行业重点资讯（带原文链接）
   2.5 上游品种卡片（兰炭/针状焦/石油焦/石墨电极/电价政策 + 解读）
   2.6 下游品种卡片（多晶硅/DMC/ADC12/沪铝 + 联动归一化图）
   2.7 汇总分析（供需格局 + 操作建议）
三 硅铁（与工业硅同构）
四 有机硅（二部外贸视角：DMC五区域 + FOB折算速览；全品种默认收起）
五 深加工品种（石墨电极/活性炭/铜箔）
六 产销与套保决策建议（阈值规则表推导，均带失效条件）
```

**呈现规则**：
- 所有结论标注确定性三态【事实/推断/存疑】
- 每条数据带来源 + 日期 + 原文链接
- 缺数必须预留版面并写明"缺什么、从哪来、做什么用"，禁止静默跳过
- 下游联动图纵轴按数据范围 ±0.5 自适应（不强制 0 基线）
- 合约全景表、股票板块：不做（用户明确删除）
- 套保建议 = 窗口提示 + 触发条件数值 + 失效条件，不含建仓手数/止损指令

---

## 五、生成与校验流程（生成器 m7tmp_gen_report5.py）

1. **读入**全部 m7tmp_data 数据
2. **指标计算**：单源 R dict / 直接变量（基差、月环比、成交持仓比、外贸折算等）
3. **SPOT CHECK 打印**（写 HTML 前必过）：每个将写入的 KPI 都 print 一遍（如"基差=9430-8825=+605"），供事后 grep 对账
4. **HTML 拼接**：占位符 `.replace()`（含 JS/CSS 的模板禁用 f-string/.format）
5. **残留占位符检查**：`re.findall(r"__[A-Z0-9_]+__")` 必须为空
6. **静态校验**：`html_report.py --validate-html`（10 项：JSON/JS/DOM/f-string/空图表等）
7. **渲染验证**：本地 `python -m http.server` 起服务 → 浏览器打开 → JS 逐图检查（每张 chart/map 的 div 是否 rendered、折叠块状态）→ 关服务
8. **交付**：写入 outputs/ 并用文件卡片呈现

**数字单源铁律**：HTML、图表 JSON、快讯文案中同一指标必须可 grep 到同一处计算，禁止在模板不同位置重复计算或写死字面量。

**ECharts 规则**：CDN 只用 `registry.npmmirror.com`（国内可达）；地图用内嵌 GeoJSON + `echarts.registerMap('china', ...)`（npmmirror/bootcdn 均无现成 china.js）。

---

## 六、已知缺口与对应状态

| 缺口 | 性质 | 处理 |
|---|---|---|
| SMM 锂电铜箔加工费 | 付费会员墙 | 报告标注保留；如需开通联系 SMM |
| Mysteel 多晶硅详情 | 访问频繁触发验证码 | 平台数据替代；验证码出现时人工点击后可抓 |
| 硅石/钢屑/电极糊 | 百川对应栏目待确认路径 | 下期从百川硅产业频道补 |
| 活性炭 | 百川活性炭栏目当日无均价快讯 | 下期跟踪 |
| 权威出口 FOB 价 | 百川有聚硅氧烷海关月度数据 | 月频，下期接入 |
| 仓单日频 | 广期所官网日度披露 | 可爬，当前用周度序列 |

---

## 七、固化建议（下一步）

1. **定时任务**：每日 07:45 排程执行本工作流（千问办公 cron；与 M4 08:00 / M2 08:30 错峰）
2. **前置条件**：服务器浏览器保持三订阅源登录态；新浪/平台无需登录
3. **推送**：报告链接 + 摘要卡片推钉钉（dws，复用 Q2 推送通道，名单读配置 Base）
4. **生成器产品化**：m7tmp_data/ 的 tmp 前缀资产迁入 `M7-扩展能力/Q3-每日AI研报/report/` 纳入版本管理
