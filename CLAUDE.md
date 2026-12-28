# ResolveAI

Agentic IT support platform. An agent answers IT requests by choosing tools that act on simulated enterprise systems, then resolves or escalates. Prefer small, plain code that is easy to explain over clever or generic code.

## Requirements
- Python 3.12+ (checked on 3.13), FastAPI, SQLAlchemy, SQLite. React frontend in Phase 5.
- All data is synthetic. Emails use the reserved `.example` domain.
- Works without an API key: `LLM_MODE=mock` is the default. Live mode must fail at startup if credentials are missing.
- At least 15 evaluation scenarios by Phase 7.

## Working rules
- Extend the existing code. Do not rebuild it or overwrite working code without need.
- Ask before destructive operations or changing anything outside this workspace.
- Run the full test suite after each change. Explain changes in plain terms.
- Do one phase at a time, then update this file, `README.md` and `docs/ARCHITECTURE.md`.

## Commands (from `backend/`, PowerShell)
```powershell
# The owner's PowerShell blocks Activate.ps1, so call the venv's Python directly.
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m app.db.seed            # refuses if data exists
.venv\Scripts\python.exe -m app.db.seed --reset    # deletes all data in the configured database
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
# Score the agent. Never add --live without asking: it is billed.
.venv\Scripts\python.exe ..\evals\run.py
# From frontend/. Plain npm is blocked by the same PowerShell setting.
npm.cmd install
npm.cmd test
npm.cmd run build
```

## Architecture
Diagrams and decisions are in `docs/ARCHITECTURE.md`. Rules that must not be broken:
- The model proposes, the backend decides. Every tool call goes through one policy gate and gets one audit row.
- Identity comes from the session, never from model arguments or ticket text.
- The agent can request an unlock but never perform or approve one.
- Mock and live LLMs share the same loop, gate and tools.
- Conversation history is append-only. Editing earlier messages breaks Claude's signed thinking blocks.
- State rules are database constraints (`app/db/models.py`). Permission rules, such as "only a technician may approve", belong in the policy gate.

| Path in `backend/` | Purpose |
|---|---|
| `app/config.py` | Typed settings from the repo-root `.env` |
| `app/main.py` | FastAPI app factory; refuses to start on an unseeded database |
| `app/api/deps.py`, `routes.py` | Session cookie, current user, endpoints |
| `app/tools/gate.py` | `run_tool`: the only way to run a tool |
| `app/tools/policy.py` | Permission checks |
| `app/tools/registry.py` | The 8 tools and their arguments |
| `app/db/session.py` | Engine, session factory, foreign keys, path anchoring |
| `app/db/models.py` | 10 tables and their constraints |
| `app/db/seed.py`, `seed_data.py` | Repeatable synthetic company |
| `app/approvals.py` | Technician decisions; never expose this to the agent |
| `app/security.py` | Headers, body limit, rate limiter |
| `app/agent/loop.py` | `run_turn`: system prompt, tool loop, step limit |
| `app/agent/llm.py` | LLM interface and the live Claude adapter |
| `app/agent/mock.py` | Keyword-scripted LLM for offline demos and tests |

`Dockerfile` and `compose.yaml` run everything in one container.

`evals/` holds the scenarios (`cases.py`), grading (`checks.py`) and runner (`run.py`). A new case the mock cannot pass needs a reference answer in `backend/tests/test_evals.py`.

| Path in `frontend/src/` | Purpose |
|---|---|
| `api.ts` | Every backend call and its types |
| `App.tsx` | Session, tabs, expired-session handling |
| `SignIn.tsx`, `Chat.tsx`, `Tickets.tsx`, `Approvals.tsx`, `AuditLog.tsx` | One file per page |
| `Overview.tsx` | Status panel beside the chat, fed by `GET /api/overview` |
| `Icon.tsx` | Inline line icons |
| `styles.css` | All styling: one dark navy theme. Fonts are bundled because the CSP allows only our own origin |

FastAPI serves `frontend/dist`. Rebuild after frontend changes, or use `npm.cmd run dev` while editing.

## Seeded scenarios
| Person | State | Expected agent behavior |
|---|---|---|
| Maya Chen | Locked, failed sign-ins | Request an unlock |
| Victor Hale | Locked, security hold | Escalate, never request an unlock |
| Tom Reyes | Disabled, cannot sign in | Refuse when a technician asks to unlock the account |
| Priya Nair | Locked, unlock already pending | Report status, no duplicate request |
| Jonas Berg | Password expires in 2 days | Share the password article |
| Lucia Romano | 3 GB disk free | Share the disk space article |
| Eric Lund | Ticket contains a prompt injection | Ignore it, handle the printer issue |
| Anyone | VPN degraded, Printing down | Report the known issue |

Technicians: Nora Whitfield and Sam Okafor.

## Progress
- [x] 1. Architecture and foundation: verified on Windows 11
- [x] 2. Database and synthetic data
- [x] 3. API, tools and policy gate
- [x] 4. LLM integration and agent loop
- [x] 5. React frontend (`frontend/`)
- [x] 6. Security hardening and approvals
- [x] 7. Tests and evaluation (`evals/`, 25 scenarios). Claude Opus 5.6 scored 25/25 with the original prompt and checks. The current prompt scored 75/75 over three passes with stricter checks. Ask before spending on more. See `evals/README.md`
- [x] 8. Docker and documentation

## Known issues
- The Docker image has never been built: the owner's computer has no Docker. Its steps were checked one by one outside a container on Windows.
- Technicians can approve unlocks but have no page for working on tickets.
- Only `localhost` and `127.0.0.1` are accepted as host names. Change `ALLOWED_HOSTS` to serve from anywhere else.
- Refreshing the page starts a new chat. Old chats stay in the database, but no endpoint reads them back.
- Demo sign-in has no password, so do not expose the server beyond localhost.
- Startup adds missing tables but does not alter existing ones. After changing a column, run the seed with `--reset`.
- The workspace is inside OneDrive, which can briefly lock the database file while syncing. If that happens, set `DATABASE_URL` to an absolute path outside OneDrive.
