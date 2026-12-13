import os
import tempfile
import unittest
from pathlib import Path

from reviewer.sandbox import DockerSandbox, LocalSandbox, probe_network


class SandboxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.tmp.name)
        self.sandbox = LocalSandbox()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_network_is_blocked_when_namespaces_available(self) -> None:
        if not self.sandbox.network_isolated:
            self.skipTest("user+network namespaces not available")
        self.assertFalse(probe_network(self.sandbox, self.cwd))

    def test_environment_is_scrubbed(self) -> None:
        os.environ["GITHUB_TOKEN"] = "super-secret"
        try:
            result = self.sandbox.run(
                ["python3", "-c", "import os; print(os.environ.get('GITHUB_TOKEN', 'missing'))"],
                self.cwd,
            )
        finally:
            del os.environ["GITHUB_TOKEN"]
        self.assertEqual(result.stdout.strip(), "missing")

    def test_extra_env_is_passed_explicitly(self) -> None:
        result = self.sandbox.run(
            ["python3", "-c", "import os; print(os.environ['REVIEWER_FLAG'])"],
            self.cwd,
            extra_env={"REVIEWER_FLAG": "on"},
        )
        self.assertEqual(result.stdout.strip(), "on")

    def test_timeout_is_reported(self) -> None:
        result = self.sandbox.run(
            ["python3", "-c", "import time; time.sleep(5)"], self.cwd, timeout=0.5
        )
        self.assertTrue(result.timed_out)
        self.assertFalse(result.ok)

    def test_command_runs_in_cwd(self) -> None:
        (self.cwd / "marker.txt").write_text("here", encoding="utf-8")
        result = self.sandbox.run(["python3", "-c", "print(open('marker.txt').read())"], self.cwd)
        self.assertTrue(result.ok)
        self.assertEqual(result.stdout.strip(), "here")

    def test_docker_sandbox_declares_network_isolation(self) -> None:
        self.assertTrue(DockerSandbox.network_isolated)


if __name__ == "__main__":
    unittest.main()
