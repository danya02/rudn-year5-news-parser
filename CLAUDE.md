# News Corpus — Project Overview

This is a Russian-language news scraping and content extraction pipeline for vaccination-related articles, with a web UI for managing the corpus.

## Architecture

**Backend:** Python 3, Sanic (async), aiosqlite, aiohttp, trafilatura
**Frontend:** Quasar CLI v2 + Vue 3 + TypeScript (in `frontend/`)
**Database:** Single SQLite file `corpus.db` (WAL mode, foreign keys ON)

### Running

```bash
# Backend
python server.py           # listens on :8000
# (uses Pipenv for dependencies)

# Frontend (dev)
cd frontend
npx quasar dev                 # listens on :9000, proxies /api → :8000
```

## Database Schema

Single `corpus.db` with four tables:

- **urls** — source URLs with user-defined `category` (replaces hardcoded pre/during/post)
- **downloads** — raw HTML fetched from a URL, tagged with `mode` (what method the download was performed, e.g. "direct", "playwright")
- **parses** — extracted text + metadata from a download, tagged with `mode` (what engine was used for parsing e.g. "trafilatura")
- **keywords** — per-category weighted keywords used for scoring

Every entity (url, download, parse) has three validity fields:
- `validity_score` REAL — composite float (own reasons + children); positive = likely valid, negative = suspect
- `validity_reason` TEXT — JSON array of own `{text, score, kind}` objects (NOT children's scores)
- `human_valid` BOOLEAN NULL — set only by the user, never overwritten by the system

Score rollup chain: parse scores → download composite → url composite (weighted sum of its dependents).

## Pipeline

`pipeline/score.py` — computes validity scores; called inline after each download/parse
`pipeline/fetch.py` — async downloader using `aiohttp` + `asyncio.Semaphore(20)`
`pipeline/parse.py` — runs `trafilatura` in a `ThreadPoolExecutor`; stores `text` and `metadata` (all other fields) separately

Jobs are parameterized with `mode` + `max_score` (default 0.0). Each job selects entities where `validity_score <= max_score AND (human_valid IS NULL OR human_valid = 1)`.

## API (server.py)

```
GET  /api/stats
GET  /api/categories          — distinct categories from urls table
GET  /api/urls                — paginated; ?page=&page_size=&category=
POST /api/urls                — bulk add {urls: [...], category: "..."}
PATCH /api/urls/<id>          — set human_valid
GET  /api/articles            — paginated parses; ?page=&page_size=&category=&search=
GET  /api/articles/<id>
PATCH /api/articles/<id>      — set human_valid
POST /api/jobs/download       — {mode, max_score}
POST /api/jobs/parse          — {mode, max_score}
GET  /api/jobs
GET  /api/jobs/<id>
GET  /api/keywords            — ?category= filter
POST /api/keywords            — {category, keyword, score}
PATCH /api/keywords/<id>      — {score}
DELETE /api/keywords/<id>
```

## Frontend Pages

- `/` — Dashboard: stats cards, pipeline run controls (download/parse), live-polling job list
- `/urls` — Bulk URL upload + paginated table with human_valid thumbs
- `/articles` — Search/filter + paginated table, click row → detail
- `/articles/:id` — Full article text, validity reasons, human_valid controls
- `/keywords` — Add keywords with float scores, inline score editing (QPopupEdit), delete

`src/api.ts` contains all typed API helpers and interfaces.

## Key Decisions

- No ORM — raw SQL via aiosqlite (because queries are either simple, or would only be written in SQL, can revisit later)
- No separate validate job — scoring runs inline after each fetch/parse
- Concurrent jobs are allowed
- `legacy/` directory contains the original non-async scripts (kept for reference)

## Miscellaneous info

- Allowed to make breaking changes to the database. Fetching the articles again is fast enough.
- If in doubt, prefer asking the user for help instead of using tools to investigate project status. The user can sometimes do it faster and more directly.
- Try to avoid using too many tool calls or thoughts, and ask the user if you need help. The user often runs out of usage quota, and would like to be more involved in the project.