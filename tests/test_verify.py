import tempfile
import unittest
from pathlib import Path

from reviewer.models import Finding, Severity
from reviewer.sandbox import LocalSandbox
from reviewer.verify import confirmed_findings, test_command, verify_findings

MODULE = "def positive(x):\n    return x > 0\n"
PASSING_TEST = (
    "import unittest\n"
    "from mod import positive\n"
    "\n"
    "class T(unittest.TestCase):\n"
    "    def test_positive(self):\n"
    "        self.assertTrue(positive(1))\n"
    "        self.assertFalse(positive(-1))\n"
)
FAILING_TEST = PASSING_TEST + "        self.assertFalse(positive(1))\n"


class VerifyTests(unittest.TestCase):
    def _repo(self, root: Path, test_source: str) -> Path:
        (root / "mod.py").write_text(MODULE, encoding="utf-8")
        (root / "tests").mkdir()
        (root / "tests" / "test_mod.py").write_text(test_source, encoding="utf-8")
        return root

    def test_command_targets_test_file(self) -> None:
        self.assertEqual(
            test_command("tests/test_mod.py"),
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_mod.py"],
        )

    def test_passing_tests_reject_finding(self) -> None:
        finding = Finding("mod.py", 2, Severity.MEDIUM, "comparison changed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(Path(tmp), PASSING_TEST)
            result = verify_findings([finding], repo, lambda _file: ("tests/test_mod.py",), LocalSandbox())
        self.assertEqual(result[0].status, "rejected")
        self.assertEqual(confirmed_findings(result), [])

    def test_failing_tests_confirm_finding(self) -> None:
        finding = Finding("mod.py", 2, Severity.MEDIUM, "comparison changed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(Path(tmp), FAILING_TEST)
            result = verify_findings([finding], repo, lambda _file: ("tests/test_mod.py",), LocalSandbox())
        self.assertEqual(result[0].status, "confirmed")
        self.assertEqual(len(confirmed_findings(result)), 1)
        self.assertTrue(confirmed_findings(result)[0].verified)

    def test_no_related_tests_is_unverified(self) -> None:
        finding = Finding("mod.py", 2, Severity.MEDIUM, "comparison changed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(Path(tmp), PASSING_TEST)
            result = verify_findings([finding], repo, lambda _file: (), LocalSandbox())
        self.assertEqual(result[0].status, "unverified")

    def test_related_tests_are_cached_per_file(self) -> None:
        findings = [
            Finding("mod.py", 1, Severity.LOW, "a"),
            Finding("mod.py", 2, Severity.LOW, "b"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(Path(tmp), PASSING_TEST)
            result = verify_findings(findings, repo, lambda _file: ("tests/test_mod.py",), LocalSandbox())
        self.assertTrue(all(item.status == "rejected" for item in result))
        self.assertEqual(sum(len(item.tests_run) for item in result), 2)


if __name__ == "__main__":
    unittest.main()
