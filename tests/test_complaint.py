"""Unit tests for the Complaint Management Portal service layer
(complaint.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``complaint.DATA_FILE`` is pointed
at ``tmp_path``), so they never touch the real ``complaints.json``.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

import complaint


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(complaint, "DATA_FILE",
                        str(tmp_path / "complaints.json"))


def _submit(subject="Charged twice"):
    """Submit a standard billing complaint and return it."""
    return complaint.submit_complaint(
        "Ayesha Khan", "ayesha@example.com", "billing", subject,
        "My card was charged twice for order 1042.", priority="high")


def test_submit_complaint_defaults():
    """A new complaint is open, unassigned and dated today."""
    c = _submit()
    assert c["id"] == 1
    assert c["status"] == "open"
    assert c["assignee"] == ""
    assert c["comments"] == []
    assert c["submitted"] == date.today().isoformat()


def test_submit_complaint_rejects_bad_input():
    """Blank fields and unknown category/priority are refused."""
    with pytest.raises(complaint.ComplaintError, match="name is required"):
        complaint.submit_complaint("  ", "a@b.com", "billing", "S", "D")
    with pytest.raises(complaint.ComplaintError, match="contact"):
        complaint.submit_complaint("Ayesha", "", "billing", "S", "D")
    with pytest.raises(complaint.ComplaintError, match="Invalid category"):
        complaint.submit_complaint("Ayesha", "a@b.com", "aliens", "S", "D")
    with pytest.raises(complaint.ComplaintError, match="Subject"):
        complaint.submit_complaint("Ayesha", "a@b.com", "billing", "", "D")
    with pytest.raises(complaint.ComplaintError, match="Description"):
        complaint.submit_complaint("Ayesha", "a@b.com", "billing", "S", " ")
    with pytest.raises(complaint.ComplaintError, match="Invalid priority"):
        complaint.submit_complaint("Ayesha", "a@b.com", "billing", "S",
                                   "D", priority="critical")


def test_status_workflow_and_allowed_transitions():
    """Complaints move open -> in-progress -> resolved -> closed,
    and a closed complaint can only be reopened."""
    _submit()
    assert complaint.set_status(1, "in-progress")["status"] == "in-progress"
    resolved = complaint.set_status(1, "resolved")
    assert resolved["status"] == "resolved"
    assert resolved["resolved_on"] == date.today().isoformat()
    assert complaint.set_status(1, "closed")["status"] == "closed"
    # A closed complaint cannot jump to resolved.
    with pytest.raises(complaint.ComplaintError, match="Cannot move"):
        complaint.set_status(1, "resolved")
    reopened = complaint.set_status(1, "open")
    assert reopened["status"] == "open"
    assert reopened["resolved_on"] is None


def test_status_rejects_unknown_status_and_missing_complaint():
    """Unknown statuses and missing complaints are refused."""
    with pytest.raises(complaint.ComplaintError, match="Invalid status"):
        complaint.set_status(1, "waiting")
    _submit()
    with pytest.raises(complaint.ComplaintError, match="No complaint"):
        complaint.set_status(9, "resolved")


def test_assign_complaint():
    """Assigning stores the assignee's name."""
    _submit()
    assert complaint.assign_complaint(1, "Sara Support")["assignee"] \
        == "Sara Support"
    with pytest.raises(complaint.ComplaintError, match="Assignee"):
        complaint.assign_complaint(1, "   ")
    with pytest.raises(complaint.ComplaintError, match="No complaint"):
        complaint.assign_complaint(9, "Sara Support")


def test_add_comment_keeps_history():
    """Comments append to the complaint's history in order."""
    _submit()
    complaint.add_comment(1, "Sara Support", "Refund issued.")
    complaint.add_comment(1, "Ayesha Khan", "Thank you!")
    c = complaint.get_complaint(1)
    assert [m["text"] for m in c["comments"]] == ["Refund issued.",
                                                  "Thank you!"]
    assert c["comments"][0]["author"] == "Sara Support"
    with pytest.raises(complaint.ComplaintError, match="Comment text"):
        complaint.add_comment(1, "Sara", "   ")
    with pytest.raises(complaint.ComplaintError, match="No complaint"):
        complaint.add_comment(9, "Sara", "Hello")


def test_list_filters_and_badges():
    """Status/category filters work, and rows carry badge classes."""
    _submit()
    complaint.submit_complaint("Bilal", "b@b.com", "service", "Slow wifi",
                               "Wifi is slow.", priority="low")
    assert len(complaint.list_complaints(status="open")) == 2
    assert len(complaint.list_complaints(category="service")) == 1
    assert complaint.list_complaints(status="resolved") == []
    row = complaint.list_complaints()[0]
    assert row["status_badge"] == "red"
    assert row["priority_badge"] == "gray"  # the low-priority one is first
    with pytest.raises(complaint.ComplaintError, match="Invalid status"):
        complaint.list_complaints(status="weird")
    with pytest.raises(complaint.ComplaintError, match="Invalid category"):
        complaint.list_complaints(category="weird")


def test_stats_counts():
    """Stats count complaints per status plus the total."""
    _submit()
    complaint.submit_complaint("Bilal", "b@b.com", "service", "Slow wifi",
                               "Wifi is slow.")
    complaint.set_status(2, "resolved")
    stats = complaint.stats()
    assert stats == {"total": 2, "open": 1, "in-progress": 0,
                     "resolved": 1, "closed": 0, "unresolved": 1}


def test_load_complaints_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted complaints.json starts empty instead of crashing."""
    bad_file = tmp_path / "complaints.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(complaint, "DATA_FILE", str(bad_file))
    assert complaint.load_complaints() == []
    assert complaint.list_complaints() == []


def test_save_and_load_round_trip():
    """Saved complaints load back exactly."""
    _submit()
    stored = json.loads(open(complaint.DATA_FILE, encoding="utf-8").read())
    assert stored[0]["subject"] == "Charged twice"
    assert complaint.list_complaints()[0]["subject"] == "Charged twice"
