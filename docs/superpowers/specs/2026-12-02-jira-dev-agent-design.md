# Jira Dev Agent: Design

## Goal

A small Python + LangChain command-line agent that takes a Jira ticket, fixes or
develops it, asks for approval, then reports it and logs time. Target size is
about 220 lines across four files. It is a workshop demo that can grow later.

## Usage

    python main.py ABC-123 [--dry-run]

## Flow

1. **Preflight:** the target repository must be a git repository with no
   uncommitted changes.
2. **Read:** the program fetches the ticket summary, description, man-day
   estimate and comments through the Jira MCP server and puts them in the prompt.
3. **Build:** switch to branch `feature/ABC-123` (create it from `BASE_BRANCH`,
   default `main`, if missing). The
   agent reads and edits files and runs the test command.
4. **Approve:** show the diff, the test result and the draft message. Ask for
   yes or no, then for review time in minutes.
5. **Report (on yes):** commit locally, post to Teams, comment on the ticket,
   add a Jira worklog and append a row to `timesheet.xlsx`.
6. **On no:** nothing is committed, sent or logged. Changes stay uncommitted on
   the branch for inspection; the user must commit, stash or discard them before
   the next run passes preflight.

With `GITHUB_TOKEN` set, step 5 also pushes the branch and opens a pull request
into `BASE_BRANCH` (a draft if tests failed), before the messages are sent so
they can carry the link. The repository comes from the `origin` remote. Without a
token nothing is pushed. Nothing is ever force-pushed or merged.

## QA feedback

QA comments on the Jira ticket and the user runs the same command again.
Comments after the agent's last report (recognised by a fixed closing line) are
feedback; they are fixed on the same branch and the message says "ready for
retest". With no new comments, the run does nothing.

## Files

| File | Job | Depends on |
|---|---|---|
| `main.py` | arguments, preflight, git, approval, flow | the other three |
| `agent.py` | Jira access over MCP; LangChain agent | `tools.py` |
| `tools.py` | list, read, write files; run tests | the repository path |
| `report.py` | Teams message, Jira comment and worklog, Excel row | Jira MCP, webhook |

The agent itself gets only the repository tools. Jira reads and writes are done
by the program; writes happen only after approval. Only files the agent wrote are
staged.

## Configuration (`.env`)

- `ANTHROPIC_API_KEY`
- `MODEL` (default `claude-opus-5-5`)
- `JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`
- `JIRA_ESTIMATE_FIELD`: id of the man-day field (differs per Jira site)
- `REPO_PATH`, `TEST_COMMAND`
- `TEAMS_WEBHOOK_URL`

## Libraries

`langchain`, `langchain-anthropic`, `langchain-mcp-adapters`, `python-dotenv`,
`openpyxl`, `requests`. Jira access is through the community `mcp-atlassian`
server.

## Time logging

Logged time is the agent's run time plus the review minutes the user enters. The
man-day estimate is written beside it for comparison and is never logged as time
spent. Excel columns: date, ticket, estimate (man-days), agent minutes, review
minutes, result.

## Safety

- File tools reject paths outside `REPO_PATH`, and `.git` and `.env` files.
- The only command the agent can run is `TEST_COMMAND`.
- Ticket text and comments are treated as task data from others.
- Tests execute newly written code before the user sees the diff, so use a
  development copy with no production credentials.

## Errors

- Missing configuration, dirty repository or unreadable ticket: stop with a
  clear message before the agent runs.
- Failing tests: still show the approval screen, marked as failed. The message
  and timesheet row record the failure.
- A failed report step: print which steps succeeded and which failed, so the
  rest can be done by hand.
- The agent has a step limit so it cannot loop forever.

## Testing

`pytest` tests for the path restrictions, test runner, timesheet row and
`--dry-run` (nothing sent). `--dry-run` runs the agent but prints the Teams
message, Jira comment and time entry without sending, writing or committing.

## Out of scope for this version

Email, automatic polling for tickets or QA comments, merging pull requests.
