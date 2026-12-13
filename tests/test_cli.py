import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from reviewer.cli import main


class CLITests(unittest.TestCase):
    def test_help_exits_zero(self) -> None:
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stdout(io.StringIO()):
            main(["--help"])
        self.assertEqual(raised.exception.code, 0)

    def test_review_command_outputs_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mod.py").write_text("def f(x):\n    return x > 0\n", encoding="utf-8")
            diff = (
                "diff --git a/mod.py b/mod.py\n"
                "--- a/mod.py\n"
                "+++ b/mod.py\n"
                "@@ -1,2 +1,2 @@\n"
                " def f(x):\n"
                "-    return x > 0\n"
                "+    return x >= 0\n"
            )
            diff_path = root / "change.diff"
            diff_path.write_text(diff, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(
                    [
                        "review",
                        "--repo",
                        str(root),
                        "--diff",
                        str(diff_path),
                        "--format",
                        "json",
                        "--no-verify",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertIn("mod.py", out.getvalue())


if __name__ == "__main__":
    unittest.main()
