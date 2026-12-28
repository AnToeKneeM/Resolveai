# Architecture

```mermaid
flowchart LR
  UI[React dashboard] -->|REST| API[FastAPI]
  API --> Agent[Agent loop with step limit]
  Agent <--> LLM[LLM provider: live or mock]
  Agent -->|proposed tool call| Gate[Policy gate]
  Gate --> Tools[Tool registry]
  Gate --> Audit[Audit log]
  Tools --> DB[(SQLite)]
  Tools -->|sensitive action| Queue[Approval queue]
  Queue -->|technician approves| DB
```

## Decisions
- **The model proposes, the backend decides.** Every tool call is validated and authorized in one policy gate, so prompt text cannot grant permissions.
- **Identity comes from the session, not model arguments.**
- **Unlock is request-only.** A technician approves through a separate endpoint the agent cannot call.
- **One provider interface.** Mock and live share the loop, gate and tools. Mock is scripted, so its eval scores test the plumbing, not model reasoning.
- **Hand-written agent loop.** Small enough to explain line by line.
- **SQLite.** No setup, but not suited to many concurrent writers.
- **Core rules are database constraints.** No self-approval, one pending request per account and action, and an append-only audit log hold even if application code has a bug.
- **No migrations yet.** All data is synthetic, so a schema change means `python -m app.db.seed --reset`. Real data would need Alembic.
- **Action and audit share one commit.** If the audit row cannot be written, the action does not happen.
- **Demo sign-in, real authorization.** Sign-in takes only a username because the people are fictional. The signed cookie holds only an id; role and status are read from the database on every request.
- **People and the agent use the same gate.** `POST /api/tools/{name}` runs a tool with the signed-in person's rights, as the agent will.
- **Chat history lives on the server.** A client sends only its new message, so it cannot forge earlier replies or tool results.
- **Incomplete replies never run tools.** If the model refuses or is cut off, its tool calls are dropped, because their arguments may be partial.
- **Failures are ordinary replies.** Step limit, refusal and outage each end the turn with a fixed message that says whether any steps were completed.
- **The website holds no authority.** It hides the audit tab from employees for convenience, but the backend is what refuses them. It shows backend text as plain text, never as HTML.
- **One origin.** FastAPI serves the built site, and Vite passes `/api` through during development, so the session cookie works without CORS.

## Agent loop
```mermaid
flowchart LR
  Msg[User message + history] --> LLM{LLM reply}
  LLM -->|answer| Save[Save chat and reply]
  LLM -->|tool calls| Gate[Policy gate, one call at a time]
  Gate -->|results| Limit{Steps left?}
  Limit -->|yes| LLM
  Limit -->|no| Save
  LLM -->|refused, cut off or down| Save
```

## Policy gate
```mermaid
flowchart LR
  Call[Tool name + arguments] --> Known{Known tool?}
  Known -->|yes| Valid{Valid arguments?}
  Valid -->|yes| Permitted{Permitted?}
  Permitted -->|yes| Run[Run tool]
  Known -->|no| Deny[Denied]
  Valid -->|no| Deny
  Permitted -->|no| Deny
  Run --> Audit[One audit row]
  Deny --> Audit
```

`decision` records what policy said; `ok` says whether it worked. A permitted call can still fail, for example unlocking an account that is not locked.

## Data model
```mermaid
erDiagram
  EMPLOYEE ||--|| ACCOUNT : "signs in with"
  EMPLOYEE ||--o{ DEVICE : uses
  EMPLOYEE ||--o{ TICKET : "requests / is assigned"
  EMPLOYEE |o--o{ EMPLOYEE : manages
  ACCOUNT ||--o{ APPROVAL_REQUEST : "is target of"
  EMPLOYEE ||--o{ APPROVAL_REQUEST : "requests / decides"
  TICKET |o--o{ APPROVAL_REQUEST : "leads to"
  EMPLOYEE ||--o{ AUDIT_LOG : "acts in"
  TICKET |o--o{ AUDIT_LOG : "is context for"
  EMPLOYEE ||--o{ CONVERSATION : "chats in"
  SERVICE
  KNOWLEDGE_ARTICLE
```

## Phases
1. Architecture and foundation (done)
2. Database and synthetic data (done)
3. API, tools and policy gate (done)
4. LLM integration and agent loop (done; live mode not yet run against the real API)
5. React frontend (`frontend/`) (done)
6. Security hardening and approvals
7. Tests and evaluation (`evals/`, 15+ scenarios)
8. Docker and documentation
