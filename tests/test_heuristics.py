import unittest

from reviewer.diff import parse_diff
from reviewer.heuristics import suspicion_findings


def findings(diff: str):
    return suspicion_findings(parse_diff(diff))


def one_change(removed: str, added: str) -> str:
    return (
        "diff --git a/m.py b/m.py\n"
        "--- a/m.py\n"
        "+++ b/m.py\n"
        "@@ -1,3 +1,3 @@\n"
        " def f(x):\n"
        f"-    {removed}\n"
        f"+    {added}\n"
        "     return x\n"
    )


class HeuristicTests(unittest.TestCase):
    def test_boundary_flip(self) -> None:
        result = findings(one_change("return x > 0", "return x >= 0"))
        self.assertEqual([finding.rule for finding in result], ["boundary"])

    def test_boolean_flip(self) -> None:
        result = findings(one_change("if a and b:", "if a or b:"))
        self.assertEqual([finding.rule for finding in result], ["boolean"])

    def test_arithmetic_flip(self) -> None:
        result = findings(one_change("return a + b", "return a - b"))
        self.assertEqual([finding.rule for finding in result], ["arithmetic"])

    def test_index_flip(self) -> None:
        result = findings(one_change("return items[0]", "return items[1]"))
        self.assertEqual([finding.rule for finding in result], ["index"])

    def test_swallowed_exception(self) -> None:
        diff = (
            "diff --git a/m.py b/m.py\n"
            "--- a/m.py\n"
            "+++ b/m.py\n"
            "@@ -1,4 +1,4 @@\n"
            " try:\n"
            "     risky()\n"
            "-except ValueError:\n"
            "-    raise\n"
            "+except ValueError:\n"
            "+    pass\n"
        )
        result = findings(diff)
        self.assertTrue(any(finding.rule == "exception" for finding in result))

    def test_removed_none_guard(self) -> None:
        result = findings(one_change("if item is None:", "if False:"))
        self.assertEqual([finding.rule for finding in result], ["guard"])

    def test_clean_refactor_reports_nothing(self) -> None:
        result = findings(one_change("return a + b", "total = a + b"))
        self.assertEqual(result, [])

    def test_line_number_comes_from_new_file(self) -> None:
        result = findings(one_change("return x > 0", "return x >= 0"))
        self.assertEqual(result[0].line, 2)


if __name__ == "__main__":
    unittest.main()
