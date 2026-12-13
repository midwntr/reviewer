import unittest

from reviewer.models import Finding, Severity
from reviewer.post import GitHubPoster, comments_for, owner_allowed


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict, dict | None]] = []
        self.responses = {
            ("GET", "/user"): (200, {"login": "alice"}),
            ("GET", "/repos/alice/demo"): (200, {"owner": {"login": "alice"}}),
            ("GET", "/repos/bob/demo"): (200, {"owner": {"login": "bob"}}),
            ("POST", "/repos/alice/demo/pulls/7/reviews"): (201, {"id": 99}),
        }

    def __call__(self, method, url, headers, payload):
        self.calls.append((method, url, headers, payload))
        path = url.replace("https://api.github.com", "")
        return self.responses[(method, path)]


FINDINGS = [
    Finding("pkg/a.py", 12, Severity.HIGH, "off by one", evidence="test failed"),
    Finding("pkg/b.py", 4, Severity.LOW, "arithmetic changed"),
]


class PostTests(unittest.TestCase):
    def test_owner_allowed_rules(self) -> None:
        self.assertTrue(owner_allowed("alice", "alice", ()))
        self.assertTrue(owner_allowed("team", "alice", ("team",)))
        self.assertFalse(owner_allowed("bob", "alice", ()))

    def test_comments_carry_file_and_line(self) -> None:
        comments = comments_for(FINDINGS)
        self.assertEqual([(c.path, c.line) for c in comments], [("pkg/a.py", 12), ("pkg/b.py", 4)])
        self.assertIn("off by one", comments[0].body)

    def test_dry_run_returns_payload_without_posting(self) -> None:
        transport = FakeTransport()
        poster = GitHubPoster("token", transport=transport)
        result = poster.post_review(
            "alice/demo", 7, "abc123", comments_for(FINDINGS), dry_run=True
        )
        self.assertTrue(result["dry_run"])
        self.assertEqual(len(result["payload"]["comments"]), 2)
        self.assertEqual(result["payload"]["commit_id"], "abc123")
        self.assertFalse(any(call[0] == "POST" for call in transport.calls))

    def test_refuses_repository_not_owned(self) -> None:
        poster = GitHubPoster("token", transport=FakeTransport())
        with self.assertRaises(PermissionError):
            poster.post_review("bob/demo", 1, "sha", comments_for(FINDINGS), dry_run=True)

    def test_posts_review_to_owned_repository(self) -> None:
        transport = FakeTransport()
        poster = GitHubPoster("token", transport=transport)
        result = poster.post_review(
            "alice/demo", 7, "abc123", comments_for(FINDINGS), dry_run=False
        )
        self.assertEqual(result["status"], 201)
        post = [call for call in transport.calls if call[0] == "POST"][0]
        self.assertEqual(post[3]["event"], "COMMENT")
        self.assertEqual(post[3]["comments"][0]["path"], "pkg/a.py")


if __name__ == "__main__":
    unittest.main()
