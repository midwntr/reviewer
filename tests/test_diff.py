import unittest

from reviewer.diff import parse_diff, render_diff

SAMPLE = """diff --git a/pkg/core.py b/pkg/core.py
index 1111111..2222222 100644
--- a/pkg/core.py
+++ b/pkg/core.py
@@ -10,6 +10,7 @@ def check(value):
     if value is None:
         return False
-    return value > 0
+    return value >= 0
+
"""


class DiffTests(unittest.TestCase):
    def test_parse_file_and_hunk(self) -> None:
        changes = parse_diff(SAMPLE)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0].path, "pkg/core.py")
        hunk = changes[0].hunks[0]
        self.assertEqual(hunk.old_start, 10)
        self.assertEqual(hunk.new_start, 10)

    def test_added_and_removed_lines(self) -> None:
        change = parse_diff(SAMPLE)[0]
        added = [(line.new_lineno, line.text) for line in change.added_lines]
        removed = [(line.old_lineno, line.text) for line in change.removed_lines]
        self.assertIn((12, "    return value >= 0"), added)
        self.assertIn((12, "    return value > 0"), removed)

    def test_new_line_numbers_skip_removed_lines(self) -> None:
        change = parse_diff(SAMPLE)[0]
        added = change.added_lines
        self.assertEqual(added[0].new_lineno, 12)
        self.assertEqual(added[1].new_lineno, 13)

    def test_render_round_trip(self) -> None:
        changes = parse_diff(SAMPLE)
        again = parse_diff(render_diff(changes))
        self.assertEqual(
            [(line.kind, line.text) for line in changes[0].hunks[0].lines],
            [(line.kind, line.text) for line in again[0].hunks[0].lines],
        )

    def test_new_file(self) -> None:
        text = """diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+x = 1
+y = 2
"""
        change = parse_diff(text)[0]
        self.assertEqual(change.path, "new.py")
        self.assertIsNone(change.old_path)
        self.assertEqual(len(change.added_lines), 2)


if __name__ == "__main__":
    unittest.main()
