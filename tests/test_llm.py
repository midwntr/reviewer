import json
import tempfile
import unittest
from pathlib import Path

from reviewer.llm import CachedLLM, MockLLM, estimate_tokens
from reviewer.review import build_prompt, parse_findings
from reviewer.diff import parse_diff

DIFF = """diff --git a/m.py b/m.py
--- a/m.py
+++ b/m.py
@@ -1,2 +1,2 @@
 def f(x):
-    return x > 0
+    return x >= 0
"""


class CountingLLM:
    name = "counting"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        return f"response-{self.calls}"


class LLMTests(unittest.TestCase):
    def test_mock_returns_findings_json(self) -> None:
        prompt = build_prompt(parse_diff(DIFF))
        payload = json.loads(MockLLM().complete(prompt))
        self.assertEqual(payload[0]["file"], "m.py")
        self.assertEqual(payload[0]["line"], 2)

    def test_mock_is_deterministic(self) -> None:
        prompt = build_prompt(parse_diff(DIFF))
        self.assertEqual(MockLLM().complete(prompt), MockLLM().complete(prompt))

    def test_cache_replays_without_calling_inner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cache.json"
            inner = CountingLLM()
            cached = CachedLLM(inner, path, record=True)
            first = cached.complete("hello")
            second = cached.complete("hello")
            self.assertEqual(first, second)
            self.assertEqual(inner.calls, 1)
            self.assertTrue(path.exists())

    def test_cache_miss_without_record_calls_inner_each_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inner = CountingLLM()
            cached = CachedLLM(inner, Path(tmp) / "cache.json", record=False)
            cached.complete("hello")
            cached.complete("hello")
            self.assertEqual(inner.calls, 2)

    def test_parse_findings_accepts_fenced_json(self) -> None:
        raw = '```json\n[{"file": "a.py", "line": 3, "severity": "high", "explanation": "x"}]\n```'
        findings = parse_findings(raw)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].file, "a.py")

    def test_parse_findings_accepts_dict_wrapper(self) -> None:
        raw = json.dumps({"findings": [{"file": "a.py", "line": 1}]})
        self.assertEqual(len(parse_findings(raw)), 1)

    def test_parse_findings_skips_invalid_and_duplicates(self) -> None:
        raw = json.dumps(
            [
                {"file": "a.py", "line": 1},
                {"file": "a.py", "line": 1},
                {"file": "", "line": 2},
                {"file": "b.py", "line": 0},
            ]
        )
        self.assertEqual(len(parse_findings(raw)), 1)

    def test_parse_findings_bad_json_is_empty(self) -> None:
        self.assertEqual(parse_findings("not json"), [])

    def test_estimate_tokens(self) -> None:
        self.assertGreaterEqual(estimate_tokens("12345678"), 2)


if __name__ == "__main__":
    unittest.main()
