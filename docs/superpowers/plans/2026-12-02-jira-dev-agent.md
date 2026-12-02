# Jira Dev Agent Implementation Plan

**Goal:** Build the CLI described in `../specs/2026-12-02-jira-dev-agent-design.md`.

**Architecture:** `main.py` reads the ticket over MCP, runs a LangChain agent that
only has repository tools, re-runs the tests itself, asks for approval, then
reports. All Jira access stays in code, outside the agent.

**Tech stack:** Python 3.12, langchain 1.5, langchain-anthropic, langchain-mcp-adapters,
mcp-atlassian, openpyxl, requests, pytest. Executed inline (user delegated choices).

## Global constraints

- Four source files; keep them small.
- File tools stay inside `REPO_PATH`; `.git` and `.env*` are rejected.
- The only command the agent can run is `TEST_COMMAND`, without API secrets in its environment.
- Nothing is committed, sent or logged without approval, or in `--dry-run`.
- No push.

## Refinements to the spec

- Code fetches the ticket and puts it in the prompt; the agent gets no Jira tools.
- QA round is detected from the marker in the agent's last Jira comment.
- New branches start from `BASE_BRANCH` (default `main`).
- Only files the agent wrote are staged.

## Tasks (each: failing test, run, implement, run)

- [ ] **1. `tools.py`**: `Repo(path, test_command)` with `list_files() -> str`,
  `read_file(path) -> str`, `write_file(path, content) -> str`,
  `run_tests() -> tuple[bool, str]`, `written: set[str]`, `agent_tools() -> list`.
  Tests: `tests/test_tools.py`.
- [ ] **2. `report.py`**: `jira_time(minutes) -> str`, `build_message(...) -> str`,
  `send_teams(url, text)`, `add_timesheet_row(path, row)`,
  `async deliver(steps) -> list[tuple[str, str]]`. Tests: `tests/test_report.py`.
- [ ] **3. `agent.py`**: `parse_ticket(raw, estimate_field) -> dict`,
  `new_feedback(comments) -> list | None`, `build_task(key, ticket, feedback) -> str`,
  `jira_session(config)`, `call_tool(tools, name, args)`, `run_agent(config, repo, task) -> str`.
  Tests: `tests/test_agent.py`.
- [ ] **4. `main.py`**: `load_config`, git preflight and branch, approval, `run(args)`.
  Tests: `tests/test_main.py`, end to end with local fake Jira, Anthropic and
  Teams servers and the real `mcp-atlassian` server.
- [ ] **5. Docs**: `README.md`, `.env.example`, `requirements.txt`, `.gitignore`; update spec.
- [ ] **6. Verify**: full `pytest` run, line count, review.

Verification command: `.venv/bin/pytest -q`, expected: all pass.
