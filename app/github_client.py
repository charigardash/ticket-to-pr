import base64
from urllib.parse import quote

import httpx


class GitHubClient:
    """Thin wrapper over the GitHub REST API."""

    def __init__(self, token: str, api_base: str = "https://api.github.com"):
        self.http = httpx.Client(
            base_url=api_base,
            timeout=30,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )

    def default_branch(self, owner: str, repo: str) -> str:
        r = self.http.get(f"/repos/{owner}/{repo}")
        r.raise_for_status()
        return r.json()["default_branch"]

    def branch_sha(self, owner: str, repo: str, branch: str) -> str:
        r = self.http.get(f"/repos/{owner}/{repo}/git/ref/heads/{branch}")
        r.raise_for_status()
        return r.json()["object"]["sha"]

    def branch_exists(self, owner: str, repo: str, branch: str) -> bool:
        r = self.http.get(f"/repos/{owner}/{repo}/git/ref/heads/{branch}")
        if r.status_code == 404:
            return False
        r.raise_for_status()
        return True

    def list_files(self, owner: str, repo: str, ref: str) -> list[str]:
        r = self.http.get(f"/repos/{owner}/{repo}/git/trees/{ref}", params={"recursive": "1"})
        r.raise_for_status()
        return [n["path"] for n in r.json().get("tree", []) if n.get("type") == "blob"]

    def read_file(self, owner: str, repo: str, path: str, ref: str) -> str:
        r = self.http.get(f"/repos/{owner}/{repo}/contents/{quote(path)}", params={"ref": ref})
        r.raise_for_status()
        return base64.b64decode(r.json()["content"]).decode("utf-8", errors="replace")

    def create_branch(self, owner: str, repo: str, new_branch: str, from_sha: str) -> None:
        r = self.http.post(f"/repos/{owner}/{repo}/git/refs",
                           json={"ref": f"refs/heads/{new_branch}", "sha": from_sha})
        r.raise_for_status()

    def commit_file(self, owner: str, repo: str, branch: str, path: str,
                    content: str, message: str) -> None:
        url = f"/repos/{owner}/{repo}/contents/{quote(path)}"
        body = {
            "message": message,
            "content": base64.b64encode(content.encode("utf-8")).decode(),
            "branch": branch,
        }
        existing = self.http.get(url, params={"ref": branch})
        if existing.status_code == 200:
            body["sha"] = existing.json()["sha"]  # required by GitHub when updating a file
        elif existing.status_code != 404:
            existing.raise_for_status()
        r = self.http.put(url, json=body)
        r.raise_for_status()

    def open_pull_request(self, owner: str, repo: str, head: str, base: str,
                          title: str, body: str) -> str:
        r = self.http.post(f"/repos/{owner}/{repo}/pulls",
                           json={"title": title, "head": head, "base": base, "body": body})
        r.raise_for_status()
        return r.json()["html_url"]

    def comment_on_issue(self, owner: str, repo: str, number: int, text: str) -> None:
        r = self.http.post(f"/repos/{owner}/{repo}/issues/{number}/comments", json={"body": text})
        r.raise_for_status()
