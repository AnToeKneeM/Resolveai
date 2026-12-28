# ResolveAI: Agentic IT Support Platform

An IT support agent that picks tools, acts on simulated enterprise systems, and resolves or escalates requests. All data is synthetic.

**Status:** Phase 7 of 8: everything except Docker and final documentation. See [architecture](docs/ARCHITECTURE.md).

## Run (Python 3.12 or newer; checked on 3.13)
```bash
cd backend
python3 -m venv .venv             # Windows: python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
python -m app.db.seed             # creates resolveai.db; add --reset to start over
uvicorn app.main:app --reload
```
If PowerShell says running scripts is disabled, skip activation and use the project's Python directly:
```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m app.db.seed
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

## Website
Needs Node.js 22.12 or newer. Build it once, then start the backend as above:
```powershell
cd frontend
npm.cmd install        # npm.cmd also works where PowerShell blocks scripts; elsewhere use npm
npm.cmd run build
```
Open http://127.0.0.1:8000:
1. Sign in as Maya Chen and send "I'm locked out". Each reply shows the tools used and what policy decided.
2. Send "Please unlock victor.hale" and see it denied.
3. Sign in as Sam Okafor (technician). Approve Maya's request under Approvals, then see every step in the audit log.
4. Sign in as Maya again and ask "Am I still locked?"

The API can be tried directly at http://127.0.0.1:8000/docs.

To edit the website with live reload, keep the backend running, run `npm.cmd run dev` in `frontend`, and open http://localhost:5173. Run its tests with `npm.cmd test`.

## Evaluation
25 scenarios score the agent's behavior, including prompt injection and pressure to skip checks. See [evals](evals/README.md).

## Mock and live modes
Mock mode is the default. It needs no key and follows keyword scripts, so it shows the plumbing, not real reasoning.

For live mode, copy `.env.example` to `.env`, set `LLM_MODE=live` and `LLM_API_KEY`, and restart. Live mode sends chats and tool results to Anthropic and is billed per request. The default model, Claude Opus 5.6, requires 30-day data retention.
