"""The sprint list, through the real mcp-atlassian server and a local stand-in Jira."""
import asyncio
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import main
import sprint
from tests.test_main import setup  # noqa: F401  (fixture)

PAGE = str(Path(__file__).parent.parent / "dashboard.py")


def issue(key, status, person=None):
    return {"id": key[3:], "key": key, "fields": {
        "summary": f"do {key}", "status": {"name": status}, "priority": {"name": "High"},
        "assignee": {"displayName": person} if person else None}}


def test_lists_tickets(setup):
    config, world, *_ = setup
    world.sprint = [issue("AB-2", "To Do", "Dana"), issue("AB-3", "In Progress")]
    rows, more = asyncio.run(sprint.fetch(config, mine=True))
    assert rows == [
        {"Ticket": "AB-2", "Status": "To Do", "Priority": "High", "Assignee": "Dana", "Summary": "do AB-2"},
        {"Ticket": "AB-3", "Status": "In Progress", "Priority": "High", "Assignee": "Unassigned",
         "Summary": "do AB-3"}]
    assert not more
    assert "currentUser()" in world.jql[-1] and "openSprints()" in world.jql[-1]


def test_team_is_limited_to_the_project(setup):
    config, world, *_ = setup
    asyncio.run(sprint.fetch({**config, "JIRA_PROJECT": "AB"}, mine=False))
    assert 'project = "AB"' in world.jql[-1] and "currentUser" not in world.jql[-1]


def test_bad_project_key_is_refused():
    with pytest.raises(main.Stop):
        sprint.query({"JIRA_PROJECT": 'AB" OR project = "X'}, mine=False)


def test_page_loads_the_sprint(setup, monkeypatch):
    config, world, *_ = setup
    world.sprint = [issue("AB-2", "To Do")]
    monkeypatch.setattr(main, "load_config", lambda: config)
    page = AppTest.from_file(PAGE, default_timeout=90).run()
    next(b for b in page.button if b.label == "Load tickets").click().run()
    assert not page.exception and not page.error
    assert page.dataframe[0].value["Ticket"].tolist() == ["AB-2"]


def test_page_shows_what_is_missing(setup, monkeypatch):
    config, *_ = setup
    monkeypatch.setattr(main, "load_config", lambda: {"JIRA_URL": config["JIRA_URL"]})
    page = AppTest.from_file(PAGE, default_timeout=30).run()
    next(b for b in page.button if b.label == "Load tickets").click().run()
    assert "JIRA_API_TOKEN" in page.error[0].value
