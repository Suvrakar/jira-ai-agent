# Dashboard: Design (approved 2026-12-02)

A local Streamlit page over the existing command line agent.

## Parts

| File | Job |
|---|---|
| `runner.py` | start `main.py` or `demo.py` as a child process, collect output, answer its two questions, stop it; split output into diff, tests, message; read history from the timesheet |
| `dashboard.py` | the page only |
| `.streamlit/config.toml` | listen on localhost, no usage statistics |

`main.py` is unchanged, so every safety check stays in one place.

## Page

- Inputs: ticket, repository (names from `.env`), dry run (on by default), demo mode.
- Buttons: Check Jira, Run agent, Stop (not offered after approval).
- Tabs: Progress, Changes, Tests, Message.
- Approval: Approve and Reject appear only while the agent is asking. Review
  minutes are entered beside Approve and sent when the agent asks for them.
- History: rows of `timesheet.xlsx` and a chart per ticket of estimate (hours,
  8-hour day) against logged hours.

## Rules

- One run at a time. The run is held by the server, so a page refresh keeps it.
- No setting values are shown on the page.

## Testing

`pytest` for `runner.py`, including a full demo run approved through it, and a
Streamlit `AppTest` run of the page in demo mode.

## Sprint panel (approved 2026-12-02)

Lists To Do and In Progress tickets of the open sprint, with a Mine / Team switch.
Clicking a row fills the ticket box. Read-only, loaded on request, up to 50 tickets.
Team is limited to `JIRA_PROJECT` when set. `sprint.py` does the search over MCP
(`jira_search`); the developing agent still gets no Jira tools.

## Model switch (approved 2026-12-02)

`MODEL=provider:name` goes to LangChain's `init_chat_model`; each provider has its
own key setting. `MODEL_<REPO>` overrides per repository. `demo.py --real` runs the
practice project with `MODEL_PRACTICE`, taking only model settings from `.env`.
