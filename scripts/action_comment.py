"""Post or update one PlumbDoctor results comment on the current pull request.

Used by action.yml (a port of PlumbCheck's scripts/action-comment.mjs). Needs
`pull-requests: write`; on pull requests from forks the token is read-only, so it
warns and exits 0 instead of failing the job. Standard library only.

usage: python action_comment.py REPORT.md [KEY]
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"


def marker(key):
    safe = re.sub(r"[^\w.-]", "_", str(key))
    return f"<!-- plumbdoctor-report:{safe} -->"


def _github(token):
    """request(method, url, body=None) -> (status, parsed JSON or None) against the GitHub API."""
    def request(method, url, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "plumbdoctor-action",
            "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, None
    return request


def upsert_comment(request, repo, number, body, key="default", api=API):
    """Update the comment that starts with this key's marker, or post a new one."""
    tag = marker(key)
    text = f"{tag}\n{body}"[:65000]
    existing = None
    for page in range(1, 11):
        status, comments = request("GET", f"{api}/repos/{repo}/issues/{number}/comments?per_page=100&page={page}")
        if status != 200:
            return {"ok": False, "status": status}
        existing = next((c for c in comments if str(c.get("body") or "").startswith(tag)), None)
        if existing or len(comments) < 100:
            break
    if existing:
        status, _ = request("PATCH", f"{api}/repos/{repo}/issues/comments/{existing['id']}", {"body": text})
    else:
        status, _ = request("POST", f"{api}/repos/{repo}/issues/{number}/comments", {"body": text})
    return {"ok": 200 <= status < 300, "status": status, "updated": existing is not None}


def main(argv):
    report, key = argv[0], (argv[1] if len(argv) > 1 else "default")
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            number = (json.load(f).get("pull_request") or {}).get("number")
        if not number:
            print("PlumbDoctor: not a pull request event; skipping the comment.")
            return 0
        with open(report, encoding="utf-8") as f:
            body = f.read()
        result = upsert_comment(_github(os.environ["GITHUB_TOKEN"]), os.environ["GITHUB_REPOSITORY"], number,
                                body, key)
        if result["ok"]:
            print(f"PlumbDoctor: {'updated' if result['updated'] else 'posted'} the results comment on #{number}.")
        else:
            print(f"::warning title=PlumbDoctor::Could not comment on the pull request (HTTP {result['status']}). "
                  'Grant "pull-requests: write", or ignore this on pull requests from forks.')
    except Exception as e:  # a comment must never fail the job
        print(f"::warning title=PlumbDoctor::Could not comment on the pull request: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
