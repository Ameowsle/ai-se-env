# bingo

Generated with aise. This file is written from the project's artefacts after every step; edit the artefacts, not this file.

## What it is

What the developer asked for:

> We want Buzzword-Bingo Live: students play bingo with buzzwords during a lecture, in real time, on their phones.

## Start

Run these commands from this folder.

- Without Docker: `./deploy/run.sh`
- With Docker: `docker compose -f deploy/docker-compose.yml up --build`
- From the source: `PYTHONPATH=src python src/app/main.py`

## Tests

`PYTHONPATH=src python -m pytest -q tests`

Last run in aise: 69 passed, 0 failing, 69 in all.

## Requirements

Requirements verified: 24 of 25 (1 no test)

| Id | Priority | Status | Requirement |
|---|---|---|---|
| REQ-1 | must | verified | The system shall let a host open a new game for a lecture and receive a join code for that game. |
| REQ-2 | must | verified | The system shall let a player join an existing game by entering the join code and a nickname, without creating an account or logging in. |
| REQ-3 | must | verified | The game service shall reject a join request with an unknown, closed or finished join code and return a readable error message to the front … |
| REQ-4 | should | verified | The game service shall reject a nickname that is already used in the same game and return a readable error message to the front end. |
| REQ-5 | must | verified | The host shall select one topic when opening a game, and the game service shall obtain that topic's word list from the word-list service. |
| REQ-6 | must | verified | The word-list service shall serve the list of available topics and, per topic, its word list as JSON read from JSON files, and shall … |
| REQ-7 | must | verified | The game service shall generate for each joining player a random 5x5 card filled with words from the selected topic's word list, with a … |
| REQ-8 | should | verified | The game service shall not place the same word more than once on a single card. |
| REQ-9 | must | verified | The front end shall display the player's own card on the phone and shall let the player mark a word by tapping its square. A tap on an … |
| REQ-10 | must | verified | The game service shall record every mark per player on the server and shall reject a mark for a word that is not on that player's card. A … |
| REQ-11 | must | verified | The game service shall check bingos authoritatively, where a bingo is a completely marked row, column or diagonal of the player's card … |
| REQ-12 | must | verified | On the first verified bingo of a game, the game service shall declare that player the winner and end the round for all players. |
| REQ-13 | must | verified | Every player in the game shall see the winner's nickname on their phone within two seconds of the bingo being verified. |
| REQ-14 | should | verified | The game service shall maintain a leaderboard of bingos per game that lists the winning players in the order their bingos were verified. |
| REQ-15 | must | verified | The front end shall poll the game service once per second and update the player's card marks, the game status, the winner and the … |
| REQ-16 | should | verified | Each poll response shall contain the complete state the front end needs (player card, own marks, game status, winner, leaderboard) in a … |
| REQ-17 | must | verified | The front end shall be an HTML and JavaScript web app that runs in a mobile browser without installation and shows the 5x5 card without … |
| REQ-18 | must | no test | The game service shall expose its whole interface as an HTTP JSON API implemented using only the Python standard library. |
| REQ-19 | must | verified | The game service shall keep all game state in memory and shall require no database, so sessions, winners and statistics are not retained … |
| REQ-20 | must | verified | The system shall not depend on any external API key or LLM service, and LLM-generated cards are out of scope. |
| REQ-21 | must | verified | The game service shall support up to 200 players in one game and several games at the same time (default target: 5 parallel games and 1000 … |
| REQ-22 | should | verified | The game service shall answer each poll request within 500 ms at the target load. |
| REQ-23 | should | verified | The game service shall accept host-only actions (such as opening, starting and closing a game) only with the host token returned when the … |
| REQ-24 | should | verified | A player who reloads the page and re-enters the same join code and nickname shall receive the same card and marks as before. |
| REQ-25 | could | verified | A player shall be able to remove a mark again as long as no bingo has been declared for that player; removal shall happen only through this … |

The full text is in [requirements.md](requirements.md).

## Folders

- `requirements.md`: the requirements, numbered REQ-1, REQ-2, …
- `design/`: Mermaid diagrams (use cases, classes, sequences) and the design index
- `src/`: the code; every file names the requirements it implements in `# Implements:`
- `tests/`: pytest tests named `test_req_<n>_…` after the requirement they test
- `deploy/`: start script and Docker files
- `tickets/`: maintenance tickets with their impact analysis and diff
- `trace.json`: the trace from each requirement to design, code and tests
