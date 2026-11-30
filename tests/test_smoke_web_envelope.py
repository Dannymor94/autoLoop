"""AL-501 offline acceptance tests (synthetic identities only)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from smoke_web_envelope import Rejected, reserve


class SmokeWebEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.command = dict(project_id="demo", task_id="SMOKE-WEB-001",
                            command_id="cmd-001", session_generation=1)
        self.seen = set()

    def claim(self, **changes):
        return reserve(dict(self.command, **changes), project_id="demo",
                       generation=1, seen=self.seen)

    def test_valid(self):
        self.assertEqual(self.claim(), "cmd-001")
        self.assertEqual(self.seen, {"cmd-001"})

    def test_duplicate(self):
        self.claim()
        with self.assertRaisesRegex(Rejected, "duplicate"):
            self.claim()

    def test_wrong_project(self):
        with self.assertRaisesRegex(Rejected, "wrong route"):
            self.claim(project_id="other")
        self.assertFalse(self.seen)

    def test_stale_generation(self):
        with self.assertRaisesRegex(Rejected, "wrong route"):
            self.claim(session_generation=2)
        self.assertFalse(self.seen)

    def test_invalid_identifiers(self):
        for value in ("", "a/b", "a b", None, "a" * 65):
            with self.subTest(value=value), self.assertRaises(Rejected):
                self.claim(command_id=value)
        self.assertFalse(self.seen)

    def test_invalid_generation(self):
        for value in (True, 0, "1", 1.0):
            with self.subTest(value=value), self.assertRaises(Rejected):
                self.claim(session_generation=value)

    def test_unexpected_fields(self):
        with self.assertRaises(Rejected):
            self.claim(extra="unexpected")
        self.assertFalse(self.seen)
