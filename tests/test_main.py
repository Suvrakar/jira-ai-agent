"""End to end: real mcp-atlassian and git; local stand-ins for Jira, Claude and Teams."""
import asyncio
import json
import shlex
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote_plus

import pytest
from openpyxl import load_workbook

import main

FIXED = "def add(a, b):\n    return a + b\n"


class World:
    def __init__(self):
        self.comments = [{"id": "1", "body": "please fix", "created": "2026-12-01T10:00:00.000+0000"}]
        self.teams, self.worklogs, self.model_requests, self.unknown = [], [], [], []
        self.teams_status = 200
        self.pulls, self.pull_auth, self.pull_status = [], [], 201
        self.sprint, self.jql = [], []
        self.excel, self.gsheet, self.gsheet_reply = [], [], {"ok": True}


def handler(world):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, status=200):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path.endswith("/issue/AB-1/comment"):
                return self.reply({"comments": world.comments})
            if path.endswith("/issue/AB-1"):
                return self.reply({"id": "10", "key": "AB-1", "fields": {
                    "summary": "add() subtracts", "description": "add(1, 2) should be 3",
                    "comment": {"comments": world.comments}, "customfield_10010": 2.0}})
            if path.endswith("/field"):
                return self.reply([{"id": "customfield_10010", "name": "Man days", "custom": True,
                                    "schema": {"type": "number"}}])
            if path == "/repos/acme/demo/pulls":
                return self.reply(world.pulls)
            if path.endswith("/search") and "openSprints" in unquote_plus(self.path):
                world.jql.append(unquote_plus(self.path))
                return self.reply({"issues": world.sprint, "total": len(world.sprint),
                                   "startAt": 0, "maxResults": 50})
            if path.endswith("/search"):  # mcp-atlassian looks for Epic fields
                return self.reply({"issues": [], "total": 0, "startAt": 0, "maxResults": 1})
            world.unknown.append(("GET", self.path))
            self.reply({}, 404)

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            path = self.path.split("?")[0]
            if path == "/repos/acme/demo/pulls":
                world.pull_auth.append(self.headers["Authorization"])
                if world.pull_status != 201:
                    return self.reply({"message": "Validation Failed"}, world.pull_status)
                world.pulls.append({**data, "html_url": "https://github.com/acme/demo/pull/1"})
                return self.reply(world.pulls[-1], 201)
            if path == "/excel":
                world.excel.append(data)
                return self.reply({}, 202)
            if path == "/gsheet":
                world.gsheet.append(data)
                return self.reply(world.gsheet_reply)
            if path == "/teams":
                world.teams.append(data)
                return self.reply({}, world.teams_status)
            if path.endswith("/v1/messages"):
                world.model_requests.append(data)
                return self.reply(model_reply(data))
            if path.endswith("/comment"):
                comment = {"id": str(len(world.comments) + 1), "body": data["body"],
                           "created": "2026-12-02T10:00:00.000+0000"}
                world.comments.append(comment)
                return self.reply(comment, 201)
            if path.endswith("/worklog"):
                world.worklogs.append(data)
                return self.reply({"id": "7", **data, "created": "2026-12-02T10:00:00.000+0000"}, 201)
            world.unknown.append(("POST", self.path))
            self.reply({}, 404)

    return Handler


def model_reply(request):
    """First turn: call write_file. After the tool result: finish."""
    done = request["messages"][-1]["role"] == "user" and "tool_result" in json.dumps(request["messages"][-1])
    if done:
        content, stop = [{"type": "text", "text": "Fixed add() so it adds."}], "end_turn"
    else:
        content, stop = [{"type": "tool_use", "id": "t1", "name": "write_file",
                          "input": {"path": "calc.py", "content": FIXED}}], "tool_use"
    return {"id": "msg", "type": "message", "role": "assistant", "model": request["model"],
            "content": content, "stop_reason": stop, "usage": {"input_tokens": 1, "output_tokens": 1}}


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "target"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "dev@example.com")
    git(root, "config", "user.name", "Dev")
    (root / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (root / "check.py").write_text("from calc import add\nassert add(1, 2) == 3\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "start")
    world = World()
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(world))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    config = {"ANTHROPIC_API_KEY": "test", "ANTHROPIC_BASE_URL": url, "JIRA_URL": url,
              "JIRA_PERSONAL_TOKEN": "test", "JIRA_ESTIMATE_FIELD": "customfield_10010",
              "REPO_PATH": str(root), "TEST_COMMAND": f"{shlex.quote(sys.executable)} check.py",
              "TEAMS_WEBHOOK_URL": f"{url}/teams", "TIMESHEET": str(tmp_path / "timesheet.xlsx")}
    yield config, world, root, tmp_path / "timesheet.xlsx"
    server.shutdown()


def run(config, answers=(), dry_run=False):
    replies = iter(answers)
    return asyncio.run(main.run(config, "AB-1", dry_run, ask=lambda prompt: next(replies)))


def assert_nothing_sent(world, root, sheet):
    assert (world.teams, world.worklogs, len(world.comments)) == ([], [], 1)
    assert not sheet.exists()
    assert git(root, "rev-list", "--count", "HEAD").strip() == "1"


def test_approved_run_then_qa_feedback_round(setup):
    config, world, root, sheet = setup
    assert run(config, ["y", "abc", "10"]) == 0
    assert git(root, "branch", "--show-current").strip() == "feature/AB-1"
    assert git(root, "log", "-1", "--format=%s").startswith("AB-1: ")
    assert git(root, "status", "--porcelain") == ""
    assert "ready for QA" in json.dumps(world.teams[0])
    assert len(world.worklogs) == 1 and len(world.comments) == 2
    assert load_workbook(sheet).active.values.__next__()[0] == "Date"
    row = list(load_workbook(sheet).active.values)[1]
    assert (row[1], row[2], row[4], row[5]) == ("AB-1", 2.0, 10, "passed")
    first = world.model_requests[0]
    assert "add(1, 2) should be 3" in json.dumps(first)
    assert (first["model"], first["fallbacks"]) == ("claude-opus-5-5", "default")
    assert first["output_config"] == {"effort": "high"}
    assert {tool["name"] for tool in first["tools"]} == {"list_files", "search_files", "read_file", "write_file", "run_tests"}
    assert world.worklogs[0]["timeSpentSeconds"] >= 600
    assert world.unknown == []

    assert run(config) == 0  # no new feedback: nothing happens
    assert len(world.teams) == 1

    world.comments.append({"id": "9", "body": "still wrong for negatives",
                           "created": "2026-12-03T10:00:00.000+0000"})
    (root / "calc.py").write_text("def add(a, b):\n    return b + a\n")
    git(root, "commit", "-qam", "other")
    assert run(config, ["y", "5"]) == 0
    assert "ready for retest" in json.dumps(world.teams[1])
    assert "still wrong for negatives" in json.dumps(world.model_requests[-2])


def test_rejection_sends_nothing(setup):
    config, world, root, sheet = setup
    assert run(config, ["n"]) == 1
    assert_nothing_sent(world, root, sheet)
    assert "calc.py" in git(root, "status", "--porcelain")
    with pytest.raises(main.Stop, match="uncommitted"):
        run(config)


def test_dry_run_sends_nothing_and_needs_no_webhook(setup, capsys):
    config, world, root, sheet = setup
    del config["TEAMS_WEBHOOK_URL"]
    assert run(config, dry_run=True) == 0
    assert_nothing_sent(world, root, sheet)
    assert "return a + b" in capsys.readouterr().out


def test_failed_teams_step_is_reported_and_others_still_run(setup, capsys):
    config, world, root, sheet = setup
    world.teams_status = 500
    assert run(config, ["y", "0"]) == 1
    assert "FAILED  Teams message" in capsys.readouterr().out
    assert len(world.worklogs) == 1 and sheet.exists()


def test_missing_configuration_stops_early(setup):
    config = setup[0]
    del config["REPO_PATH"]
    with pytest.raises(main.Stop, match="REPO_PATH"):
        run(config)


def test_bad_ticket_key_is_rejected(setup):
    with pytest.raises(main.Stop, match="ticket key"):
        asyncio.run(main.run(setup[0], "--force", False))


def test_check_reads_ticket_with_only_jira_settings(setup, capsys):
    config, world, root, sheet = setup
    jira_only = {k: v for k, v in config.items() if k.startswith("JIRA_")}
    assert asyncio.run(main.check_connection(jira_only, "AB-1")) == 0
    out = capsys.readouterr().out
    assert "Jira MCP connected" in out and "add() subtracts" in out and "2.0" in out
    assert world.model_requests == []
    assert_nothing_sent(world, root, sheet)


def test_check_without_token_names_the_missing_setting(setup):
    with pytest.raises(main.Stop, match="JIRA_API_TOKEN"):
        asyncio.run(main.check_connection({"JIRA_URL": setup[0]["JIRA_URL"], "JIRA_USERNAME": "a"}, "AB-1"))


def test_named_repository_settings_are_selected():
    config = {"REPO_PATH_SHOP_WEB": "/p", "TEST_COMMAND_SHOP_WEB": "yarn test",
              "REPO_PATH": "/other", "TEST_COMMAND": "pytest", "BASE_BRANCH": "main"}
    chosen = main.select_repo(config, "shop-web")
    assert (chosen["REPO_PATH"], chosen["TEST_COMMAND"], chosen["BASE_BRANCH"]) == ("/p", "yarn test", "main")
    assert main.select_repo(config, None) == config
    with pytest.raises(main.Stop, match="REPO_PATH_SHOP"):
        main.select_repo(config, "shop")


def test_named_repository_can_have_its_own_test_timeout():
    config = {"REPO_PATH_BIG": "/r", "TEST_COMMAND_BIG": "t", "TEST_TIMEOUT": "600",
              "TEST_TIMEOUT_BIG": "1800"}
    assert main.select_repo(config, "big")["TEST_TIMEOUT"] == "1800"


@pytest.fixture
def github(setup, tmp_path):
    """A github.com origin that git redirects to a local bare repository."""
    config, world, root, sheet = setup
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(root, "remote", "add", "origin", "https://github.com/acme/demo.git")
    git(root, "config", f"url.{remote}.insteadOf", "https://github.com/acme/demo.git")
    config.update(GITHUB_TOKEN="gh-secret", GITHUB_API_URL=config["JIRA_URL"])
    return config, world, root, sheet, remote


def remote_branches(remote):
    return git(remote, "branch", "--list", "--format=%(refname:short)").split()


def test_approval_pushes_and_opens_one_pull_request(github, capsys):
    config, world, root, sheet, remote = github
    assert run(config, ["y", "1"]) == 0
    assert remote_branches(remote) == ["feature/AB-1"]
    pull = world.pulls[0]
    assert (pull["head"], pull["base"], pull["draft"]) == ("feature/AB-1", "main", False)
    assert world.pull_auth == ["Bearer gh-secret"]
    link = "https://github.com/acme/demo/pull/1"
    assert link in json.dumps(world.teams[0]) and link in world.comments[-1]["body"]
    assert "gh-secret" not in capsys.readouterr().out + (root / ".git" / "config").read_text()

    world.comments.append({"id": "9", "body": "again", "created": "2026-12-03T10:00:00.000+0000"})
    (root / "calc.py").write_text("def add(a, b):\n    return b + a\n")
    git(root, "commit", "-qam", "other")
    assert run(config, ["y", "1"]) == 0  # QA round: same pull request, updated
    assert len(world.pulls) == 1 and link in json.dumps(world.teams[1])
    assert git(remote, "rev-parse", "feature/AB-1") == git(root, "rev-parse", "HEAD")


@pytest.mark.parametrize("answers,dry_run", [(["n"], False), ([], True)])
def test_nothing_is_pushed_without_approval(github, answers, dry_run):
    config, world, root, sheet, remote = github
    run(config, answers, dry_run)
    assert remote_branches(remote) == [] and world.pulls == []


def test_failed_tests_open_a_draft_pull_request(github):
    config, world, *_ = github
    config["TEST_COMMAND"] = "false"
    assert run(config, ["y", "1"]) == 0
    assert world.pulls[0]["draft"] is True


def test_failed_push_is_reported_honestly(github, capsys):
    config, world, root, sheet, remote = github
    git(root, "config", "--unset", f"url.{remote}.insteadOf")
    git(root, "config", f"url.{remote}-gone.insteadOf", "https://github.com/acme/demo.git")
    assert run(config, ["y", "1"]) == 1
    assert "FAILED  GitHub" in capsys.readouterr().out
    assert "NOT pushed" in json.dumps(world.teams[0]) and world.pulls == []


def test_failed_pull_request_still_says_branch_was_pushed(github):
    config, world, root, sheet, remote = github
    world.pull_status = 422
    assert run(config, ["y", "1"]) == 1
    assert remote_branches(remote) == ["feature/AB-1"]
    assert "pushed, open a pull request" in json.dumps(world.teams[0])


def test_token_with_a_non_github_origin_stops_before_the_agent_runs(github):
    config, world, root, *_ = github
    git(root, "remote", "set-url", "origin", "https://gitlab.com/a/b.git")
    with pytest.raises(main.Stop, match="GitHub"):
        run(config)
    assert world.model_requests == []
