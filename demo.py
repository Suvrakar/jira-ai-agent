"""Practice run: the real agent program, git and Jira MCP server on a tiny made-up project,
with local stand-ins for Jira, GitHub, Teams and the online timesheets.

    .venv/bin/python demo.py          # offline: the model's replies are scripted
    .venv/bin/python demo.py --real   # your model (MODEL_PRACTICE or MODEL in .env)
    .venv/bin/python demo.py --auto   # answers the approval questions for you

In PyCharm: right-click demo.py and choose Run.
"""
import asyncio
import json
import shlex
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from openpyxl import load_workbook

import main
from tests.test_main import World, git, handler


def build(folder: Path):
    root, remote = folder / "project", folder / "github.git"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "demo@example.com")
    git(root, "config", "user.name", "Demo")
    (root / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (root / "check.py").write_text("from calc import add\nassert add(1, 2) == 3\nprint('1 check passed')\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "start")
    git(folder, "init", "-q", "--bare", str(remote))
    git(root, "remote", "add", "origin", "https://github.com/acme/demo.git")
    git(root, "config", f"url.{remote}.insteadOf", "https://github.com/acme/demo.git")
    return root


def show(title: str, text: str) -> None:
    print(f"\n=== {title} ===\n{text}")


def model_settings() -> dict:
    """Only the model's settings from .env: nothing that reaches Jira, GitHub or Teams."""
    config = main.load_config()
    keys = ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL",
            "MODEL_API_KEY", "MODEL_BASE_URL")
    chosen = config.get("MODEL_PRACTICE") or config.get("MODEL") or "claude-opus-5-5"
    return {"MODEL": chosen, **{k: config[k] for k in keys if config.get(k)}}


def demo(auto: bool, real: bool = False) -> int:
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        root, world = build(folder), World()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(world))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        config = {"ANTHROPIC_API_KEY": "demo", "ANTHROPIC_BASE_URL": url, "JIRA_URL": url,
                  "JIRA_PERSONAL_TOKEN": "demo", "JIRA_ESTIMATE_FIELD": "customfield_10010",
                  "REPO_PATH": str(root), "TEST_COMMAND": f"{shlex.quote(sys.executable)} check.py",
                  "GITHUB_TOKEN": "demo", "GITHUB_API_URL": url,
                  "TEAMS_WEBHOOK_URL": f"{url}/teams", "TIMESHEET": str(folder / "timesheet.xlsx"),
                  "EXCEL_WEBHOOK_URL": f"{url}/excel", "GSHEET_WEBHOOK_URL": f"{url}/gsheet"}

        if real:  # the stand-in Claude address must not be used
            del config["ANTHROPIC_API_KEY"], config["ANTHROPIC_BASE_URL"]
            config.update(model_settings())

        def ask(prompt):
            if not auto:
                return input(prompt)
            answer = "y" if "Approve" in prompt else "10"
            print(f"{prompt}{answer}")
            return answer

        if real:
            show("PRACTICE", f"Real model: {config['MODEL']}. It sees only the made-up project.\n"
                             "Jira, GitHub, Teams and online sheets are local stand-ins.")
        else:
            show("SIMULATION", "Jira, Claude, GitHub, Teams and online sheets are local stand-ins.")
        try:
            code = asyncio.run(main.run(config, "AB-1", False, ask=ask))
        except Exception as error:
            while isinstance(error, BaseExceptionGroup):
                error = error.exceptions[0]
            print(f"Stopped: {error}")
            code = 1
        if code == 0:
            card = world.teams[0]["attachments"][0]["content"]["body"][0]["text"]
            show("TEAMS CHANNEL RECEIVED", card)
            show("JIRA WORKLOG RECEIVED", json.dumps(world.worklogs[0], indent=2))
            show("EXCEL TIMESHEET", "\n".join(
                str(row) for row in load_workbook(config["TIMESHEET"]).active.values))
        server.shutdown()
        return code


if __name__ == "__main__":
    sys.exit(demo("--auto" in sys.argv, "--real" in sys.argv))
