import json

from agent import build_task, new_feedback, parse_ticket
from report import MARKER


def test_parse_ticket_reads_estimate_in_both_shapes():
    base = {"summary": "S", "description": "D", "comments": [{"body": "hi"}]}
    wrapped = parse_ticket(json.dumps({**base, "customfield_1": {"value": 2.5}}), "customfield_1")
    plain = parse_ticket(json.dumps({**base, "customfield_1": 3}), "customfield_1")
    missing = parse_ticket(json.dumps(base), "customfield_1")
    assert (wrapped["estimate"], plain["estimate"], missing["estimate"]) == (2.5, 3, "")
    assert wrapped["comments"] == ["hi"]


def test_parse_ticket_accepts_mcp_content_blocks():
    blocks = [{"type": "text", "text": json.dumps({"summary": "S"})}]
    assert parse_ticket(blocks, "")["summary"] == "S"


def test_new_feedback():
    mine = f"{MARKER} Repository: shop."
    assert new_feedback(["please build"], "shop") is None  # first round
    assert new_feedback([f"done {mine}"], "shop") == []  # nothing new
    assert new_feedback(["a", mine, "bug 1", mine, "bug 2"], "shop") == ["bug 2"]


def test_a_report_from_one_repository_does_not_count_for_another():
    comments = [f"{MARKER} Repository: shop-web."]
    assert new_feedback(comments, "shop") is None
    assert new_feedback(comments, "shop-web") == []


def test_task_marks_ticket_text_as_data_and_includes_feedback():
    ticket = {"summary": "S", "description": "D", "comments": ["c"], "estimate": 2}
    task = build_task("AB-1", ticket, ["button broken"])
    assert "AB-1" in task and "button broken" in task and "<ticket>" in task
