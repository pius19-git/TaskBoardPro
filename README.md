# TaskBoard Pro — Backend walkthrough and README

This repository contains a lightweight Task Board backend (FastAPI) plus supporting test tooling and frontend design artifacts. The backend is implemented in `backend/server.py` and uses an in-memory store for tasks. This README gives a concise walkthrough of the code, how to run it, API reference, and recommended next steps.

## Contents

- `backend/server.py` — FastAPI application implementing task board REST API (in-memory storage).
- `backend/requirements.txt` — Python dependencies used during development.
- `backend_test.py` — standalone integration test script that calls the API endpoints.
- `frontend/` — front-end metadata and design tokens (CRA README, `components.json`, `design_guidelines.json`).
- `test_reports/iteration_1.json` — automated test report from a prior iteration.
- `test_result.md` — testing protocol and template (do-not-edit instructions section included).

---

## Quick summary

- The backend exposes a REST API under `/api` for managing tasks across multiple boards (`Work`, `Personal`, `Ideas`).
- Data is stored in-memory in `tasks_db` (dictionary). The server provides tasks CRUD, move, clear/undo, activity logs, analytics, metrics, and an AI-powered description endpoint.
- Undo operations are implemented using a short-lived `undo_cache` (5 second window).
- The AI endpoint integrates with an external LLM via `emergentintegrations.llm.chat` and requires an environment variable `EMERGENT_LLM_KEY`.

---

## Run locally (quick start)

1. Create a virtual environment and install dependencies (Windows PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

2. (Optional) Create a `.env` file next to `backend/server.py` or set environment variables:

- `EMERGENT_LLM_KEY` (required only if you want to use `/tasks/generate-description`)
- `CORS_ORIGINS` (comma-separated origins; defaults to `*` if not set)

3. Start the server:

```powershell
uvicorn backend.server:app --reload --host 0.0.0.0 --port 8000
```

4. Open `http://127.0.0.1:8000/api` to verify the root endpoint.

To run the bundled integration script against a local server, edit `backend_test.py` to use `TaskBoardAPITester(base_url="http://127.0.0.1:8000")` and run:

```powershell
python backend_test.py
```

---

## High-level architecture and data flows

- `tasks_db`: top-level in-memory dict mapping `board -> { task_id -> task_dict }`.
- `activity_log`: chronological list of activity objects (created, updated, moved, deleted, restored).
- `undo_cache`: stack-like list storing recent undoable operations with timestamps. The server keeps only items younger than 5 seconds when attempting an undo.
- `structured_logs`: list of structured log entries used by the `/logs` endpoint.
- `api_metrics`: simple in-memory metrics (total_requests, error_count, recent response times).

All API requests pass through a middleware that assigns a short `trace_id`, logs the request, measures duration, and updates metrics. Structured logs include that `trace_id` so they can be filtered.

---

## API reference (core endpoints)

Base path: `/api`

- `GET /api/` — basic API root: returns { message, version }

- `POST /api/tasks` — create a task
	- Request body: { title (required), description?, status?, priority?, category?, color?, board? }
	- Response: created Task object (includes id, createdAt, updatedAt)

- `GET /api/tasks` — list tasks
	- Optional query params: `board`, `search`, `status`, `priority`, `category`
	- Returns array of task objects matching filters

- `GET /api/tasks/{task_id}` — get a task by id

- `PUT /api/tasks/{task_id}` — update task (partial)
	- Request body: any of { title, description, status, priority, category, color }

- `DELETE /api/tasks/{task_id}` — delete a task
	- Deleted tasks are pushed into `undo_cache` for a short undo window

- `POST /api/tasks/{task_id}/move` — move task to another board
	- Request body: { target_board }

- `POST /api/tasks/undo-delete` — undo the most recent task deletion (within 5 seconds)

- `POST /api/boards/{board}/clear` — clear all tasks on a board (saves to undo cache)
- `POST /api/boards/{board}/undo-clear` — undo the most recent clear for a board (within 5 seconds)

- `POST /api/tasks/generate-description` — AI generate a concise task description
	- Request body: { title }
	- Requires `EMERGENT_LLM_KEY` environment key. Uses `emergentintegrations.llm.chat` with model designation `.with_model("openai","gpt-4o")` and returns { description }

- `GET /api/tasks/{task_id}/activity` — get activity timeline for a task

- `GET /api/analytics` — aggregated analytics: total tasks, by status/priority/category/board, completion_rate

- `GET /api/logs` — return structured logs; supports `error_only` and `trace_id` filters

- `GET /api/metrics` — returns simple metrics: total_requests, error_count, avg_response_time (ms), success_rate

- `GET /api/export` — export all tasks as JSON

Errors: endpoints raise HTTP exceptions with a structured `detail` containing `error` and `code` (see `ERROR_CODES` in `server.py`).

---

## Models (summary)

- Task: { id, title, description, status (TODO|IN_PROGRESS|DONE), priority (LOW|MEDIUM|HIGH), category, color, board, createdAt, updatedAt }
- Activity: { id, task_id, action, details, timestamp }

Note: `Task` is implemented as a Pydantic model in `backend/server.py`.

---

## Important implementation notes and edge cases

- Persistence: the app is in-memory. All data is lost on restart. For production use, replace `tasks_db` with a persistent store (SQLite/Postgres/Redis).
- Concurrency: `tasks_db` is not protected by cross-process/shared locks. Running multiple workers will lead to isolated state per worker. Use a shared DB in production.
- Undo semantics: undo only works for items in `undo_cache` younger than 5 seconds. The 5-second window is hard-coded; make it configurable if needed.
- AI description: requires `EMERGENT_LLM_KEY`. The server expects the LLM client to return plain text; improve parsing and error handling if you integrate other providers.
- Authentication: none is present. Add auth (API key / JWT) before exposing this API publicly.

---

## How to test

- Use `backend_test.py` as a quick integration tester. It calls the API endpoints in sequence, prints pass/fail output, and summarizes the test run.
- To test locally, change the `TaskBoardAPITester` `base_url` to `http://127.0.0.1:8000` and run the script.
- For unit tests, convert `backend_test.py` into pytest tests (the repo already contains `pytest` in requirements).

---

## Suggested small improvements (low-risk)

1. Make the undo window configurable via an env var (e.g., `UNDO_WINDOW_SECONDS`) instead of the fixed 5s value.
2. Replace in-memory `tasks_db` with a persistent store (SQLite for local dev; Postgres in production).
3. Add input validation with Enums for `status` and `priority`, and validate `color` hex format.
4. Add basic auth (API key or JWT middleware) and associate tasks with users.
5. Convert `backend_test.py` into pytest tests and add CI to run them.
6. Trim `requirements.txt` to only necessary packages for this service to speed installation.

---

## Where to look in the code

- `backend/server.py` — main implementation (start here).
- `backend/requirements.txt` — packages to install.
- `backend_test.py` — example integration test runner.
- `frontend/` — design tokens and component config (no runnable frontend source included here).

---

If you want, I can:

- convert `backend_test.py` into pytest tests and run them locally; or
- add a small `backend/README.md` file with environment variable examples; or
- make the undo window configurable and update the server code and tests.

Tell me which of the above you'd like next and I'll implement it.
