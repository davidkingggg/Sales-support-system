# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')
from ports import get_port

def test_integration():
    port = get_port('llm')
    print(f"Testing port: {port.name} (mode: {port.mode}, model: {port.model})")
    
    # 1. Health check
    hc = port.health_check()
    print(f"Health check: success={hc.success}, latency={hc.latency_ms:.2f}ms")
    assert hc.success, f"Health check failed: {hc.error}"
    
    # 2. Extract tasks
    sample = "孙金云：宝泰、宏柏发货跟进，跟进物流发货计划。程奋芳：关联方开票，催款函进度跟进。"
    res = port.extract_tasks_from_memo(sample)
    print(f"Extracted {len(res)} tasks:")
    for it in res:
        print(f"  - [{it.get('node_id')}] {it.get('owner')} -> {it.get('customer')}: {it.get('task')} (优先级: {it.get('urgency')})")

if __name__ == "__main__":
    test_integration()
