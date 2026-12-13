import unittest

from reviewer.cases import Case
from reviewer.evaluate import CaseRun, score, stable_report
from reviewer.models import Finding, Severity


def make_case(case_id: str, label: str) -> Case:
    return Case(
        id=case_id,
        repo="demo",
        repo_license="MIT",
        base_commit="a",
        head_commit="b",
        split="test",
        label=label,
        bug_type="boundary" if label == "bug" else "refactor",
        diff="",
        changed_files=("a.py",),
        expected_file="a.py",
        expected_start=10,
        expected_end=20,
        test_command="python3 -m unittest",
        fixture="demo",
    )


class EvaluateTests(unittest.TestCase):
    def test_score_recall_precision_and_false_comments(self) -> None:
        cases = [
            make_case("bug-1", "bug"),
            make_case("bug-2", "bug"),
            make_case("clean-1", "clean"),
            make_case("clean-2", "clean"),
        ]
        runs = [
            CaseRun("bug-1", "v", findings=[Finding("a.py", 15, Severity.HIGH, "hit")]),
            CaseRun("bug-2", "v"),
            CaseRun("clean-1", "v", findings=[Finding("a.py", 5, Severity.LOW, "noise")]),
            CaseRun("clean-2", "v"),
        ]
        report = score(cases, runs)
        self.assertEqual(report["recall"], 0.5)
        self.assertEqual(report["precision"], 0.5)
        self.assertEqual(report["false_comments_per_clean"], 0.5)
        self.assertEqual(report["false_positives"], 1)
        self.assertEqual(report["true_positives"], 1)
        self.assertEqual(report["recall_by_type"], {"boundary": 0.5})

    def test_finding_outside_function_does_not_match(self) -> None:
        cases = [make_case("bug-1", "bug")]
        runs = [CaseRun("bug-1", "v", findings=[Finding("a.py", 99, Severity.HIGH, "elsewhere")])]
        self.assertEqual(score(cases, runs)["recall"], 0.0)

    def test_error_case_is_counted(self) -> None:
        cases = [make_case("bug-1", "bug")]
        runs = [CaseRun("bug-1", "v", error="boom")]
        report = score(cases, runs)
        self.assertEqual(report["errors"], 1)

    def test_stable_report_drops_duration(self) -> None:
        report = {"recall": 1.0, "duration_s": 3.2}
        self.assertEqual(stable_report(report), {"recall": 1.0})


if __name__ == "__main__":
    unittest.main()
