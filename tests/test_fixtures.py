import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "data" / "fixtures"


class FixtureTests(unittest.TestCase):
    def test_every_fixture_suite_passes(self) -> None:
        names = sorted(path.name for path in FIXTURES.iterdir() if path.is_dir())
        self.assertEqual(names, ["inventory", "ledger", "parsing", "scheduling", "textstats"])
        for name in names:
            with self.subTest(fixture=name), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / name
                shutil.copytree(FIXTURES / name, work)
                result = subprocess.run(
                    ["python3", "-m", "unittest", "discover", "-s", "tests", "-q"],
                    cwd=work,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_fixture_has_mit_license(self) -> None:
        for path in FIXTURES.iterdir():
            if path.is_dir():
                self.assertTrue((path / "LICENSE").read_text().startswith("MIT License"))


if __name__ == "__main__":
    unittest.main()
