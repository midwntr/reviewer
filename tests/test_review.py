import unittest

from reviewer.context import Context
from reviewer.diff import parse_diff
from reviewer.llm import MockLLM
from reviewer.models import ChangedFunction
from reviewer.review import Reviewer, build_prompt

DIFF = """diff --git a/m.py b/m.py
--- a/m.py
+++ b/m.py
@@ -1,2 +1,2 @@
 def f(x):
-    return x > 0
+    return x >= 0
"""


class ReviewTests(unittest.TestCase):
    def test_prompt_contains_diff_markers(self) -> None:
        prompt = build_prompt(parse_diff(DIFF))
        self.assertIn("<<<DIFF>>>", prompt)
        self.assertIn("return x >= 0", prompt)

    def test_prompt_includes_context_sections(self) -> None:
        context = Context(
            changed_functions=(ChangedFunction("m.py", "f", "f", 1, 2),),
            callers=(("f", ("main.py",)),),
            related_tests=(("m.py", ("tests/test_m.py",)),),
        )
        prompt = build_prompt(parse_diff(DIFF), context)
        self.assertIn("CHANGED FUNCTIONS", prompt)
        self.assertIn("main.py", prompt)
        self.assertIn("tests/test_m.py", prompt)

    def test_reviewer_tracks_prompt_metrics(self) -> None:
        reviewer = Reviewer(MockLLM())
        findings = reviewer.propose(parse_diff(DIFF))
        self.assertEqual(len(findings), 1)
        self.assertEqual(reviewer.prompts, 1)
        self.assertGreater(reviewer.prompt_chars, 0)


if __name__ == "__main__":
    unittest.main()
