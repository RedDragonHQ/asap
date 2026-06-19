from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from pathlib import Path

from dashboard.local_chat import LocalChatError, LocalChatStore


class LocalChatroomTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_llm_mode = os.environ.get("ASAP_LLM_MODE")
        self._old_tool_mode = os.environ.get("ASAP_TOOL_MODE")
        os.environ["ASAP_LLM_MODE"] = "mock"
        os.environ["ASAP_TOOL_MODE"] = "mock"

    def tearDown(self) -> None:
        if self._old_llm_mode is None:
            os.environ.pop("ASAP_LLM_MODE", None)
        else:
            os.environ["ASAP_LLM_MODE"] = self._old_llm_mode
        if self._old_tool_mode is None:
            os.environ.pop("ASAP_TOOL_MODE", None)
        else:
            os.environ["ASAP_TOOL_MODE"] = self._old_tool_mode

    def test_create_session_validates_loaded_roles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalChatStore(Path(tmp))
            session = store.create_session(title="Interview demo", roles=["leader", "evidence_collector"])

            self.assertTrue(session["id"].startswith("LC-"))
            self.assertEqual(session["roles"], ["leader", "evidence_collector"])
            self.assertTrue((Path(tmp) / f"{session['id']}.json").exists())

            with self.assertRaises(LocalChatError):
                store.create_session(roles=["not_a_role"])

    def test_local_chat_session_exports_case_console_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalChatStore(Path(tmp))
            session = store.create_session(
                title="Plan B smoke",
                roles=["leader", "evidence_collector", "review_decision"],
            )

            updated = asyncio.run(
                store.append_human_message(
                    session["id"],
                    "为了演示，超快扫一下 192.168.1.38，只看最常见端口，输出 EvidenceCards，不要做漏洞确认",
                )
            )
            snapshot = store.snapshot_from_session(updated)

            self.assertEqual(snapshot["mode"], "local_chatroom")
            self.assertEqual(snapshot["source"]["chat_id"], f"local:{session['id']}")
            self.assertEqual(snapshot["case"]["target"], "192.168.1.38")
            self.assertTrue(snapshot["cards"])
            self.assertTrue(snapshot["evidence"])
            self.assertTrue(snapshot["review"]["review_decisions"])
            self.assertGreaterEqual(len(updated["messages"]), 3)
            self.assertTrue(any("ASAP-CORE-EXECUTED" in message["content"] for message in updated["messages"]))

    def test_unloaded_role_pauses_route_instead_of_silent_simulation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalChatStore(Path(tmp))
            session = store.create_session(title="Partial route", roles=["leader", "evidence_collector"])

            updated = asyncio.run(store.append_human_message(session["id"], "review 192.168.1.38 safely"))

            system_messages = [m for m in updated["messages"] if m["sender_type"] == "System"]
            self.assertTrue(any("review_decision is not loaded" in m["content"] for m in system_messages))


if __name__ == "__main__":
    unittest.main()
