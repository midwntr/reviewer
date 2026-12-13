import tempfile
import unittest
from pathlib import Path

from reviewer.context import gather_context
from reviewer.diff import parse_diff

REPO = {
    "pkg/__init__.py": "",
    "pkg/core.py": (
        "def add(a, b):\n"
        "    return a + b\n"
        "\n"
        "\n"
        "def helper():\n"
        "    return add(1, 2)\n"
    ),
    "tests/__init__.py": "",
    "tests/test_core.py": (
        "import unittest\n"
        "from pkg.core import add\n"
        "\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(1, 2), 3)\n"
    ),
}

DIFF = """diff --git a/pkg/core.py b/pkg/core.py
--- a/pkg/core.py
+++ b/pkg/core.py
@@ -1,2 +1,2 @@
 def add(a, b):
-    return a + b
+    return a - b
"""


class ContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name, content in REPO.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_changed_function_detected(self) -> None:
        context = gather_context(self.root, parse_diff(DIFF))
        self.assertEqual([function.name for function in context.changed_functions], ["add"])
        self.assertEqual(context.changed_functions[0].start_line, 1)
        self.assertEqual(context.changed_functions[0].end_line, 2)

    def test_callers_found(self) -> None:
        context = gather_context(self.root, parse_diff(DIFF))
        self.assertIn("pkg/core.py", context.callers_for("add"))

    def test_related_tests_found(self) -> None:
        context = gather_context(self.root, parse_diff(DIFF))
        self.assertEqual(context.tests_for("pkg/core.py"), ("tests/test_core.py",))

    def test_unchanged_file_has_no_changed_functions(self) -> None:
        diff = DIFF.replace("pkg/core.py", "pkg/other.py")
        context = gather_context(self.root, parse_diff(diff))
        self.assertEqual(context.changed_functions, ())


if __name__ == "__main__":
    unittest.main()
