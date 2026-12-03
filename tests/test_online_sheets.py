"""Time rows to Excel Online (Power Automate) and Google Sheets (Apps Script)."""
import pytest

import report
from tests.test_main import run, setup  # noqa: F401  (fixture)

ROW = ["2026-12-03", "AB-1", 2.0, 3.0, 10.0, "passed"]


def test_approved_run_sends_the_row_to_both(setup):
    config, world, root, sheet = setup
    base = config["JIRA_URL"]
    config |= {"EXCEL_WEBHOOK_URL": f"{base}/excel", "GSHEET_WEBHOOK_URL": f"{base}/gsheet"}
    assert run(config, ["y", "10"]) == 0
    for received in (world.excel, world.gsheet):
        assert len(received) == 1
        assert received[0]["ticket"] == "AB-1" and received[0]["review_minutes"] == 10.0
        assert list(received[0]) == ["date", "ticket", "estimate_man_days", "agent_minutes",
                                     "review_minutes", "tests"]
    assert sheet.exists()  # the local file is still written


def test_nothing_goes_out_on_a_dry_run(setup):
    config, world, *_ = setup
    config |= {"EXCEL_WEBHOOK_URL": f"{config['JIRA_URL']}/excel"}
    assert run(config, dry_run=True) == 0
    assert world.excel == []


def test_google_must_confirm_the_row(setup):
    config, world, *_ = setup
    world.gsheet_reply = {}  # for example a sign-in page instead of the script
    with pytest.raises(RuntimeError, match="did not confirm"):
        report.send_row(f"{config['JIRA_URL']}/gsheet", ROW, "Google Sheets", confirm=True)


@pytest.mark.parametrize("send", [
    lambda url: report.send_row(url, ROW, "Excel Online"),
    lambda url: report.send_teams(url, "hello")])
def test_errors_never_show_the_secret_address(send):
    with pytest.raises(RuntimeError) as caught:
        send("http://127.0.0.1:1/hook?sig=TOPSECRET")
    assert "TOPSECRET" not in str(caught.value) and caught.value.__suppress_context__
