"""Everything that happens after approval: GitHub, message, Teams, timesheet."""
import base64
import inspect
import math
import os
import re
import subprocess
from pathlib import Path

import requests
from openpyxl import Workbook, load_workbook

MARKER = "Sent by the Jira dev agent."
HEADER = ["Date", "Ticket", "Estimate (man-days)", "Agent minutes", "Review minutes", "Tests"]


def jira_time(minutes: float) -> str:
    hours, mins = divmod(max(1, math.ceil(minutes)), 60)
    return " ".join(p for p in (f"{hours}h" if hours else "", f"{mins}m" if mins else "") if p)


def github_slug(url: str) -> str | None:
    """'owner/name' for a github.com remote URL, otherwise None."""
    found = re.fullmatch(r"(?:https://(?:[^/@]+@)?github\.com/|(?:ssh://)?git@github\.com[:/])"
                         r"([\w.-]+/[\w.-]+?)(?:\.git)?/?", url)
    return found.group(1) if found else None


def push_branch(root, slug: str, branch: str, token: str) -> None:
    """Push over HTTPS. The token travels in the environment: never in a URL, argument or file."""
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "1",
           "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
           "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}"}
    # --no-verify: no repository hook gets to run while the token is in the environment.
    done = subprocess.run(["git", "push", "--no-verify", f"https://github.com/{slug}.git",
                           f"refs/heads/{branch}:refs/heads/{branch}"],
                          cwd=root, env=env, capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise RuntimeError(f"git push failed: {done.stderr.strip()[-500:]}")


def open_pull_request(api: str, token: str, slug: str, branch: str, base: str,
                      title: str, body: str, draft: bool) -> str:
    """Return the branch's open pull request, creating it if there is none."""
    url = f"{api.rstrip('/')}/repos/{slug}/pulls"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    owner = slug.split("/")[0]
    found = requests.get(url, headers=headers, timeout=30,
                         params={"head": f"{owner}:{branch}", "state": "open"})
    if found.ok and found.json():
        return found.json()[0]["html_url"]
    made = requests.post(url, headers=headers, timeout=30, json={
        "title": title, "body": body, "head": branch, "base": base, "draft": draft})
    if not made.ok:
        raise RuntimeError(f"GitHub returned HTTP {made.status_code}: {made.text[:300]}")
    return made.json()["html_url"]


def build_message(key, summary, work, passed, is_retest, where, repo) -> str:
    if not passed:
        status = "worked on, but TESTS FAILED"
    else:
        status = "feedback fixed, ready for retest" if is_retest else "implemented, ready for QA"
    return f"{key}: {summary}\nStatus: {status}\n{where}\n\n{work}\n\n{MARKER} Repository: {repo}."


def send_teams(url: str, text: str) -> None:
    """Post an Adaptive Card to a Teams 'Workflows' webhook."""
    card = {"type": "AdaptiveCard", "version": "1.4",
            "body": [{"type": "TextBlock", "text": text, "wrap": True}]}
    payload = {"type": "message", "attachments": [
        {"contentType": "application/vnd.microsoft.card.adaptive", "content": card}]}
    response = requests.post(url, json=payload, timeout=30)
    if not response.ok:  # do not echo the URL: it contains the webhook secret
        raise RuntimeError(f"Teams webhook returned HTTP {response.status_code}")


def add_timesheet_row(path, row: list) -> None:
    path = Path(path)
    if path.exists():
        book = load_workbook(path)
    else:
        book = Workbook()
        book.active.append(HEADER)
    book.active.append(row)
    book.save(path)


async def deliver(steps: list) -> list[tuple[str, str]]:
    """Run each (name, function) step; return (name, error) with '' for success."""
    results = []
    for name, step in steps:
        try:
            outcome = step()
            if inspect.isawaitable(outcome):
                await outcome
            results.append((name, ""))
        except Exception as error:  # one failed channel must not hide the others
            results.append((name, str(error)))
    return results
