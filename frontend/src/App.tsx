import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type User } from "./api";
import { Approvals } from "./Approvals";
import { AuditLog } from "./AuditLog";
import { Chat } from "./Chat";
import { SignIn } from "./SignIn";
import { Tickets } from "./Tickets";

type Tab = "chat" | "tickets" | "approvals" | "audit";

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState("");
  const [tab, setTab] = useState<Tab>("chat");

  useEffect(() => {
    api.health().then((h) => setMode(h.llm_mode), () => {});
    api
      .whoAmI()
      .then(setUser, (error: ApiError) => {
        if (error.status !== 401) setNotice(error.message);
      })
      .finally(() => setLoading(false));
  }, []);

  // Pages send errors here first. A 401 means the session ended, so go to sign-in.
  const describeError = useCallback((error: unknown): string => {
    if (error instanceof ApiError && error.status === 401) {
      setUser(null);
      setNotice("Your session ended. Sign in again.");
    }
    return error instanceof Error ? error.message : "Something went wrong.";
  }, []);

  if (loading) return null;
  if (!user) {
    return (
      <SignIn
        notice={notice}
        onSignedIn={(signedIn) => {
          setNotice("");
          setTab("chat");
          setUser(signedIn);
        }}
      />
    );
  }

  const tabs: [Tab, string][] = [
    ["chat", "Chat"],
    ["tickets", "My tickets"],
  ];
  // Only hides the tabs. The backend is what refuses employees.
  if (user.role === "technician") tabs.push(["approvals", "Approvals"], ["audit", "Audit log"]);

  async function signOut() {
    try {
      await api.signOut();
      setNotice("");
      setUser(null);
    } catch (error) {
      window.alert(describeError(error));
    }
  }

  return (
    <div className="shell">
      <header>
        <span className="brand">ResolveAI</span>
        <nav>
          {tabs.map(([id, label]) => (
            <button key={id} aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
        </nav>
        <span className="who">
          {user.name} <small>{user.role === "technician" ? "Technician" : user.department}</small>
        </span>
        <button className="quiet" onClick={signOut}>
          Sign out
        </button>
      </header>
      {mode === "mock" && (
        <p className="mode">
          Mock mode: replies follow a keyword script. No AI model is being called.
        </p>
      )}
      <main>
        {/* Chat stays mounted so switching tabs does not lose the conversation. */}
        <div hidden={tab !== "chat"} className="page">
          <Chat describeError={describeError} />
        </div>
        {tab === "tickets" && <Tickets describeError={describeError} />}
        {tab === "approvals" && <Approvals describeError={describeError} />}
        {tab === "audit" && <AuditLog describeError={describeError} />}
      </main>
    </div>
  );
}
