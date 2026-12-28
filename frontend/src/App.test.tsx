import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

type Handler = (body: any) => [status: number, data?: unknown];
let routes: Record<string, Handler>;
let sent: { route: string; body: any }[];

const MAYA = { username: "maya.chen", name: "Maya Chen", department: "Sales", role: "employee" };
const SAM = { username: "sam.okafor", name: "Sam Okafor", department: "IT", role: "technician" };

function reply(text: string, actions: unknown[] = []) {
  return { conversation_id: 7, reply: text, outcome: "answered", actions };
}

beforeEach(() => {
  sent = [];
  routes = {
    "GET /api/health": () => [200, { llm_mode: "mock" }],
    "GET /api/session": () => [401, { detail: "Sign in first" }],
    "POST /api/session": () => [200, MAYA],
    "DELETE /api/session": () => [204],
    "GET /api/overview": () => [
      200,
      {
        account: { status: "locked", lock_reason: "failed_logins", mfa_enabled: true, password_expires_in_days: 26 },
        devices: [{ asset_tag: "LT-0004", model: "ThinkPad", os: "Windows 11", disk_free_gb: 3 }],
        services: [{ name: "VPN", state: "degraded", message: "Slow connections." }],
      },
    ],
  };
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    const route = `${init.method} ${path}`;
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    sent.push({ route, body });
    const [status, data] = routes[route](body);
    return new Response(status === 204 ? null : JSON.stringify(data), { status });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function openAs(user: unknown) {
  routes["GET /api/session"] = () => [200, user];
  render(<App />);
  return screen.findByRole("textbox", { name: "Message" });
}

test("signs in by choosing a person, then signs out", async () => {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: /Maya Chen/ }));
  expect(await screen.findByText("What do you need help with?")).toBeTruthy();
  expect(sent.find((s) => s.route === "POST /api/session")!.body).toEqual({ username: "maya.chen" });
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByLabelText("Someone else")).toBeTruthy();
});

test("shows why sign-in failed", async () => {
  routes["POST /api/session"] = () => [401, { detail: "Cannot sign in with that username" }];
  render(<App />);
  await userEvent.type(await screen.findByLabelText("Someone else"), "tom.reyes{Enter}");
  expect((await screen.findByRole("alert")).textContent).toMatch("Cannot sign in");
});

test("shows the reply with each action and policy decision", async () => {
  routes["POST /api/chat"] = () => [
    200,
    reply("Unlock requested.", [
      { tool: "get_account", arguments: {}, decision: "allowed", ok: true, detail: "" },
      { tool: "request_account_unlock", arguments: {}, decision: "needs_approval", ok: true, detail: "Waiting" },
    ]),
  ];
  await userEvent.type(await openAs(MAYA), "Help{Enter}");
  expect(await screen.findByText("Unlock requested.")).toBeTruthy();
  const items = within(screen.getByLabelText("What the agent did")).getAllByRole("listitem");
  expect(items.map((i) => i.textContent)).toEqual([
    "get_accountAllowed",
    "request_account_unlockNeeds approvalWaiting",
  ]);
});

test("continues the same conversation, including after changing tabs", async () => {
  routes["POST /api/chat"] = (body) => [200, reply(`Reply to ${body.message}`)];
  routes["POST /api/tools/list_tickets"] = () => [200, { data: [] }];
  await userEvent.type(await openAs(MAYA), "one{Enter}");
  await screen.findByText("Reply to one");
  await userEvent.click(screen.getByRole("button", { name: "My tickets" }));
  await screen.findByText(/no tickets/);
  await userEvent.click(screen.getByRole("button", { name: "Chat" }));
  await userEvent.type(screen.getByRole("textbox", { name: "Message" }), "two{Enter}");
  await screen.findByText("Reply to two");
  await userEvent.click(screen.getByRole("button", { name: "New chat" }));
  await userEvent.type(screen.getByRole("textbox", { name: "Message" }), "three{Enter}");
  await screen.findByText("Reply to three");
  const ids = sent.filter((s) => s.route === "POST /api/chat").map((s) => s.body.conversation_id);
  expect(ids).toEqual([null, 7, null]);
});

test("a failed message goes back in the box", async () => {
  routes["POST /api/chat"] = () => [500, null];
  const box = (await openAs(MAYA)) as HTMLTextAreaElement;
  await userEvent.type(box, "Help{Enter}");
  expect((await screen.findByRole("alert")).textContent).toMatch("500");
  expect(box.value).toBe("Help");
});

test("an expired session returns to sign-in", async () => {
  routes["POST /api/chat"] = () => [401, { detail: "Sign in first" }];
  await userEvent.type(await openAs(MAYA), "Help{Enter}");
  expect((await screen.findByRole("alert")).textContent).toMatch("Your session ended");
});

test("text from the backend is never treated as HTML", async () => {
  routes["POST /api/chat"] = () => [200, reply("<img src=x onerror=alert(1)>")];
  await userEvent.type(await openAs(MAYA), "Help{Enter}");
  expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeTruthy();
  expect(document.querySelector("img")).toBeNull();
});

test("only technicians see the audit log", async () => {
  await openAs(MAYA);
  expect(screen.queryByRole("button", { name: "Audit log" })).toBeNull();
  cleanup();
  routes["GET /api/audit"] = () => [
    200,
    [{ id: 1, created_at: "2026-01-15T09:00:00+00:00", actor: "Maya Chen", tool_name: "get_account",
       arguments: { username: "victor.hale" }, decision: "denied", detail: "Not yours" }],
  ];
  await openAs(SAM);
  await userEvent.click(screen.getByRole("button", { name: "Audit log" }));
  const row = await screen.findByRole("row", { name: /Maya Chen/ });
  expect(row.textContent).toMatch(/Denied/);
  expect(row.textContent).toMatch(/victor\.hale/);
});

test("a technician approves a request, but not one they are involved in", async () => {
  const item = { id: 3, username: "maya.chen", name: "Maya Chen", department: "Sales",
    account_status: "locked", failed_logins: 5, requested_by: "Maya Chen", reason: "Mistyped",
    created_at: "2026-01-15T09:00:00+00:00", can_decide: true };
  let waiting = [item, { ...item, id: 4, name: "Priya Nair", can_decide: false }];
  routes["GET /api/approvals"] = () => [200, waiting];
  routes["POST /api/approvals/3/decision"] = () => {
    waiting = waiting.slice(1);
    return [200, { detail: "Unlocked maya.chen." }];
  };
  await openAs(SAM);
  await userEvent.click(screen.getByRole("button", { name: "Approvals" }));
  await userEvent.click(await screen.findByRole("button", { name: "Approve unlock for Maya Chen" }));
  expect((await screen.findByRole("status")).textContent).toBe("Unlocked maya.chen.");
  expect(sent.find((s) => s.route.includes("decision"))!.body).toEqual({ approve: true });
  await vi.waitFor(() => expect(screen.queryByText("Maya Chen")).toBeNull());
  expect(screen.queryByRole("button", { name: /Priya Nair/ })).toBeNull();
});

test("tickets show why they were escalated", async () => {
  routes["POST /api/tools/list_tickets"] = () => [
    200,
    { data: [{ id: 33, subject: "Alerts", description: "Odd sign-ins", category: "security",
        priority: "critical", status: "escalated", resolution: null,
        created_at: "2026-01-15T09:00:00+00:00",
        notes: [{ author: "Victor Hale", body: "Escalated: urgent", created_at: "2026-01-15T10:00:00+00:00" }] }] },
  ];
  await openAs(MAYA);
  await userEvent.click(screen.getByRole("button", { name: "My tickets" }));
  expect((await screen.findByText(/Escalated: urgent/)).textContent).toMatch("Victor Hale");
});

test("the status panel shows real values and refreshes after a reply", async () => {
  routes["POST /api/chat"] = () => [200, reply("Done")];
  const box = await openAs(MAYA);
  const panel = await screen.findByRole("complementary", { name: "Your status" });
  await within(panel).findByText("Locked");
  expect(panel.textContent).toMatch(/26 days/);
  expect(panel.textContent).toMatch(/3 GB/);
  expect(panel.textContent).toMatch(/VPN.*Degraded.*Slow connections/);
  await userEvent.type(box, "Help{Enter}");
  await screen.findByText("Done");
  await vi.waitFor(() => expect(sent.filter((s) => s.route === "GET /api/overview").length).toBe(2));
});

test("a quick request sends its message", async () => {
  routes["POST /api/chat"] = () => [200, reply("On it")];
  await openAs(MAYA);
  await userEvent.click(screen.getByRole("button", { name: "VPN keeps dropping" }));
  await screen.findByText("On it");
  expect(sent.find((s) => s.route === "POST /api/chat")!.body.message).toBe("VPN keeps dropping");
});
