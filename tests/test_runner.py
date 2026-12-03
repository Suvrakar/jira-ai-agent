"""The dashboard's engine, driving real child processes."""
import sys
import time

import runner
from report import add_timesheet_row

ASKING = """
answer = input("Approve: commit, send and log time? [y/N] ")
if answer == "y":
    print("minutes were", input("Your review time in minutes: "))
else:
    print("Rejected.")
    raise SystemExit(1)
"""


def wait(condition, seconds=60):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.05)


def start(code):
    return runner.Run([sys.executable, "-u", "-c", code])


def test_approve_sends_yes_then_the_minutes():
    run = start(ASKING)
    wait(lambda: run.waiting() == "approve")
    run.approve(15)
    wait(lambda: not run.running)
    assert "minutes were 15" in run.output and run.code == 0 and run.approved


def test_reject():
    run = start(ASKING)
    wait(lambda: run.waiting() == "approve")
    run.reject()
    wait(lambda: not run.running)
    assert "Rejected." in run.output and run.code == 1 and not run.approved


def test_nothing_is_sent_unless_the_run_is_asking():
    run = start("import time; print('working'); time.sleep(30)")
    wait(lambda: "working" in run.output)
    assert run.waiting() is None
    run.approve(5)
    assert not run.approved
    run.stop()
    wait(lambda: not run.running)


def test_stop_also_ends_the_test_processes():
    run = start("import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; time.sleep(60)'])")
    time.sleep(0.5)
    run.stop()
    wait(lambda: not run.running, 10)  # the grandchild holds the output pipe open


def test_sections():
    output = ("AB-1: add\nAgent is working...\n\n--- DIFF ---\n-a\n+b\n\n--- TESTS: FAILED ---\nboom\n"
              "--- MESSAGE ---\nhello\n\nApprove: commit? [y/N] y\nOK      Commit on feature/AB-1\n")
    parts = runner.sections(output)
    assert parts["diff"] == "-a\n+b"
    assert parts["tests"] == "FAILED\nboom"
    assert parts["message"] == "hello"
    assert "Agent is working" in parts["progress"] and "OK      Commit" in parts["progress"]
    assert "+b" not in parts["progress"]
    assert runner.sections("working\n") == {"progress": "working", "diff": "", "tests": "", "message": ""}


def test_repo_names():
    config = {"REPO_PATH": "/x", "REPO_PATH_SHOP": "/a", "REPO_PATH_SHOP_WEB": "/b"}
    assert runner.repo_names(config) == ["shop", "shop-web"]
    assert runner.repo_names({"REPO_PATH": "/x"}) == []


def test_history_and_hours(tmp_path):
    sheet = tmp_path / "t.xlsx"
    assert runner.history(sheet) == []
    add_timesheet_row(sheet, ["2026-12-01", "AB-1", 2.0, 20.0, 10.0, "failed"])
    add_timesheet_row(sheet, ["2026-12-02", "AB-1", 2.0, 20.0, 10.0, "passed"])
    add_timesheet_row(sheet, ["2026-12-02", "AB-2", "", 6.0, 0.0, "passed"])
    rows = runner.history(sheet)
    assert len(rows) == 3 and rows[0]["Ticket"] == "AB-1"
    assert runner.hours_by_ticket(rows) == [
        {"Ticket": "AB-1", "Estimate": 16.0, "Logged": 1.0},
        {"Ticket": "AB-2", "Estimate": 0.0, "Logged": 0.1}]


def test_full_demo_run_can_be_approved():
    run = runner.Run(runner.command(demo=True))
    wait(lambda: run.waiting() == "approve" or not run.running)
    parts = runner.sections(run.output)
    assert "return a + b" in parts["diff"] and parts["tests"].startswith("PASSED")
    run.approve(10)
    wait(lambda: not run.running)
    assert run.code == 0, run.output
    assert "TEAMS CHANNEL RECEIVED" in run.output
    assert "Excel Online row" in run.output and "Google Sheets row" in run.output


def test_demo_rejection_is_reported_as_failure():
    run = runner.Run(runner.command(demo=True))
    wait(lambda: run.waiting() == "approve" or not run.running)
    run.reject()
    wait(lambda: not run.running)
    assert run.code == 1


def test_command():
    assert runner.command("AB-1", "shop", dry_run=True)[2:] == [
        "main.py", "AB-1", "--repo", "shop", "--dry-run"]
    assert runner.command("AB-1", check=True)[2:] == ["main.py", "AB-1", "--check"]
    assert runner.command(demo=True)[2:] == ["demo.py"]


def test_practice_command():
    assert runner.command(demo=True, real=True)[2:] == ["demo.py", "--real"]
