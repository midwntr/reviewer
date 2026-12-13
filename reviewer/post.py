from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from .models import Finding

Transport = Callable[[str, str, dict, dict | None], tuple[int, dict]]


@dataclass(frozen=True)
class ReviewComment:
    path: str
    line: int
    body: str

    def to_payload(self) -> dict:
        return {"path": self.path, "line": self.line, "side": "RIGHT", "body": self.body}


def finding_body(finding: Finding) -> str:
    lines = [
        f"**Reviewer** ({finding.severity.value})",
        "",
        finding.explanation or "Possible bug.",
    ]
    if finding.evidence:
        lines.extend(["", "<details><summary>Evidence</summary>", "", "```", finding.evidence, "```", "", "</details>"])
    lines.extend(["", "_Only well-supported findings are posted._"])
    return "\n".join(lines)


def comments_for(findings: list[Finding]) -> list[ReviewComment]:
    return [
        ReviewComment(path=finding.file, line=finding.line, body=finding_body(finding))
        for finding in findings
    ]


def urllib_transport(
    method: str, url: str, headers: dict, payload: dict | None
) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"message": body}
        return exc.code, parsed


def owner_allowed(owner: str, login: str, allowed_owners: tuple[str, ...]) -> bool:
    allowed = {name.lower() for name in allowed_owners}
    allowed.add(login.lower())
    return owner.lower() in allowed


class GitHubPoster:
    """Post line comments, but only on repositories the owner controls."""

    def __init__(
        self,
        token: str,
        transport: Transport | None = None,
        api_url: str = "https://api.github.com",
    ) -> None:
        self.token = token
        self.transport = transport or urllib_transport
        self.api_url = api_url.rstrip("/")

    def _call(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
        headers = {
            "accept": "application/vnd.github+json",
            "authorization": f"Bearer {self.token}",
            "content-type": "application/json",
            "user-agent": "reviewer-agent",
        }
        return self.transport(method, f"{self.api_url}{path}", headers, payload)

    def authenticated_login(self) -> str:
        status, body = self._call("GET", "/user")
        if status != 200:
            raise RuntimeError(f"could not authenticate: {status} {body}")
        return str(body.get("login", ""))

    def repo_owner(self, repo: str) -> str:
        status, body = self._call("GET", f"/repos/{repo}")
        if status != 200:
            raise RuntimeError(f"could not read repository {repo}: {status} {body}")
        return str(body.get("owner", {}).get("login", ""))

    def build_review(
        self, repo: str, pr_number: int, commit_id: str, comments: list[ReviewComment]
    ) -> dict:
        return {
            "commit_id": commit_id,
            "event": "COMMENT",
            "body": "Reviewer found the following well-supported issues.",
            "comments": [comment.to_payload() for comment in comments],
        }

    def post_review(
        self,
        repo: str,
        pr_number: int,
        commit_id: str,
        comments: list[ReviewComment],
        allowed_owners: tuple[str, ...] = (),
        dry_run: bool = True,
    ) -> dict:
        login = self.authenticated_login()
        owner = self.repo_owner(repo)
        if not owner_allowed(owner, login, allowed_owners):
            raise PermissionError(
                f"refusing to comment on {repo}: owner {owner!r} is not controlled by {login!r}"
            )
        payload = self.build_review(repo, pr_number, commit_id, comments)
        path = f"/repos/{repo}/pulls/{pr_number}/reviews"
        if dry_run:
            return {"dry_run": True, "method": "POST", "path": path, "payload": payload}
        status, body = self._call("POST", path, payload)
        if status not in {200, 201}:
            raise RuntimeError(f"failed to post review: {status} {body}")
        return {"dry_run": False, "status": status, "response": body}
