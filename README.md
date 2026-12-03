# Jira AI Agent

An AI agent for Jira automation, built with Python and LangChain. Give it a ticket:
it reads it through the Jira MCP server, develops or fixes it in your repository,
runs your tests and waits for your approval. Then it opens a pull request, tells
your team on Microsoft Teams, comments on the ticket and logs the time. When QA
comments with feedback, run it again and it fixes that too.

## Features

- Reads the ticket, comments and man-day estimate over MCP (`mcp-atlassian`)
- Works on its own branch and runs your test command itself
- **Human approval** before anything is committed, pushed, sent or logged
- GitHub pull request (draft if tests fail), Teams message, Jira worklog, Excel timesheet
- QA feedback rounds from ticket comments
- Browser dashboard with sprint tickets, diff, tests, approval and time history
- Choose the model in `.env`: Claude, Gemini, local Ollama or other LangChain providers
- Offline demo that needs no keys

Developed and tested on Linux with Python 3.12.

## Screenshots

Taken from the dashboard with made-up sample data and stand-in services.

**Pick a ticket from the sprint**

![Sprint tickets with To Do and In Progress rows; one is selected](docs/screenshots/sprint.png)

**Review the change, then approve or reject**

![Approval screen with the code diff, review time, Approve and Reject](docs/screenshots/approval.png)

**Everything reported after approval** (offline demo)

![Finished run listing the commit, pull request, Teams message, Jira comment, worklog, Excel timesheet, Excel Online row and Google Sheets row](docs/screenshots/result.png)

**Time history**

![Chart and table of estimated against logged hours per ticket](docs/screenshots/history.png)

## Setup

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    cp .env.example .env        # then fill it in

To find your man-day field id, open
`https://your-site.atlassian.net/rest/api/3/field` while logged in and search
for the field's name.

## Dashboard

    .venv/bin/streamlit run dashboard.py     # opens http://localhost:8501

Enter a ticket, pick the repository and press **Run agent**. Changes, tests and
the message appear in tabs; nothing is committed or sent until you press
**Approve**. **Dry run** is on by default. **Demo mode** runs the offline
simulation without keys. It listens only on this PC, runs one job at a time, and
a page refresh keeps the current run. Stop the server with `Ctrl+C`.

**Sprint tickets** lists the open sprint's To Do and In Progress tickets (yours,
or the team's, limited to `JIRA_PROJECT` if set); click a row to use that ticket.

## Choosing the model

Set `MODEL=provider:name` in `.env`; no code change. A name without a provider is
a Claude model.

| `MODEL` | Key setting | Package |
|---|---|---|
| `claude-opus-5-5` (default) | `ANTHROPIC_API_KEY` | included |
| `google_genai:gemini-3.8-flash` | `GOOGLE_API_KEY` | included |
| `ollama:llama3.2` | none, runs on your PC | included |
| `openai:<model>` | `OPENAI_API_KEY` | `pip install langchain-openai` |

Other LangChain providers: install `langchain-<provider>` and set `MODEL_API_KEY`
if it needs a key. `MODEL_<NAME>` overrides the model for one repository. The model
must support tool calling.

**Free tiers:** Google's unpaid Gemini terms say content may be used to improve
its products and read by human reviewers, and not to send confidential data. Use
them for practice only: `MODEL_PRACTICE=google_genai:gemini-3.8-flash`, then
`.venv/bin/python demo.py --real`, or tick **Use a real model** in demo mode.

**Online timesheet (optional):** each approved run can also add its time row to
Excel Online or Google Sheets. See [docs/online-timesheet.md](docs/online-timesheet.md).

## Offline demo

    .venv/bin/python demo.py     # no keys needed; services are local stand-ins

## Use

With several repositories, set `REPO_PATH_<NAME>` and `TEST_COMMAND_<NAME>` in
`.env` and add `--repo <name>` (for example `--repo shop-web`). `BASE_BRANCH_<NAME>`
and `TEST_TIMEOUT_<NAME>` (seconds, default 600) are optional.

    .venv/bin/python main.py ABC-123 --check     # only tests the Jira connection
    .venv/bin/python main.py ABC-123 --dry-run   # shows everything, sends nothing
    .venv/bin/python main.py ABC-123             # asks before sending

1. The agent works on branch `feature/ABC-123`.
2. You see the diff, the test result and the message, and answer `y` or `n`.
3. On `y` it asks your review minutes, commits, pushes and opens a pull request
   (if `GITHUB_TOKEN` is set), posts to Teams, comments on the ticket, adds a
   worklog and appends a row to `timesheet.xlsx`.

**GitHub:** set `GITHUB_TOKEN` to a fine-grained token with *Contents* and *Pull
requests* write access to your repositories. The repository is read from the
project's `origin` remote and the pull request targets `BASE_BRANCH`. If tests
failed, it is opened as a draft. A QA round updates the same pull request.
Pushing can start your CI workflows. Without a token nothing is pushed; push the
branch yourself.

**QA feedback:** QA writes a comment on the ticket. Run the same command again;
only comments after the agent's last report are treated as feedback.

## Good to know

- Logged time is the agent's run time plus your review time. The man-day estimate
  is shown beside it in Excel, never logged as time spent.
- If tests already fail on the base branch, every run is reported as "TESTS
  FAILED". Run the test command yourself first.
- The target repository must be clean before a run. After `n`, a dry run or an
  error, discard the edits with `git restore .` and `git clean -n` (check the
  list, then `git clean -f`), or commit them.
- `--dry-run` still edits files on the ticket branch and still calls the model.
- Tests execute newly written code **before** you see the diff. Use a development
  copy with no production credentials. The test command is run without variables
  whose names contain KEY, TOKEN, SECRET, PASSWORD or WEBHOOK, but it can still
  read files your user account can read.
- Ticket text is sent to the Anthropic API along with the files the agent reads.
  Check that your company allows this.

## Files

| File | Job |
|---|---|
| `main.py` | command, git, approval, flow |
| `agent.py` | Jira over MCP, LangChain agent |
| `tools.py` | list, read, write files; run tests |
| `report.py` | GitHub push and pull request, message, Teams, Excel |
| `dashboard.py` | the browser page |
| `runner.py` | runs the command for the page and reads the history |
| `sprint.py` | reads the open sprint's tickets for the page |

Tests: `.venv/bin/pytest -q`. They use the real MCP server and git, with local
stand-ins for Jira, Claude and Teams.
