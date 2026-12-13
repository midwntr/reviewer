import json
import unittest
from collections import Counter
from pathlib import Path

from reviewer.cases import filter_split, load_cases

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "data" / "cases" / "cases.json"


class CaseDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = load_cases(CASES)

    def test_at_least_80_cases(self) -> None:
        self.assertGreaterEqual(len(self.cases), 80)

    def test_bug_and_clean_counts(self) -> None:
        labels = Counter(case.label for case in self.cases)
        self.assertEqual(labels["bug"], 50)
        self.assertEqual(labels["clean"], 30)

    def test_every_case_records_license_and_commit(self) -> None:
        for case in self.cases:
            self.assertEqual(case.repo_license, "MIT")
            self.assertRegex(case.base_commit, r"^[0-9a-f]{40}$")
            self.assertRegex(case.head_commit, r"^[0-9a-f]{40}$")
            self.assertNotEqual(case.base_commit, case.head_commit)

    def test_split_is_by_repository(self) -> None:
        splits: dict[str, set[str]] = {}
        for case in self.cases:
            splits.setdefault(case.repo, set()).add(case.split)
        for repo, values in splits.items():
            self.assertEqual(len(values), 1, f"{repo} spans multiple splits")
        self.assertEqual(len({case.split for case in self.cases}), 2)

    def test_filter_split(self) -> None:
        test_cases = filter_split(self.cases, "test")
        self.assertTrue(test_cases)
        self.assertTrue(all(case.split == "test" for case in test_cases))
        self.assertEqual(len(filter_split(self.cases, "all")), len(self.cases))

    def test_diff_is_present_and_parsable(self) -> None:
        from reviewer.diff import parse_diff

        for case in self.cases:
            changes = parse_diff(case.diff)
            self.assertTrue(changes, case.id)
            self.assertNotIn("__pycache__", case.diff, case.id)

    def test_cases_json_is_valid(self) -> None:
        raw = json.loads(CASES.read_text(encoding="utf-8"))
        self.assertEqual(len(raw), len(self.cases))


if __name__ == "__main__":
    unittest.main()
