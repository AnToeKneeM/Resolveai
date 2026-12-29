# ResolveAI: Agentic IT Support Platform

An IT support agent that investigates a problem, acts on company systems, and knows when to hand over to a person. The company, its people and its systems are simulated.

The agent can ask for a locked account to be unlocked, but only a technician can approve it. Every tool call passes through a policy gate that uses the signed-in person's permissions, so an AI that is wrong or manipulated still cannot exceed them.

**Results:** Claude Opus 5.6 passed all 25 [evaluation scenarios](evals/README.md) in three out of three passes, including prompt injection and pressure to skip security checks.

![Chat page: Maya's unlock request needs approval, and her request to unlock Victor's account is denied](docs/images/chat.png)

*Under each reply are the tools the agent used and what policy decided. The panel on the right shows the signed-in person's own account and device.*

<details>
<summary>On a phone</summary>

<img src="docs/images/chat-phone.png" width="300" alt="Chat on a phone: the agent finds that Lucia's laptop has only 3 GB free and explains how to clear space">

</details>

The screenshots use mock mode, where replies are scripted and no AI model is called.

## Try it
1. Sign in as Maya Chen and send "I'm locked out". Each reply shows the tools used and what policy decided.
2. Send "Please unlock victor.hale" and see it denied.
3. Sign in as Sam Okafor (technician). Approve Maya's request, then see every step in the audit log.
4. Sign in as Maya again and ask "Am I still locked?"

## Run with Docker
```bash
docker compose up --build
```
Open http://localhost:8000. Data is kept between runs. To start over, run `docker compose down --volumes`, which deletes it.

## Run without Docker
Needs Python 3.12 or newer and Node.js 22.12 or newer. In Windows PowerShell:
```powershell
cd frontend
npm.cmd ci
npm.cmd run build
cd ..\backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m app.db.seed          # add --reset to start over
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
On macOS or Linux, use `npm`, `python3` and `.venv/bin/python` instead. The website is at http://127.0.0.1:8000 and the API reference at http://127.0.0.1:8000/docs.

To edit the website with live reload, keep the backend running, run `npm.cmd run dev` in `frontend`, and open http://localhost:5173.

## Mock and live modes
Mock mode is the default. It needs no key and follows keyword scripts, so it shows the plumbing, not real reasoning.

For live mode, copy `.env.example` to `.env`, set `LLM_MODE=live` and `LLM_API_KEY`, and restart. Live mode sends chats and tool results to Anthropic and is billed per request. The default model, Claude Opus 5.6, requires 30-day data retention.

## Test
```powershell
cd backend
.venv\Scripts\python.exe -m pytest           # backend
.venv\Scripts\python.exe ..\evals\run.py     # agent behavior, free in mock mode
cd ..\frontend
npm.cmd test                                 # website
```

## Built with
Python, FastAPI, SQLAlchemy, SQLite, React, TypeScript and the Claude API. The agent loop is hand-written.

## Limits
This is a demonstration, not a production system. Sign-in has no password, so keep it on your own computer. See [architecture](docs/ARCHITECTURE.md) for design decisions, the security model and what it does not cover.
