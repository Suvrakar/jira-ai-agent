"""The page itself, in demo mode, with Streamlit's test driver."""
import time
from pathlib import Path

from streamlit.testing.v1 import AppTest

PAGE = str(Path(__file__).parent.parent / "dashboard.py")


def until(page, condition, seconds=60):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, [e.value for e in page.code]
        time.sleep(0.2)
        page.run()


def button(page, label):
    return next((b for b in page.button if b.label == label), None)


def test_demo_run_is_approved_from_the_page(monkeypatch, tmp_path):
    monkeypatch.setenv("TIMESHEET", str(tmp_path / "none.xlsx"))
    page = AppTest.from_file(PAGE, default_timeout=30).run()
    assert not page.exception and button(page, "Approve") is None
    page.toggle[0].set_value(True).run()
    button(page, "Run agent").click().run()
    until(page, lambda: button(page, "Approve"))
    assert any("return a + b" in c.value for c in page.code)
    assert "push to acme/demo" in page.warning[0].value
    assert button(page, "Run agent").disabled
    button(page, "Approve").click().run()
    until(page, lambda: page.success)
    assert any("TEAMS CHANNEL RECEIVED" in c.value for c in page.code)
    assert button(page, "Approve") is None and not button(page, "Run agent").disabled
