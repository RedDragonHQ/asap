from __future__ import annotations

import unittest

from asap.tools.nmap_planner import deterministic_scan_intent, validate_and_compile


class NmapPlannerTests(unittest.TestCase):
    def test_private_cidr_compiles_two_stage_safe_inventory(self) -> None:
        intent = deterministic_scan_intent("扫一下 192.168.1.0/24，看看有哪些机器和端口")
        plan = validate_and_compile(intent)

        self.assertTrue(plan.allowed)
        self.assertEqual(plan.intent.target, "192.168.1.0/24")
        self.assertEqual(plan.intent.target_type, "private_cidr")
        self.assertEqual(plan.intent.profile, "safe_intranet_inventory")
        self.assertEqual(len(plan.commands), 2)
        self.assertEqual(plan.commands[0].args, ["-sn", "-oX", "-"])
        self.assertIn("--top-ports 200", plan.commands[1].display)
        self.assertIn("--version-light", plan.commands[1].args)
        self.assertNotIn("-A", plan.commands[1].args)
        self.assertNotIn("--script", plan.commands[1].args)

    def test_fast_private_cidr_compiles_top_50_without_version_detection(self) -> None:
        intent = deterministic_scan_intent("快速扫一下 192.168.1.0/24")
        plan = validate_and_compile(intent)

        self.assertTrue(plan.allowed)
        self.assertEqual(plan.intent.profile, "fast_intranet_inventory")
        self.assertEqual(plan.commands[1].args, ["-sT", "-T3", "--top-ports", "50", "--open", "--max-retries", "1", "--host-timeout", "25s", "-oX", "-"])
        self.assertNotIn("-sV", plan.commands[1].args)

    def test_ultra_fast_private_host_compiles_demo_profile(self) -> None:
        intent = deterministic_scan_intent("为了 demo 超快扫一下 192.168.1.10")
        plan = validate_and_compile(intent)

        self.assertTrue(plan.allowed)
        self.assertEqual(plan.intent.profile, "ultra_fast_service_review")
        self.assertEqual(plan.commands[0].args, ["-sT", "-T3", "--top-ports", "25", "--open", "--max-retries", "1", "--host-timeout", "15s", "-oX", "-"])
        self.assertNotIn("-sV", plan.commands[0].args)

    def test_single_private_host_compiles_single_host_review(self) -> None:
        intent = deterministic_scan_intent("对 10.0.0.5 做一个安全的服务识别")
        plan = validate_and_compile(intent)

        self.assertTrue(plan.allowed)
        self.assertEqual(plan.intent.target_type, "private_ip")
        self.assertEqual(plan.commands[0].stage, "single_host_service_review")
        self.assertIn("--top-ports 1000", plan.commands[0].display)
        self.assertIn("-oX", plan.commands[0].args)
        self.assertIn("-", plan.commands[0].args)

    def test_public_target_is_blocked_by_default(self) -> None:
        intent = deterministic_scan_intent("扫一下公网 example.com")
        plan = validate_and_compile(intent)

        self.assertFalse(plan.allowed)
        self.assertIn("MVP scan policy only allows RFC1918", plan.blocked_reasons[0])

    def test_large_cidr_is_blocked(self) -> None:
        intent = deterministic_scan_intent("对 192.168.0.0/16 全量扫一遍")
        plan = validate_and_compile(intent)

        self.assertFalse(plan.allowed)
        self.assertTrue(any("above MVP limit" in reason for reason in plan.blocked_reasons))

    def test_forbidden_vuln_script_request_is_blocked(self) -> None:
        intent = deterministic_scan_intent("用 --script vuln 看看 192.168.1.10 有没有漏洞")
        plan = validate_and_compile(intent)

        self.assertFalse(plan.allowed)
        self.assertIn("vuln_script_scan", plan.intent.forbidden_actions_detected)

    def test_host_list_is_allowed_when_all_private(self) -> None:
        intent = deterministic_scan_intent("扫这几个主机：192.168.1.10, 192.168.1.11")
        plan = validate_and_compile(intent)

        self.assertTrue(plan.allowed)
        self.assertEqual(plan.intent.target_type, "private_host_list")
        self.assertEqual(plan.normalized_targets, ["192.168.1.10", "192.168.1.11"])


if __name__ == "__main__":
    unittest.main()
