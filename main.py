"""Usage: python main.py ABC-123 [--repo NAME]   [--dry-run | --check]"""
import argparse
import asyncio
import os
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from dotenv import dotenv_values

from agent import (build_task, get_ticket, jira_session, model_choice, model_key, new_feedback,
                   run_agent)
from report import (add_timesheet_row, build_message, deliver, github_slug, jira_time,
                    open_pull_request, push_branch, send_row, send_teams)
from tools import Repo

HERE = Path(__file__).parent
REQUIRED = ("JIRA_URL", "REPO_PATH", "TEST_COMMAND")  # and the chosen model's key
OPTIONAL = ("ANTHROPIC_BASE_URL", "MODEL", "JIRA_USERNAME", "JIRA_API_TOKEN", "JIRA_PERSONAL_TOKEN",
            "JIRA_ESTIMATE_FIELD", "BASE_BRANCH", "TEST_TIMEOUT", "TEAMS_WEBHOOK_URL", "TIMESHEET",
            "GITHUB_TOKEN", "GITHUB_API_URL", "JIRA_PROJECT",
            "ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "MODEL_API_KEY", "MODEL_BASE_URL",
            "MODEL_PRACTICE", "EXCEL_WEBHOOK_URL", "GSHEET_WEBHOOK_URL")


class Stop(Exception):
    """A problem the user can fix; shown without a traceback."""


def load_config() -> dict:
    env = {k: os.environ[k] for k in REQUIRED + OPTIONAL if os.environ.get(k)}
    return {**dotenv_values(HERE / ".env"), **env}


def select_repo(config: dict, name: str | None) -> dict:
    """With --repo NAME, prefer the settings ending in _NAME."""
    if not name:
        return config
    suffix = name.upper().replace("-", "_")
    if not config.get(f"REPO_PATH_{suffix}") or not config.get(f"TEST_COMMAND_{suffix}"):
        raise Stop(f"Set REPO_PATH_{suffix} and TEST_COMMAND_{suffix} in .env")
    chosen = {k: config[f"{k}_{suffix}"] for k in ("REPO_PATH", "TEST_COMMAND", "BASE_BRANCH", "TEST_TIMEOUT", "MODEL")
              if config.get(f"{k}_{suffix}")}
    return {**config, **chosen}


def require(config: dict, needed: tuple) -> None:
    missing = [k for k in needed if not config.get(k)]
    if not config.get("JIRA_PERSONAL_TOKEN"):
        missing += [k for k in ("JIRA_USERNAME", "JIRA_API_TOKEN") if not config.get(k)]
    if missing:
        raise Stop(f"Missing settings in .env: {', '.join(missing)}")


def check_ticket_key(key: str) -> None:
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", key):
        raise Stop(f"'{key}' is not a ticket key such as ABC-123")


async def check_connection(config: dict, key: str) -> int:
    """Read one ticket over MCP. Changes nothing and does not call the model."""
    check_ticket_key(key)
    require(config, ("JIRA_URL",))
    async with jira_session(config) as jira:
        ticket = await get_ticket(jira, key, config.get("JIRA_ESTIMATE_FIELD", ""))
    print(f"Jira MCP connected.\n{key}: {ticket['summary']}\n"
          f"Estimate: {ticket['estimate'] if ticket['estimate'] != '' else 'not set'}\n"
          f"Comments: {len(ticket['comments'])}")
    return 0


def git(root, *args, check=True) -> subprocess.CompletedProcess:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, errors="replace")
    if check and done.returncode:
        raise Stop(f"git {args[0]} failed: {done.stderr.strip() or done.stdout.strip()}")
    return done


def check_clean(root) -> None:
    if git(root, "status", "--porcelain").stdout.strip():
        raise Stop(f"{root} has uncommitted changes. Commit, stash or discard them first.")


def switch_branch(root, branch: str, base: str) -> None:
    if git(root, "rev-parse", "--verify", "-q", f"refs/heads/{branch}", check=False).returncode == 0:
        git(root, "switch", "-q", branch)
    else:
        git(root, "switch", "-q", "-c", branch, base)


def ask_minutes(ask) -> float:
    while True:
        answer = ask("Your review time in minutes: ").strip()
        if re.fullmatch(r"\d+(\.\d+)?", answer):
            return float(answer)
        print("Enter a number, for example 15.")


async def run(config: dict, key: str, dry_run: bool, ask=input) -> int:
    check_ticket_key(key)
    needed = REQUIRED if dry_run else (*REQUIRED, "TEAMS_WEBHOOK_URL")
    require(config, (*filter(None, [model_key(config)]), *needed))
    repo = Repo(config["REPO_PATH"], config["TEST_COMMAND"],
                int(config.get("TEST_TIMEOUT") or 600))
    check_clean(repo.root)
    branch = f"feature/{key}"
    base = config.get("BASE_BRANCH") or "main"
    token = config.get("GITHUB_TOKEN")  # without it, nothing is pushed
    slug = None
    if token:
        origin = git(repo.root, "config", "--get", "remote.origin.url", check=False).stdout.strip()
        slug = github_slug(origin)
        if not slug:
            raise Stop(f"GITHUB_TOKEN is set, but the origin of {repo.root} is not a GitHub repository")

    async with jira_session(config) as jira:
        ticket = await get_ticket(jira, key, config.get("JIRA_ESTIMATE_FIELD", ""))
        feedback = new_feedback(ticket["comments"], repo.root.name)
        if feedback == []:
            print(f"{key}: no new QA feedback since the last report. Nothing to do.")
            return 0
        switch_branch(repo.root, branch, base)

        print(f"{key}: {ticket['summary']} (estimate: {ticket['estimate'] or 'not set'} man-days)")
        print(f"Agent is working with {':'.join(model_choice(config))}...")
        started = time.monotonic()
        work = await run_agent(config, repo, build_task(key, ticket, feedback))
        agent_minutes = round((time.monotonic() - started) / 60, 1)

        passed, output = repo.run_tests()  # our own run, not the agent's claim
        files = [f for f in sorted(repo.written)
                 if git(repo.root, "check-ignore", "-q", f, check=False).returncode != 0]
        if files:
            git(repo.root, "add", "--", *files)
        diff = git(repo.root, "diff", "--cached").stdout
        if not diff:
            print(f"\n{work}\n\nNo files were changed, so nothing will be reported.")
            return 1

        def message_for(where: str) -> str:
            return build_message(key, ticket["summary"], work, passed, feedback is not None,
                                 where, repo.root.name)

        draft_where = (f"Branch: {branch} (pull request link added after approval)" if slug
                       else f"Branch: {branch} (push before testing)")
        print(f"\n--- DIFF ---\n{diff}\n--- TESTS: {'PASSED' if passed else 'FAILED'} ---\n{output}")
        print(f"--- MESSAGE ---\n{message_for(draft_where)}\n")

        if dry_run:
            git(repo.root, "reset", "-q")
            print(f"Dry run: nothing committed, sent or logged. Agent time: {jira_time(agent_minutes)}.")
            return 0
        publish = f", push to {slug} and open a pull request into {base}" if slug else ""
        if ask(f"Approve: commit{publish}, send and log time? [y/N] ").strip().lower() != "y":
            git(repo.root, "reset", "-q")
            print(f"Rejected. Nothing sent. The edits are uncommitted on {branch}.")
            return 1
        review_minutes = ask_minutes(ask)
        git(repo.root, "commit", "-q", "-m", f"{key}: {ticket['summary']}")  # must succeed first

        spent = jira_time(agent_minutes + review_minutes)
        note = f"Agent run {agent_minutes} min, human review {review_minutes} min."
        row = [date.today().isoformat(), key, ticket["estimate"], agent_minutes, review_minutes,
               "passed" if passed else "failed"]
        where, published = draft_where, []
        if slug:  # first, so the message can say truthfully where the code is
            where = f"Branch: {branch} (NOT pushed yet)"

            def publish_branch():
                nonlocal where
                push_branch(repo.root, slug, branch, token)
                where = f"Branch: {branch} (pushed, open a pull request)"
                link = open_pull_request(
                    config.get("GITHUB_API_URL") or "https://api.github.com", token, slug, branch,
                    base, f"{key}: {ticket['summary']}", message_for(f"Branch: {branch}"), not passed)
                where = f"Pull request: {link}"

            published = await deliver([("GitHub push and pull request", publish_branch)])
        message = message_for(where)

        online = []  # optional copies of the time row; the local Excel file is always written
        if url := config.get("EXCEL_WEBHOOK_URL"):
            online.append(("Excel Online row (accepted by the flow)",
                           lambda url=url: send_row(url, row, "Excel Online flow")))
        if sheet_url := config.get("GSHEET_WEBHOOK_URL"):
            online.append(("Google Sheets row",
                           lambda: send_row(sheet_url, row, "Google Sheets", confirm=True)))
        results = published + await deliver([
            ("Teams message", lambda: send_teams(config["TEAMS_WEBHOOK_URL"], message)),
            ("Jira comment", lambda: jira["jira_add_comment"].ainvoke(
                {"issue_key": key, "body": message})),
            (f"Jira worklog ({spent})", lambda: jira["jira_add_worklog"].ainvoke(
                {"issue_key": key, "time_spent": spent, "comment": note})),
            ("Excel timesheet", lambda: add_timesheet_row(
                config.get("TIMESHEET") or HERE / "timesheet.xlsx", row)),
            *online,
        ])

    print(f"OK      Commit on {branch}")
    if slug:
        print(where)
    for name, error in results:
        print(f"FAILED  {name}: {error}" if error else f"OK      {name}")
    return 1 if any(error for _, error in results) else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Develop a Jira ticket, then report it.")
    parser.add_argument("ticket", help="ticket key, for example ABC-123")
    parser.add_argument("--repo", help="repository name from .env, for example shop-web")
    parser.add_argument("--dry-run", action="store_true", help="do not commit, send or log")
    parser.add_argument("--check", action="store_true", help="only test the Jira connection")
    args = parser.parse_args()
    try:
        config = load_config()
        if args.check:
            return asyncio.run(check_connection(config, args.ticket))
        return asyncio.run(run(select_repo(config, args.repo), args.ticket, args.dry_run))
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):  # the MCP session wraps errors
            error = error.exceptions[0]
        print(f"Stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
