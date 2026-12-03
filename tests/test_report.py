import asyncio

import pytest
from openpyxl import load_workbook

from report import (MARKER, add_timesheet_row, build_message, deliver, github_slug,
                    jira_time)


@pytest.mark.parametrize("minutes,expected", [(0, "1m"), (0.2, "1m"), (45, "45m"), (60, "1h"), (90.4, "1h 31m")])
def test_jira_time(minutes, expected):
    assert jira_time(minutes) == expected


def test_message_says_ready_for_qa_only_when_tests_pass():
    ok = build_message("AB-1", "Fix login", "Changed x", True, False, "feature/AB-1", "shop")
    again = build_message("AB-1", "Fix login", "Changed x", True, True, "feature/AB-1", "shop")
    bad = build_message("AB-1", "Fix login", "Changed x", False, False, "feature/AB-1", "shop")
    assert "ready for QA" in ok and "ready for retest" in again
    assert "TESTS FAILED" in bad and "ready for" not in bad
    assert all(MARKER in m for m in (ok, again, bad))


def test_timesheet_appends_rows(tmp_path):
    path = tmp_path / "timesheet.xlsx"
    add_timesheet_row(path, ["2026-12-02", "AB-1", 2, 3.0, 15, "passed"])
    add_timesheet_row(path, ["2026-12-03", "AB-2", "", 1.0, 5, "failed"])
    rows = list(load_workbook(path).active.values)
    assert rows[0][:3] == ("Date", "Ticket", "Estimate (man-days)")
    assert [r[1] for r in rows[1:]] == ["AB-1", "AB-2"]


def test_deliver_continues_after_a_failed_step():
    done = []

    async def good():
        done.append("good")

    def broken():
        raise RuntimeError("boom")

    results = asyncio.run(deliver([("Teams", broken), ("Excel", good)]))
    assert results == [("Teams", "boom"), ("Excel", "")]
    assert done == ["good"]


@pytest.mark.parametrize("url", [
    "https://github.com/acme/demo.git", "https://github.com/acme/demo",
    "https://user@github.com/acme/demo.git", "git@github.com:acme/demo.git",
    "ssh://git@github.com/acme/demo.git",
])
def test_github_slug(url):
    assert github_slug(url) == "acme/demo"


@pytest.mark.parametrize("url", ["", "https://gitlab.com/a/b.git", "https://github.com.evil.com/a/b", "/tmp/x"])
def test_github_slug_rejects_other_hosts(url):
    assert github_slug(url) is None
