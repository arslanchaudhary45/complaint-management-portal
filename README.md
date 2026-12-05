# Complaint Management Portal

Submit complaints and track their resolution status. Customers submit complaints, staff assign them, update their status and keep a running comment history until the complaint is resolved and closed.

## Web app

```bash
cd complaint-management-portal
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app covers everything the CLI does: submit complaints, filter by status or category, open a complaint to assign it, change its status or add a comment. Set the `PORT` environment variable to run on a different port.

## Setup

```bash
cd complaint-management-portal
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Requirements

- Python 3.12+
- Flask (for the web app only; see `requirements.txt`)

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `complaint.py`: complaint submission, status transitions (including disallowed ones), assignment, comments, filters and validation errors.

## Architecture

- `complaint.py` — the service layer: rules, validation and storage (typed functions, `ComplaintError` on bad input). The `cmd_*` functions at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input and call the service. No domain rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design system (same layout, colors and components as the other projects).
- `complaints.json` — the data file (created on first use; shipped with a small amount of clearly-marked demo data).

## Command line

```bash
cd complaint-management-portal
python3 complaint.py --help
```

## Commands

```bash
python3 complaint.py submit "Ayesha Khan" ayesha@example.com --category billing "Charged twice" "My card was charged twice for order 1042." --priority high
```

```bash
python3 complaint.py list --status open
```

```bash
python3 complaint.py show 1
```

```bash
python3 complaint.py assign 1 "Sara Support"
```

```bash
python3 complaint.py status 1 in-progress
```

```bash
python3 complaint.py comment 1 "Sara Support" "Refund issued, waiting for bank confirmation."
```

```bash
python3 complaint.py status 1 resolved
```

```bash
python3 complaint.py stats
```

## Data

Complaints are saved in `complaints.json` in this folder. Each complaint has an id, submitter name and contact, category, subject, description, priority, status (`open`, `in-progress`, `resolved` or `closed`), assignee, submission date and a list of comments.
