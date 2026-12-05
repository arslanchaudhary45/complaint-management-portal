#!/usr/bin/env python3
"""Complaint Management Portal — submit complaints and track their
resolution status.

Architecture
------------
This module is the **service layer**: pure functions that own the data
and the rules (``load_complaints`` / ``save_complaints`` plus
``submit_complaint``, ``assign_complaint``, ``set_status`` and
``add_comment``). They raise :class:`ComplaintError` on bad input or a
missing complaint instead of printing or exiting, so the
command-line app and the Flask web app (``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print the
results. ``app.py`` does the same for HTTP requests.

Complaints move through ``open`` -> ``in-progress`` -> ``resolved``
-> ``closed`` (a closed complaint can be reopened to ``open``).
Comments keep a running resolution history on each complaint.

Data is stored in ``complaints.json`` next to this file.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "complaints.json")

CATEGORIES = ("billing", "service", "product", "delivery", "other")
PRIORITIES = ("low", "medium", "high", "urgent")
STATUSES = ("open", "in-progress", "resolved", "closed")
# Allowed next statuses for each current status.
ALLOWED_TRANSITIONS = {
    "open": ("in-progress", "resolved", "closed"),
    "in-progress": ("resolved", "closed", "open"),
    "resolved": ("closed", "open"),
    "closed": ("open",),
}


class ComplaintError(ValueError):
    """Raised when a complaint operation is invalid (bad input, missing complaint)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_complaints() -> list[dict]:
    """Load all complaints from :data:`DATA_FILE`.

    Returns an empty list when the file does not exist yet, and also
    when it is corrupted (a warning is printed to stderr in that case).
    """
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {DATA_FILE} is corrupted; starting with an "
                  "empty list.", file=sys.stderr)
            return []
    return data if isinstance(data, list) else []


def save_complaints(complaints: list[dict]) -> None:
    """Persist ``complaints`` to :data:`DATA_FILE` as indented JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(complaints, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O)
# ---------------------------------------------------------------------------

def next_id(complaints: list[dict]) -> int:
    """Return the next free complaint id."""
    return max((c["id"] for c in complaints), default=0) + 1


def find_complaint(complaints: list[dict], complaint_id: int) -> dict | None:
    """Return the complaint with ``complaint_id``, or ``None``."""
    for complaint in complaints:
        if complaint["id"] == complaint_id:
            return complaint
    return None


def status_badge(status: str) -> str:
    """Return the CSS badge class for a complaint ``status``."""
    return {"open": "red", "in-progress": "amber", "resolved": "green",
            "closed": "gray"}.get(status, "gray")


def priority_badge(priority: str) -> str:
    """Return the CSS badge class for a complaint ``priority``."""
    return {"low": "gray", "medium": "indigo", "high": "amber",
            "urgent": "red"}.get(priority, "gray")


# ---------------------------------------------------------------------------
# Service operations
# ---------------------------------------------------------------------------

def submit_complaint(name: str, contact: str, category: str,
                     subject: str, description: str,
                     priority: str = "medium") -> dict:
    """Submit a complaint, persist it and return it.

    Raises :class:`ComplaintError` when the name, contact, subject or
    description is blank, or the category/priority is unknown.
    """
    name, contact = name.strip(), contact.strip()
    subject, description = subject.strip(), description.strip()
    if not name:
        raise ComplaintError("Your name is required.")
    if not contact:
        raise ComplaintError("A contact (email or phone) is required.")
    if category not in CATEGORIES:
        raise ComplaintError(f"Invalid category {category!r}: expected one "
                             f"of {', '.join(CATEGORIES)}.")
    if not subject:
        raise ComplaintError("Subject is required.")
    if not description:
        raise ComplaintError("Description is required.")
    if priority not in PRIORITIES:
        raise ComplaintError(f"Invalid priority {priority!r}: expected one "
                             f"of {', '.join(PRIORITIES)}.")
    complaints = load_complaints()
    complaint = {
        "id": next_id(complaints),
        "name": name,
        "contact": contact,
        "category": category,
        "subject": subject,
        "description": description,
        "priority": priority,
        "status": "open",
        "assignee": "",
        "submitted": date.today().isoformat(),
        "resolved_on": None,
        "comments": [],
    }
    complaints.append(complaint)
    save_complaints(complaints)
    return complaint


def _get_complaint(complaint_id: int) -> tuple[list[dict], dict]:
    """Load the store and return ``(complaints, complaint)``.

    Raises :class:`ComplaintError` when the complaint is missing.
    """
    complaints = load_complaints()
    complaint = find_complaint(complaints, complaint_id)
    if complaint is None:
        raise ComplaintError(f"No complaint with id {complaint_id}.")
    return complaints, complaint


def assign_complaint(complaint_id: int, assignee: str) -> dict:
    """Assign a complaint to a staff member and return it.

    Raises :class:`ComplaintError` on a missing complaint or a blank
    assignee name.
    """
    assignee = assignee.strip()
    if not assignee:
        raise ComplaintError("Assignee name is required.")
    complaints, complaint = _get_complaint(complaint_id)
    complaint["assignee"] = assignee
    save_complaints(complaints)
    return complaint


def set_status(complaint_id: int, new_status: str) -> dict:
    """Move a complaint to ``new_status`` and return it.

    Only the transitions in :data:`ALLOWED_TRANSITIONS` are allowed
    (e.g. a closed complaint can only be reopened). Resolving stamps
    today's date; reopening clears it. Raises
    :class:`ComplaintError` on a missing complaint, an unknown status,
    or a disallowed transition.
    """
    if new_status not in STATUSES:
        raise ComplaintError(f"Invalid status {new_status!r}: expected one "
                             f"of {', '.join(STATUSES)}.")
    complaints, complaint = _get_complaint(complaint_id)
    current = complaint["status"]
    if new_status != current and new_status not in ALLOWED_TRANSITIONS[current]:
        raise ComplaintError(
            f"Cannot move complaint [{complaint_id}] from {current!r} to "
            f"{new_status!r}.")
    complaint["status"] = new_status
    if new_status == "resolved":
        complaint["resolved_on"] = date.today().isoformat()
    elif new_status == "open":
        complaint["resolved_on"] = None
    save_complaints(complaints)
    return complaint


def add_comment(complaint_id: int, author: str, text: str) -> dict:
    """Add a comment to a complaint's resolution history and return it.

    Raises :class:`ComplaintError` on a missing complaint or blank
    author/text.
    """
    author, text = author.strip(), text.strip()
    if not author:
        raise ComplaintError("Comment author is required.")
    if not text:
        raise ComplaintError("Comment text is required.")
    complaints, complaint = _get_complaint(complaint_id)
    comment = {
        "author": author,
        "text": text,
        "date": date.today().isoformat(),
    }
    complaint["comments"].append(comment)
    save_complaints(complaints)
    return comment


def list_complaints(status: str | None = None,
                    category: str | None = None) -> list[dict]:
    """Return complaints (optionally filtered by status/category),
    newest first, each decorated with badge classes."""
    if status is not None and status not in STATUSES:
        raise ComplaintError(f"Invalid status {status!r}: expected one of "
                             f"{', '.join(STATUSES)}.")
    if category is not None and category not in CATEGORIES:
        raise ComplaintError(f"Invalid category {category!r}: expected one "
                             f"of {', '.join(CATEGORIES)}.")
    rows = load_complaints()
    if status is not None:
        rows = [c for c in rows if c["status"] == status]
    if category is not None:
        rows = [c for c in rows if c["category"] == category]
    rows.sort(key=lambda c: c["id"], reverse=True)
    return [{**c, "status_badge": status_badge(c["status"]),
             "priority_badge": priority_badge(c["priority"])} for c in rows]


def get_complaint(complaint_id: int) -> dict:
    """Return one complaint, decorated with badge classes.

    Raises :class:`ComplaintError` when the complaint is missing.
    """
    _complaints, complaint = _get_complaint(complaint_id)
    return {**complaint,
            "status_badge": status_badge(complaint["status"]),
            "priority_badge": priority_badge(complaint["priority"])}


def stats() -> dict:
    """Return dashboard counts per status plus the total."""
    complaints = load_complaints()
    counts = {s: sum(1 for c in complaints if c["status"] == s)
              for s in STATUSES}
    counts["total"] = len(complaints)
    counts["unresolved"] = counts["open"] + counts["in-progress"]
    return counts


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def _err(exc: ComplaintError) -> int:
    """Print a service error to stderr and return exit code 1."""
    print(f"Error: {exc}", file=sys.stderr)
    return 1


def cmd_submit(args: argparse.Namespace) -> int:
    """Submit a complaint from parsed CLI arguments."""
    try:
        complaint = submit_complaint(args.name, args.contact, args.category,
                                     args.subject, args.description,
                                     args.priority)
    except ComplaintError as exc:
        return _err(exc)
    print(f"Submitted complaint [{complaint['id']}] {complaint['subject']!r} "
          f"({complaint['category']}, priority {complaint['priority']}). "
          f"Track it with id {complaint['id']}.")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List complaints from parsed CLI arguments."""
    try:
        rows = list_complaints(args.status, args.category)
    except ComplaintError as exc:
        return _err(exc)
    if not rows:
        print("No complaints found.")
        return 0
    for c in rows:
        print(f"[{c['id']}] {c['subject']} — {c['name']} "
              f"({c['category']}, {c['priority']}) [{c['status']}]"
              + (f" — assigned to {c['assignee']}" if c["assignee"] else "")
              + f" — submitted {c['submitted']}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    """Show one complaint from parsed CLI arguments."""
    try:
        c = get_complaint(args.id)
    except ComplaintError as exc:
        return _err(exc)
    print(f"[{c['id']}] {c['subject']}")
    print(f"    From: {c['name']} ({c['contact']})")
    print(f"    Category: {c['category']} | Priority: {c['priority']} | "
          f"Status: {c['status']}")
    print(f"    Assignee: {c['assignee'] or '-'} | Submitted: "
          f"{c['submitted']}"
          + (f" | Resolved: {c['resolved_on']}" if c["resolved_on"] else ""))
    print(f"    {c['description']}")
    for comment in c["comments"]:
        print(f"    [{comment['date']}] {comment['author']}: "
              f"{comment['text']}")
    return 0


def cmd_assign(args: argparse.Namespace) -> int:
    """Assign a complaint from parsed CLI arguments."""
    try:
        complaint = assign_complaint(args.id, args.assignee)
    except ComplaintError as exc:
        return _err(exc)
    print(f"Assigned complaint [{complaint['id']}] to "
          f"{complaint['assignee']}.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Change a complaint's status from parsed CLI arguments."""
    try:
        complaint = set_status(args.id, args.status)
    except ComplaintError as exc:
        return _err(exc)
    print(f"Complaint [{complaint['id']}] is now {complaint['status']}.")
    return 0


def cmd_comment(args: argparse.Namespace) -> int:
    """Add a comment from parsed CLI arguments."""
    try:
        add_comment(args.id, args.author, args.text)
    except ComplaintError as exc:
        return _err(exc)
    print(f"Added a comment to complaint [{args.id}].")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Show dashboard statistics from parsed CLI arguments."""
    s = stats()
    print(f"Total: {s['total']} | Open: {s['open']} | In progress: "
          f"{s['in-progress']} | Resolved: {s['resolved']} | Closed: "
          f"{s['closed']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="complaint.py",
        description="Complaint Management Portal — submit complaints and "
                    "track their resolution status.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("submit", help="Submit a complaint.")
    p.add_argument("name", help="Your full name.")
    p.add_argument("contact", help="Email or phone number.")
    p.add_argument("--category", choices=CATEGORIES, default="other",
                   help="Category (default: other).")
    p.add_argument("subject", help="Short subject line.")
    p.add_argument("description", help="What went wrong, in detail.")
    p.add_argument("--priority", choices=PRIORITIES, default="medium",
                   help="Priority (default: medium).")
    p.set_defaults(func=cmd_submit)

    p = sub.add_parser("list", help="List complaints.")
    p.add_argument("--status", choices=STATUSES, help="Filter by status.")
    p.add_argument("--category", choices=CATEGORIES,
                   help="Filter by category.")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="Show one complaint in detail.")
    p.add_argument("id", type=int, help="Complaint id.")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("assign", help="Assign a complaint to someone.")
    p.add_argument("id", type=int, help="Complaint id.")
    p.add_argument("assignee", help="Staff member's name.")
    p.set_defaults(func=cmd_assign)

    p = sub.add_parser("status", help="Change a complaint's status.")
    p.add_argument("id", type=int, help="Complaint id.")
    p.add_argument("status", choices=STATUSES, help="New status.")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("comment", help="Add a comment to a complaint.")
    p.add_argument("id", type=int, help="Complaint id.")
    p.add_argument("author", help="Your name.")
    p.add_argument("text", help="Comment text.")
    p.set_defaults(func=cmd_comment)

    p = sub.add_parser("stats", help="Show dashboard statistics.")
    p.set_defaults(func=cmd_stats)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
