# wg-kasse

Generated with aise. This file is written from the project's artefacts after every step; edit the artefacts, not this file.

## What it is

What the developer asked for:

> We want a small web app for our flat share to track shared expenses: who paid what, who owes whom, and how to settle up.

## Start

Run these commands from this folder.

- Without Docker: `./deploy/run.sh`
- With Docker: `docker compose -f deploy/docker-compose.yml up --build`
- From the source: `PYTHONPATH=src python3 src/app/main.py`

## Tests

`PYTHONPATH=src python -m pytest -q tests`

Last run in aise: 108 passed, 0 failing, 108 in all.

## Requirements

Requirements verified: 27 of 27

| Id | Priority | Status | Requirement |
|---|---|---|---|
| REQ-1 | must | verified | The application runs locally as one Python 3 process that uses only the standard library (http.server, sqlite3, json, etc.); no third-party … |
| REQ-2 | must | verified | The server is started with a single command (e.g. `python3 server.py`) and listens on HTTP port 8000 by default; the port is overridable … |
| REQ-3 | must | verified | All data is persisted in a single SQLite database file whose path is configurable, defaulting to a file next to the server script; data … |
| REQ-4 | must | verified | On startup, if the database file or its tables do not exist, the server creates them automatically; the schema contains tables for members, … |
| REQ-5 | must | verified | The flat-share member list is stored in the database and seeded with 4 to 6 members on first start; member names are unique and non-empty. |
| REQ-6 | must | verified | There is no login, authentication or authorization; every page visitor has full access to all data. |
| REQ-7 | must | verified | The front end offers a name selector listing all members; the chosen name preselects the payer of a new expense and highlights that … |
| REQ-8 | must | verified | An expense consists of exactly: payer (one member), amount (positive, CHF, at most two decimals), description (non-empty text), date (ISO … |
| REQ-9 | must | verified | The payer of an expense must be included in that expense's participant list. |
| REQ-10 | must | verified | An expense amount is split equally among its participants; amounts are handled in integer Rappen, and any remainder of a division not … |
| REQ-11 | must | verified | The JSON HTTP API exposes endpoints at minimum: GET /api/members, GET /api/expenses, POST /api/expenses, DELETE /api/expenses/{id}, GET … |
| REQ-12 | must | verified | All API responses use JSON with `Content-Type: application/json`; errors return a JSON object with an `error` message and a matching HTTP … |
| REQ-13 | must | verified | POST /api/expenses validates payer, amount (positive, ≤ 2 decimals), non-empty description, valid date and non-empty participant subset, … |
| REQ-14 | must | verified | GET /api/expenses returns all stored expenses, newest first by date then creation order, each with id, payer, amount, description, date, … |
| REQ-15 | must | verified | DELETE /api/expenses/{id} removes the expense and its participant shares and returns 204; an unknown id returns 404. |
| REQ-16 | must | verified | Expenses cannot be edited: the server supports no PUT or PATCH operation on expenses and such requests return 405. |
| REQ-17 | must | verified | GET /api/balances returns, for every member, the net balance in Rappen equal to (amounts they paid) − (sum of their shares) + (settlements … |
| REQ-18 | must | verified | GET /api/settle-up returns a list of suggested transfers {from, to, amount} computed by a deterministic greedy matching of the largest … |
| REQ-19 | must | verified | POST /api/settlements records an actual repayment with payer member, recipient member, positive amount in Rappen and a date (defaulting to … |
| REQ-20 | must | verified | GET /api/settlements returns the recorded settlements newest first, and DELETE /api/settlements/{id} removes one and returns 204 (404 for … |
| REQ-21 | must | verified | The same server also serves the static front end: GET / returns the single-page app HTML, and its JavaScript and CSS are delivered by the … |
| REQ-22 | must | verified | The front end is plain HTML and JavaScript (no frameworks, no build step) and provides: an expense form (payer, amount, description, date, … |
| REQ-23 | must | verified | After creating or deleting an expense or settlement, the front end updates expenses, balances and settle-up suggestions by calling the API … |
| REQ-24 | must | verified | Deleting an expense or settlement in the front end requires an explicit confirmation, and a failed API call shows a visible error message … |
| REQ-25 | must | verified | All amounts are displayed in CHF with two decimals and a currency label (e.g. `12.50 CHF`); amounts are never displayed as raw Rappen. |
| REQ-26 | should | verified | The app remains responsive and correct with up to 10 members and several hundred expenses and settlements; no pagination, search or … |
| REQ-27 | should | verified | The server handles requests one at a time through a guarded SQLite connection, so concurrent requests from several flatmates cannot corrupt … |

The full text is in [requirements.md](requirements.md).

## Folders

- `requirements.md`: the requirements, numbered REQ-1, REQ-2, …
- `design/`: Mermaid diagrams (use cases, classes, sequences) and the design index
- `src/`: the code; every file names the requirements it implements in `# Implements:`
- `tests/`: pytest tests named `test_req_<n>_…` after the requirement they test
- `deploy/`: start script and Docker files
- `tickets/`: maintenance tickets with their impact analysis and diff
- `trace.json`: the trace from each requirement to design, code and tests
