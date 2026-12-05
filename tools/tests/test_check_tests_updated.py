import unittest

from tools.check_tests_updated import evaluate


class EvaluateTest(unittest.TestCase):
    def test_source_without_tests_fails(self):
        self.assertTrue(evaluate([("M", "backend/src/energytwin/physics/pv.py")], ""))

    def test_source_with_tests_passes(self):
        changes = [("M", "frontend/src/scene/geometry.ts"), ("M", "frontend/tests/scene/scene.test.ts")]
        self.assertEqual(evaluate(changes, ""), [])

    def test_docs_only_passes(self):
        self.assertEqual(evaluate([("M", "docs/development.md")], ""), [])

    def test_test_deletion_needs_source_deletion(self):
        self.assertTrue(evaluate([("D", "backend/tests/unit/test_ml.py")], ""))
        self.assertEqual(evaluate([("D", "backend/tests/unit/test_ml.py"),
                                   ("D", "backend/src/energytwin/ml/stub.py")], ""), [])

    def test_bypass_with_reason(self):
        self.assertEqual(evaluate([("M", "backend/src/x.py")], "fix\n\nTests-not-needed: comment only\n"), [])
        self.assertTrue(evaluate([("M", "backend/src/x.py")], "Tests-not-needed:\nnext line"))


if __name__ == "__main__":
    unittest.main()
