// Every call to the backend goes through this file.

export type Decision = "allowed" | "denied" | "needs_approval";

export interface User {
  username: string;
  name: string;
  department: string;
  role: "employee" | "technician";
}

export interface Action {
  tool: string;
  arguments: Record<string, unknown>;
  decision: Decision;
  ok: boolean;
  detail: string;
}

export interface ChatReply {
  conversation_id: number;
  reply: string;
  outcome: "answered" | "step_limit" | "incomplete" | "unavailable";
  actions: Action[];
}

export interface Ticket {
  id: number;
  subject: string;
  description: string;
  category: string;
  priority: string;
  status: string;
  resolution: string | null;
  created_at: string;
  notes: { author: string; body: string; created_at: string }[];
}

export interface Approval {
  id: number;
  username: string;
  name: string;
  department: string;
  account_status: string;
  failed_logins: number;
  requested_by: string;
  reason: string;
  created_at: string;
  can_decide: boolean;
}

export interface Overview {
  account: {
    status: string;
    lock_reason: string | null;
    mfa_enabled: boolean;
    password_expires_in_days: number;
  };
  devices: { asset_tag: string; model: string; os: string; disk_free_gb: number }[];
  services: { name: string; state: "operational" | "degraded" | "outage"; message: string }[];
}

export interface AuditRow {
  id: number;
  created_at: string;
  actor: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  decision: Decision;
  detail: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach the server. Check that the backend is running.", 0);
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : null;
    throw new ApiError(detail ?? `The request failed (${response.status}).`, response.status);
  }
  return data as T;
}

export const api = {
  health: () => request<{ llm_mode: "mock" | "live" }>("GET", "/health"),
  whoAmI: () => request<User>("GET", "/session"),
  signIn: (username: string) => request<User>("POST", "/session", { username }),
  overview: () => request<Overview>("GET", "/overview"),
  signOut: () => request<void>("DELETE", "/session"),
  chat: (message: string, conversationId: number | null) =>
    request<ChatReply>("POST", "/chat", { message, conversation_id: conversationId }),
  // Uses the same gated tool as the agent, so this read is checked and audited too.
  myTickets: async () =>
    (await request<{ data: Ticket[] }>("POST", "/tools/list_tickets", {})).data,
  approvals: () => request<Approval[]>("GET", "/approvals"),
  decide: (id: number, approve: boolean) =>
    request<{ detail: string }>("POST", `/approvals/${id}/decision`, { approve }),
  auditLog: () => request<AuditRow[]>("GET", "/audit"),
};
