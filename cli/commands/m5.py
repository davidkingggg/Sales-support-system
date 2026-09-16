# -*- coding: utf-8 -*-
"""
cli/commands/m5.py — M5 培训中心（五册行业知识与结业考核）子命令
基于《五册培训要点》与《培训中心升级设计》：
1. syllabus: 五册学习地图核心知识点一览
2. quiz:     从资料考题与真实客诉中抽题测评，--random N 随机抽题（可 --book 限册）
3. audit:    四项任务制结业标准按人达标审计（--name 学员姓名）
"""
import random
import sys
from typing import List, Dict, Any
from cli.ui import print_header, print_table, print_json, print_success, print_warning, print_info, c, Colors

# 五册模块大纲元数据
SYLLABUS_DATA = [
    {
        "book_id": "01",
        "title": "工业硅行业（初级主修）",
        "core_topic": "定价与贸易机制",
        "key_points": [
            "牌号以 Fe/Al/Ca 杂质上限命名（553#/441#/421#/3303#）",
            "通氧精炼脱 Al/Ca 不脱 Fe；有机硅必用通氧421#，铝合金多用非通氧553#",
            "单耗：硅石 2.7-3.0t，电 11000-13000kWh（电力占成本 30-45%）",
            "广期所 SI 期货 5 吨/手，基准品 Si4210",
            "含税到厂报价六要素：牌号、交付地、含税、有效期、数量、付款条件"
        ]
    },
    {
        "book_id": "02",
        "title": "多晶硅行业（中级主修）",
        "core_topic": "光伏晶硅采购逻辑",
        "key_points": [
            "太阳能级 6N-8N，电子级 9N-11N；硼分凝系数 0.80 拉晶去不掉 → 源头严控硼(B)",
            "西门子法还原 1050-1100℃；工业硅毛投单耗 1.04-1.08 t/t",
            "硅粉目数 60-150 目，D50=140±15μm，游离铁 ≤20ppm",
            "头部集中度 CR5 达 75%，技术协议认证周期 3-6 个月"
        ]
    },
    {
        "book_id": "03",
        "title": "有机硅行业（初级主修）",
        "core_topic": "单体与DMC采购特征",
        "key_points": [
            "仅单体合成端消耗工业硅；折百口径：单体产能 ×0.50 = 折百 DMC",
            "吨折百 DMC 耗工业硅 0.48-0.54t；工业硅占 DMC 成本 40-48%",
            "杂质红线：Ca≤0.05%、Ti≤200ppm、P 30-50ppm、游离Fe≤30ppm",
            "硅粉 D50 45-75μm，细粉率 ≤15%，充氮防爆运输"
        ]
    },
    {
        "book_id": "04",
        "title": "铝合金行业（初级主修）",
        "core_topic": "铸造与轻量化采购逻辑",
        "key_points": [
            "三大应用：压铸合金(A380/ADC12)、变形铝合金、光伏边框支架",
            "主要添加 553#/441#，铝合金中硅含量一般为 7%-12%",
            "核心客诉风险：杂质超标导致熔化不充分或压铸气孔裂纹"
        ]
    },
    {
        "book_id": "05",
        "title": "跨行业通用与保密合规",
        "core_topic": "P0-P3 保密分级与贸易政策",
        "key_points": [
            "P3 级数据（成本公式/底线价格/授信明细）严禁外发、严禁进入大模型上下文",
            "外发五审五留痕；禁止向竞品同业泄露未公开敏感信息",
            "欧盟 CBAM 碳关税边界与零碳宣传合规禁语"
        ]
    }
]

# 精选题库（对齐要点文档考题与真实客诉）
QUIZ_BANK = [
    {
        "id": 1,
        "book": "01",
        "question": "在工业硅包外吹氧精炼过程中，主要脱除的特征杂质是哪一组？",
        "options": ["A. 铁(Fe)和钛(Ti)", "B. 铝(Al)和钙(Ca)", "C. 碳(C)和磷(P)", "D. 硼(B)和氯(Cl)"],
        "answer": "B",
        "explanation": "吹氧精炼可氧化脱除易氧化的 Al 和 Ca，但无法脱除标准电极电位较近的 Fe。有机硅专用 421# 即依赖通氧脱铝脱钙。"
    },
    {
        "id": 2,
        "book": "02",
        "question": "改良西门子法多晶硅生产中，吨多晶硅对工业硅的常规毛投料单耗范围是？",
        "options": ["A. 0.85-0.95 t/t", "B. 1.04-1.08 t/t", "C. 1.25-1.35 t/t", "D. 1.50-1.60 t/t"],
        "answer": "B",
        "explanation": "西门子法工业硅毛投单耗通常为 1.04-1.08 t/t，行业先进水平可达 ≤1.045 t/t。"
    },
    {
        "id": 3,
        "book": "03",
        "question": "有机硅产业链中，工业硅是在哪一个核心工艺环节被投料消耗的？",
        "options": ["A. DMC水解裂解", "B. 氯甲烷与硅粉单体直接合成", "C. 硅橡胶硫化混炼", "D. 硅油后处理深加工"],
        "answer": "B",
        "explanation": "全产业链仅在单体合成（Rochow反应：硅粉与氯甲烷生成二甲基二氯硅烷）阶段消耗工业硅，下游深加工不耗硅原料。"
    },
    {
        "id": 4,
        "book": "05",
        "question": "根据公司《保密管理规范》，关于 P3 级敏感数据（如底线价格、成本核算公式）的处理原则，以下正确的是？",
        "options": ["A. 只要客户签署保密协议，业务员即可邮件发送", "B. 可以作为背景资料输入给任何 AI 大模型让其润色", "C. 严禁外发、严禁进入任何大模型上下文，仅限字段级授权", "D. 在公司内部群聊中可随意转发"],
        "answer": "C",
        "explanation": "P3 为公司极密级商业机密，系统硬性规定不进大模型上下文、不进静态文档，严防泄密风险。"
    },
    {
        "id": 5,
        "book": "01",
        "question": "判断：421# 工业硅的 Si 含量下限为 99.3%。",
        "options": ["A. 正确", "B. 错误"],
        "answer": "A",
        "explanation": "牌号以杂质上限命名：553# Si≥98.7%、441# ≥99.1%、421# ≥99.3%、3303# ≥99.37%（GB/T 2881，以合同与技术协议为准）。"
    },
    {
        "id": 6,
        "book": "01",
        "question": "广期所工业硅期货 SI 主力合约每手交易单位是？",
        "options": ["A. 3 吨/手", "B. 5 吨/手", "C. 10 吨/手", "D. 15 吨/手"],
        "answer": "B",
        "explanation": "SI 合约 5 吨/手；基准品 Si4210 附加限 P≤0.008%/B≤0.005%/C≤0.04%。"
    },
    {
        "id": 7,
        "book": "01",
        "question": "行业常说的西南产能\"丰开枯停\"指的是？",
        "options": ["A. 水电丰枯季节带来的开工率季节性波动", "B. 硅石矿山丰歉矿交替", "C. 铁路运输旺季淡季", "D. 下游采购的春秋两季旺季"],
        "answer": "A",
        "explanation": "电力占成本 30-45%：西南（云川）丰水期开工 70-90%、枯水期仅 20-30%，直接影响供给节奏与报价。"
    },
    {
        "id": 8,
        "book": "02",
        "question": "多晶硅生产为什么必须在工业硅源头严控硼含量？",
        "options": ["A. 硼会使还原炉内壁结垢", "B. 硼分凝系数约 0.80，拉晶环节去不掉", "C. 硼会与氯甲烷反应消耗单体", "D. 硼导致多晶硅机械强度下降"],
        "answer": "B",
        "explanation": "分凝系数接近 1 的杂质无法靠拉晶有效去除，只能源头控制：工业硅要求 B≤25、P≤40、Ti≤40ppm。"
    },
    {
        "id": 9,
        "book": "02",
        "question": "多晶硅用硅粉的游离铁含量内控上限通常为？",
        "options": ["A. ≤5ppm", "B. ≤20ppm", "C. ≤50ppm", "D. ≤100ppm"],
        "answer": "B",
        "explanation": "硅粉 60-150 目、D50=140±15μm、超细 ≤4%、游离铁 ≤20ppm（多晶硅）；有机硅单体端为 ≤30ppm，注意区分。"
    },
    {
        "id": 10,
        "book": "03",
        "question": "吨折百 DMC 的工业硅净耗范围是？",
        "options": ["A. 0.23-0.25t", "B. 0.48-0.54t", "C. 1.04-1.08t", "D. 2.7-3.0t"],
        "answer": "B",
        "explanation": "吨 MCS 耗硅 0.23-0.25t；折百 DMC 需再经水解/裂解，吨折百 DMC 净耗 0.48-0.54t。A 是吨 MCS 单耗，属于高频混淆点。"
    },
    {
        "id": 11,
        "book": "03",
        "question": "判断：国标 421# 工业硅适配所有有机硅单体厂的流化床，可以直接口头承诺客户。",
        "options": ["A. 正确", "B. 错误"],
        "answer": "B",
        "explanation": "红线：不同厂流化床工艺与内控限值差异大，禁口头承诺\"国标 421# 一定能用\"，须出技术确认函。"
    },
    {
        "id": 12,
        "book": "04",
        "question": "铝合金高端铸件出现\"龟甲皮\"表面缺陷，主要与哪种杂质超标有关？",
        "options": ["A. Ca > 30ppm", "B. Fe 偏高", "C. Si 偏高", "D. Mg 偏高"],
        "answer": "A",
        "explanation": "Ca>30ppm 致龟甲皮并毒化 Sr 变质剂，高端件须用低钙硅（Ca≤0.02%），这是 3303#/441# 的替代价值点。"
    },
    {
        "id": 13,
        "book": "04",
        "question": "关于原生铝与再生铝的吨铝耗硅量，正确的是？",
        "options": ["A. 原生 70-115kg，高于再生 25-60kg", "B. 再生高于原生", "C. 两者相同", "D. 与铝种无关，只看合金牌号"],
        "answer": "A",
        "explanation": "废铝自带硅，再生铝按废铝配比差额测算补硅量；严禁\"产量×固定比例\"估需求——这是铝客户建档的基本功。"
    },
    {
        "id": 14,
        "book": "05",
        "question": "客户口头透露某多晶硅厂\"拟扩产一倍\"，无任何书面佐证，按证据分级应记为？",
        "options": ["A. A 级（合同佐证）", "B. B 级（排产佐证）", "C. C 级（估算参考）", "D. D 级（传闻禁入表）"],
        "answer": "D",
        "explanation": "证据分级 A-D：D 级传闻仅作线索，严禁录入供需/预测表——防双算四铁律之一。"
    },
    {
        "id": 15,
        "book": "05",
        "question": "判断：工业硅（CN 28046900）属于欧盟 CBAM 正式期直接征税范围。",
        "options": ["A. 正确", "B. 错误"],
        "answer": "B",
        "explanation": "CBAM 2026-01-01 正式期：工业硅未纳入，铝（76 章）纳入；判定必须按 8 位 CN 码核验，禁绝对化承诺\"免碳税\"。"
    },
    {
        "id": 16,
        "book": "05",
        "question": "某客户单体产能 100 万吨，按折百口径其 DMC 折百产能约为？",
        "options": ["A. 100 万吨", "B. 50 万吨", "C. 25 万吨", "D. 200 万吨"],
        "answer": "B",
        "explanation": "折百口径：单体产能 ×0.50 = 折百 DMC。把 100 万吨单体当 100 万吨 DMC 是最典型的口径双算错误。"
    }
]

# 学员结业审计档案（演示数据 · 四项任务制硬指标逐项达标状态）
AUDIT_ITEMS = [
    {"task": "能准确解释三大下游需求占比口径", "standard": "多晶硅57% / 有机硅25% / 铝合金17%"},
    {"task": "能完成供需单耗推导与换算", "standard": "多晶硅1.04-1.08t、DMC折百0.48-0.54t"},
    {"task": "能判定国际贸易政策与CBAM范围", "standard": "准确识别电解铝碳关税范围，严禁绝对化零碳承诺"},
    {"task": "能严格识别并遵守P3保密红线", "standard": "底线价格/成本公式绝不外发、不进AI上下文"}
]

STUDENT_RECORDS = {
    "陈晓芒": {"stage": "新人 · 入职第 2 月", "last_quiz": "09-10 月度小考 82 分", "passed": [True, True, False, True]},
    "林岳杉": {"stage": "新人 · 入职第 4 月", "last_quiz": "09-10 月度小考 91 分", "passed": [True, True, True, True]},
    "苏晚晴": {"stage": "老业务员 · 季度复认证", "last_quiz": "Q3 抽考 76 分（CBAM 边界失分）", "passed": [True, True, False, True]},
    "赵启元": {"stage": "新人 · 入职第 1 月", "last_quiz": "09-10 月度小考 58 分", "passed": [False, True, False, True]},
}

def handle_m5_command(args):
    action = getattr(args, "m5_action", "syllabus")

    if action == "syllabus":
        book_filter = getattr(args, "book", None)
        books = SYLLABUS_DATA
        if book_filter:
            books = [b for b in books if b["book_id"] == str(book_filter).zfill(2)]

        if getattr(args, "json", False):
            print_json(books)
            return

        print_header("培训中心 · 行业五册学习大纲", "岗位场景 × 入职阶段知识地图")
        for b in books:
            b_id = b["book_id"]
            b_title = b["title"]
            b_topic = b["core_topic"]
            header_str = c(f"【第 {b_id} 册】 {b_title}", Colors.BOLD + Colors.CYAN)
            print(f"  {header_str} (核心: {b_topic})")
            for idx, pt in enumerate(b["key_points"], 1):
                print(f"    {idx}. {pt}")
            print()
        print_info("提示: 运行 'python sales_cli.py m5 quiz --random 5' 随机抽题测评，或 'python sales_cli.py m5 audit --name <学员>' 验证结业标准。")

    elif action == "quiz":
        book_filter = getattr(args, "book", None)
        questions = QUIZ_BANK
        if book_filter:
            questions = [q for q in questions if q["book"] == str(book_filter).zfill(2)]

        random_n = getattr(args, "random", None)
        picked = questions
        is_random = random_n is not None
        if is_random:
            if random_n <= 0:
                print_warning(f"--random 需为正整数题量，收到 {random_n}。")
                return
            if not questions:
                print_warning(f"第 {book_filter} 册当前无可用考题。")
                return
            if random_n > len(questions):
                print_info(f"题库可用 {len(questions)} 题，少于要求的 {random_n} 题，已全量抽取。")
            else:
                picked = random.sample(questions, random_n)

        if getattr(args, "json", False):
            print_json({"quiz_count": len(picked), "random": is_random, "questions": picked})
            return

        scope = "随机抽题" if is_random else "全量试卷"
        print_header("培训中心 · 业务考核题库随堂测验卷", f"{scope} {len(picked)} 题 · 覆盖实战与保密红线考核")
        for q in picked:
            q_book = q["book"]
            q_id = q["id"]
            q_tag = c(f"[第 {q_book} 册 · 考题 {q_id}]", Colors.BOLD)
            print(f"  {q_tag} {q['question']}")
            for opt in q["options"]:
                print(f"     {opt}")
            print(f"     {c('▶ 正确答案:', Colors.GREEN)} {q['answer']} | {c('解析:', Colors.DIM)} {q['explanation']}\n")

    elif action == "audit":
        student_name = getattr(args, "name", None) or getattr(args, "student", None)

        if not student_name:
            if getattr(args, "json", False):
                print_json({"hint": "请用 --name 指定学员", "students": list(STUDENT_RECORDS.keys())})
                return
            print_header("培训中心 · 结业标准审计（未指定学员）", "以下为在册学员四项硬指标达标概览")
            rows = []
            for n, r in STUDENT_RECORDS.items():
                pn = sum(r["passed"])
                st = c(f"{pn}/4 达标", Colors.GREEN if pn == 4 else Colors.YELLOW)
                rows.append([n, r["stage"], st, r["last_quiz"]])
            print_table(["学员", "阶段", "硬指标", "最近考核"], rows)
            print_info("提示: 运行 'python sales_cli.py m5 audit --name <学员姓名>' 输出单人审计报告。")
            return

        rec = STUDENT_RECORDS.get(student_name)
        if rec is None:
            print_warning(f"学员 [{student_name}] 不在培训档案中，无法审计。在册学员：{'、'.join(STUDENT_RECORDS)}")
            sys.exit(1)

        passed_flags = rec["passed"]
        items = [dict(it, passed=ok) for it, ok in zip(AUDIT_ITEMS, passed_flags)]
        passed_n = sum(passed_flags)
        verdict = "合格" if passed_n == len(AUDIT_ITEMS) else "不合格"

        if getattr(args, "json", False):
            print_json({"student": student_name, "stage": rec["stage"], "last_quiz": rec["last_quiz"],
                        "audit_result": verdict, "passed_items": f"{passed_n}/{len(AUDIT_ITEMS)}", "items": items})
            return

        print_header("培训中心 · 任务制结业标准审计报告", f"考核学员: {student_name} | {rec['stage']} | 最近考核: {rec['last_quiz']} | 机制: 不以读完衡量，以实操任务为准")
        headers = ["结业任务项", "考察能力基准", "达标状态"]
        rows = []
        for it in items:
            st_color = Colors.GREEN if it["passed"] else Colors.RED
            st_text = "✔ 达标合格" if it["passed"] else "✖ 待重修"
            rows.append([it["task"], it["standard"], c(st_text, st_color)])
        print_table(headers, rows)
        if verdict == "合格":
            print_success(f"学员 [{student_name}] 四项实战考核任务全部通关，准予结业！培训记录已归档进培训档案。")
        else:
            weak = "；".join(it["task"] for it in items if not it["passed"])
            print_warning(f"学员 [{student_name}] 达标 {passed_n}/4 项，未达标项需补学重测：{weak}。补学任务与到期提醒经提醒引擎推送钉钉（演示）。")
