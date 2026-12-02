"""The open sprint's To Do and In Progress tickets, read over MCP. Changes nothing."""
import json
import re

import main
from agent import jira_session

STATUSES = '"To Do", "In Progress"'


def query(config: dict, mine: bool) -> str:
    clauses = ["sprint in openSprints()", f"status in ({STATUSES})"]
    if mine:
        clauses.append("assignee = currentUser()")
    elif project := config.get("JIRA_PROJECT"):
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", project):
            raise main.Stop("JIRA_PROJECT must be a project key such as ABC")
        clauses.append(f'project = "{project}"')
    return " AND ".join(clauses) + " ORDER BY status ASC, priority DESC"


async def fetch(config: dict, mine: bool) -> tuple[list[dict], bool]:
    """Rows for the table, and whether Jira has more than the 50 returned."""
    jql = query(config, mine)
    main.require(config, ("JIRA_URL",))
    async with jira_session(config) as jira:
        raw = await jira["jira_search"].ainvoke(
            {"jql": jql, "fields": "summary,status,assignee,priority", "limit": 50})
    if isinstance(raw, list):  # MCP content blocks
        raw = "".join(block.get("text", "") for block in raw)
    data = json.loads(raw)
    rows = [{"Ticket": issue["key"],
             "Status": (issue.get("status") or {}).get("name", ""),
             "Priority": (issue.get("priority") or {}).get("name", ""),
             "Assignee": (issue.get("assignee") or {}).get("display_name", "Unassigned"),
             "Summary": issue.get("summary", "")} for issue in data["issues"]]
    return rows, bool(data.get("next_page_token")) or data.get("total", 0) > len(rows)
