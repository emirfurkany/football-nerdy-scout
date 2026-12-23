# Football Nerdy

**English** · [Türkçe](README.tr.md)

A football scouting tool: set minimum and maximum limits on dozens of statistics across 28 leagues and find the players nobody is talking about. Think of the player search in Football Manager, but for real players.

> **Status: work in progress.** The site runs locally on my computer, it is not published anywhere, and it is not finished. The interface is in Turkish. Some features are only partly reliable; the [known limits](#known-limits) section says which.

![Filter screen](docs/img/filter.png)

*Every player, team and number in the screenshots is made up by [`tools/demo.py`](tools/demo.py).*

## What it does

- **Search and filter** by league, position, age, minutes and any statistic: season total, per 90 minutes, percentile or rank.
- **Fair comparison:** a percentile compares a player with the same league, season and position, among players with at least 900 minutes. Players below that are still shown, with a warning.
- **Transparent rating (0-100):** position-specific weights, adjusted for minutes played and league strength. The profile shows how each point was earned.
- **Similar players, side-by-side comparison, watch lists with notes, tactics board and squad builder.**

| Player profile | Comparison |
| --- | --- |
| ![Profile](docs/img/profile.png) | ![Comparison](docs/img/compare.png) |

## How the data flows

```mermaid
flowchart LR
  A[API-Football] -->|daily request budget, job queue| B[Raw response archive]
  B --> C[Mapping to source-independent stat codes]
  C --> D[(Players, teams, seasons, stats)]
  D --> E[Search table: per 90, percentile, rank, rating]
  E --> F[FastAPI + web interface]
```

Raw responses are archived, so everything downstream can be rebuilt without spending new requests. The free API plan allows 100 requests a day, so the queue decides what to fetch next and carries on the following day.

On 23 December 2026 my local database held 7,535 players, 8,245 player-seasons and 106,585 stat values. Collection is still going: 27 of the 28 leagues have started, and several have only their first few teams.

## Data quality work

Most of the effort goes into checking the data, not displaying it.

| Problem found | What the pipeline does |
| --- | --- |
| After a transfer, the source sometimes copies the same season stats to both clubs | Detects the copy by comparing ten volume stats, keeps one row and leaves a note. Two genuinely different spells are added together |
| Empty value: is it zero or missing? | Counted as 0 only if the player played and the source provides that stat in that league. Otherwise it stays empty |
| Pass accuracy arrives sparse and inconsistent; two other fields never arrive | Shown as empty instead of a misleading number |
| The source gives only 4 positions | Positions are resolved to 7 from starting line-ups, matched by birth date and name. If there is no evidence, the broad group stays; nothing is guessed |
| Long squads are cut off by the free plan's page limit | Missing players are found through match squads and fetched one by one |
| Accents, Turkish letters and typos in names | Normalised search with typo tolerance |

## Known limits

- **Role labels are approximate.** Labels such as "ball-winning midfielder" need statistics I don't have, so they are estimated from the ones I do have. In a back-test on StatsBomb 2015/16 data, the main role matched for 81% of players. I then compared the labels of 1,508 current players with web sources, using AI-assisted research. For the 1,031 whose playing style was described, 64% matched, 28% matched partly and 8% contradicted. The app marks these labels as approximate.
- **Ages can be wrong,** because the source's age field is unreliable. Calculating age from the birth date is on the to-do list.
- **One season so far** (2024/25, or 2024 for calendar-year leagues). 2023 is next.
- Goalkeeper roles exist only for the five biggest leagues and need a data file that is not included here.

## Try it

Requires Python 3.12 or newer. The demo needs no API key and uses made-up data:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python tools/demo.py                 # Windows: .venv\Scripts\python
```

Then open http://127.0.0.1:8000. For real data, copy `.env.example` to `.env`, add your own API-Football key, and follow the [detailed documentation](docs/detay.md) (in Turkish).

Tests: `.venv/bin/python -m pytest`. A few are skipped because they need the data files that are not included.

**Stack:** Python, SQLAlchemy, SQLite, FastAPI, plain HTML/CSS/JavaScript, pytest.

## Data sources

This repository contains code only, not the collected data.

- [API-Football](https://www.api-football.com/): player and match statistics, fetched with your own key.
- [StatsBomb Open Data](https://github.com/statsbomb/open-data): the role estimation formulas were fitted on the 2015/16 season. Only the resulting coefficients are included.
- [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets): starting positions. Not included; the script that builds the file is.
- FBref / Opta goalkeeper measurements: used only in local experiments. Not included, and to be replaced with a licensed source before any public launch.

See [`fn/data/README.md`](fn/data/README.md) for how the missing files are produced.

## How it was built

I set the product goals, the rules and the data decisions; the code was written with Claude Code, an AI coding assistant.
