# Dashboard Implementation Plan

**Goal:** a browser page for the agent. Spec: `../specs/2026-12-02-dashboard-design.md`.

**Architecture:** the page drives `main.py` as a child process, so its checks stay in one place.

**Constraints:** very small code; `main.py` unchanged; localhost only; no setting values on screen.

- [ ] Task 1: install Streamlit, `pip check`, existing tests still pass.
- [ ] Task 2: `tests/test_runner.py` (fails first), then `runner.py`:
  `Run(args)` with `.output`, `.waiting()` -> `"approve"|"minutes"|None`, `.approve(minutes)`,
  `.reject()`, `.stop()`, `.running`, `.code`, `.approved`;
  `sections(output)` -> dict `progress, diff, tests, message`; `repo_names(config)`;
  `history(path)` -> list of dicts; `hours_by_ticket(rows)`.
  `demo.py` exits with the run's exit code.
- [ ] Task 3: `tests/test_dashboard.py` (Streamlit `AppTest`, fails first), then `dashboard.py`
  and `.streamlit/config.toml`.
- [ ] Task 4: README, `requirements.txt`; start the server, check it in a real browser.
