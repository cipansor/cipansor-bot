"""Target resolution: the event payload path and the KV claim path."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runner"))

spec = importlib.util.spec_from_file_location("runner_main", ROOT / "runner" / "main.py")
main = importlib.util.module_from_spec(spec)
spec.loader.exec_module(main)

import dispatch_target  # noqa: E402


class EventNumberTest(unittest.TestCase):
    def test_nested_payload(self) -> None:
        payload = {"automation_id": "x", "payload": {"issue": {"number": 927}}}
        self.assertEqual(main._event_number(payload, "issue"), 927)

    def test_flat_payload(self) -> None:
        self.assertEqual(main._event_number({"issue": {"number": 7}}, "issue"), 7)

    def test_other_key_is_ignored(self) -> None:
        self.assertIsNone(main._event_number({"pull_request": {"number": 12}}, "issue"))

    def test_missing_number(self) -> None:
        self.assertIsNone(main._event_number({"issue": {"title": "t"}}, "issue"))

    def test_depth_is_bounded(self) -> None:
        node: dict = {"issue": {"number": 5}}
        for _ in range(10):
            node = {"wrapped": node}
        self.assertIsNone(main._event_number(node, "issue"))


class EventTargetBlockTest(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("AUTOMATION_EVENT_PAYLOAD", None)

    def test_triage_uses_issue_number(self) -> None:
        os.environ["AUTOMATION_EVENT_PAYLOAD"] = json.dumps({"issue": {"number": 1247}})
        block = main.event_target_block("triase")
        self.assertIn("## Event Payload", block)
        self.assertIn("1247", block)

    def test_gate_uses_pull_request_number(self) -> None:
        os.environ["AUTOMATION_EVENT_PAYLOAD"] = json.dumps({"pull_request": {"number": 12}})
        block = main.event_target_block("gerbang")
        self.assertIn("pull request nomor **12**", block)

    def test_absent_payload_yields_nothing(self) -> None:
        self.assertEqual(main.event_target_block("triase"), "")

    def test_broken_json_is_ignored(self) -> None:
        os.environ["AUTOMATION_EVENT_PAYLOAD"] = "bukan json"
        self.assertEqual(main.event_target_block("triase"), "")

    def test_large_payload_is_truncated(self) -> None:
        os.environ["AUTOMATION_EVENT_PAYLOAD"] = json.dumps(
            {"issue": {"number": 3, "body": "x" * 30000}}
        )
        block = main.event_target_block("triase")
        self.assertIn("(dipotong)", block)
        self.assertLess(len(block), 21000)


class ClaimPathTest(unittest.TestCase):
    def test_event_run_skips_the_kv_claim(self) -> None:
        self.assertIsNone(
            dispatch_target.claim_dispatch_target(
                event_payload={"event": {"issue": {"number": 1247}}}
            )
        )

    def test_payload_less_run_without_mapping_fails_closed(self) -> None:
        original = dispatch_target._read_key
        dispatch_target._read_key = lambda *a, **k: None
        os.environ["OPENHANDS_API_KEY"] = "x"
        try:
            with self.assertRaises(dispatch_target.TargetClaimError):
                dispatch_target.claim_dispatch_target(
                    event_payload={}, run_id="00000000-0000-4000-8000-000000000000"
                )
        finally:
            dispatch_target._read_key = original


if __name__ == "__main__":
    unittest.main()
