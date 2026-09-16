# -*- coding: utf-8 -*-
"""整改回归测试（review.md P0/P1/P2 关键门禁）。

仅覆盖无需网络/无需真实凭据的纯逻辑：
- P1-02/P1-03: core.security 转义与白名单
- P2-07/P2-08: 稳定哈希与数值校验
- P2-01/P2-05: main.validate_date_arg 日期与路径穿越拒绝
- P1-04: contracts.json 单一来源可加载且与内置缺省一致
- P1-05: dingtalk webhook 域名白名单
运行: python -m unittest tests.test_remediation -v （在 Q3-每日AI研报 目录下）
"""
import json
import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from core.security import esc, safe_url, clean_html, safe_json_js, to_float, stable_id  # noqa: E402
from core.dingtalk_service import _webhook_allowed, _mask_url  # noqa: E402
from core.engine import load_contracts, _DEFAULT_CONTRACTS  # noqa: E402
from main import validate_date_arg  # noqa: E402


class TestSecurity(unittest.TestCase):
    def test_esc_neutralizes_script_and_quotes(self):
        out = esc('<script>alert("x")</script>')
        self.assertNotIn('<script>', out)
        self.assertNotIn('"', out)

    def test_safe_url_blocks_dangerous_schemes(self):
        for bad in ('javascript:alert(1)', 'data:text/html,<b>', 'vbscript:x',
                    'file:///c:/windows', 'http://x.qhkch.com/a', None, ''):
            self.assertEqual(safe_url(bad), '#', bad)

    def test_safe_url_allows_whitelisted_https(self):
        u = 'https://x.qhkch.com/variety/position?variety=工业硅'
        self.assertEqual(safe_url(u), u)

    def test_safe_url_rejects_unknown_domain(self):
        self.assertEqual(safe_url('https://evil.example.com/x'), '#')

    def test_clean_html_strips_script_and_events(self):
        dirty = '<b onclick="x()">涨</b><script>evil()</script><a href="javascript:x()">a</a>'
        out = clean_html(dirty)
        self.assertNotIn('script', out.lower())
        self.assertNotIn('onclick', out.lower())
        self.assertNotIn('javascript:', out.lower())
        self.assertIn('涨', out)

    def test_clean_html_keeps_https_link_with_noopener(self):
        out = clean_html('<a href="https://finance.sina.com.cn/x">原文</a>')
        self.assertIn('rel="noopener noreferrer"', out)
        self.assertIn('https://finance.sina.com.cn/x', out)

    def test_safe_json_js_neutralizes_script_close(self):
        s = safe_json_js({'title': '</script><script>alert(1)</script>'})
        self.assertNotIn('</script>', s)
        self.assertNotIn('&', s)

    def test_safe_json_js_neutralizes_line_separators(self):
        s = safe_json_js('a b c')
        self.assertNotIn(' ', s)
        self.assertNotIn(' ', s)


class TestValidationHelpers(unittest.TestCase):
    def test_to_float_rejects_garbage(self):
        self.assertIsNone(to_float('bad'))
        self.assertIsNone(to_float(None))
        self.assertIsNone(to_float(float('nan')))
        self.assertIsNone(to_float(float('inf')))
        self.assertEqual(to_float('12.5'), 12.5)
        self.assertEqual(to_float('', default=0), 0)

    def test_stable_id_is_deterministic_across_calls(self):
        a = stable_id('https://x.com/a', '标题')
        b = stable_id('https://x.com/a', '标题')
        self.assertEqual(a, b)
        self.assertNotEqual(a, stable_id('https://x.com/b', '标题'))
        self.assertIsInstance(a, str)
        self.assertTrue(a.startswith('NEWS-'))
        self.assertEqual(len(a), 25)  # NEWS- + sha256 前 20 位

    def test_validate_date_arg_rejects_traversal_and_history(self):
        for bad in ('../../evil', '2020-01-01', '2026-9-7', '', None,
                    '9999-99-99', '2026-13-01'):
            with self.assertRaises(ValueError, msg=repr(bad)):
                validate_date_arg(bad)

    def test_validate_date_arg_accepts_today(self):
        from datetime import datetime
        today = datetime.now().strftime('%Y-%m-%d')
        self.assertEqual(validate_date_arg(today), today)


class TestContracts(unittest.TestCase):
    def test_contracts_json_is_single_source_and_matches_defaults(self):
        path = os.path.join(BASE_DIR, 'config', 'contracts.json')
        self.assertTrue(os.path.exists(path), 'config/contracts.json 必须存在（P1-04 单一来源）')
        with open(path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        self.assertEqual(cfg.get('contracts'), _DEFAULT_CONTRACTS,
                         'contracts.json 与 engine 内置缺省不一致，请同步')
        self.assertEqual(load_contracts(), _DEFAULT_CONTRACTS)


class TestDingtalkWhitelist(unittest.TestCase):
    def test_webhook_whitelist(self):
        self.assertTrue(_webhook_allowed('https://oapi.dingtalk.com/robot/send?access_token=x'))
        self.assertFalse(_webhook_allowed('http://oapi.dingtalk.com/robot/send'))  # 明文 http
        self.assertFalse(_webhook_allowed('https://evil.example.com/robot/send'))
        self.assertFalse(_webhook_allowed('https://oapi.dingtalk.com.evil.com/robot/send'))

    def test_mask_url_hides_sign(self):
        masked = _mask_url('https://oapi.dingtalk.com/robot/send?access_token=SECRET&sign=ABC')
        self.assertNotIn('SECRET', masked)
        self.assertNotIn('ABC', masked)


if __name__ == '__main__':
    unittest.main(verbosity=2)
