import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type User } from "./api";
import { Approvals } from "./Approvals";
import { AuditLog } from "./AuditLog";
import { Chat } from "./Chat";
import { Icon, type IconName } from "./Icon";
import { Overview } from "./Overview";
import { SignIn } from "./SignIn";
import { Tickets } from "./Tickets";

type Tab = "chat" | "tickets" | "approvals" | "audit";

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState("");
  const [tab, setTab] = useState<Tab>("chat");
  const [replies, setReplies] = useState(0);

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

  const tabs: [Tab, string, IconName][] = [
    ["chat", "Chat", "chat"],
    ["tickets", "My tickets", "ticket"],
  ];
  // Only hides the tabs. The backend is what refuses employees.
  if (user.role === "technician") {
    tabs.push(["approvals", "Approvals", "approve"], ["audit", "Audit log", "audit"]);
  }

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
      <nav className="rail" aria-label="Main">
        {tabs.map(([id, label, icon]) => (
          <button key={id} aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>
            <Icon name={icon} />
            {label}
          </button>
        ))}
      </nav>
      <header>
        <span className="brand">
          Resolve<b>AI</b>
        </span>
        {mode === "mock" && <span className="mode">Mock mode: scripted replies, no AI model</span>}
        <span className="who">
          <strong>{user.name}</strong>
          <small>{user.role === "technician" ? "Technician" : user.department}</small>
        </span>
        <span className="avatar" aria-hidden="true">
          {user.name.split(" ").map((word) => word[0]).join("")}
        </span>
        <button onClick={signOut}>Sign out</button>
      </header>
      <main>
        {/* Chat stays mounted so switching tabs does not lose the conversation. */}
        <div hidden={tab !== "chat"} className="workspace">
          <Chat describeError={describeError} onReply={() => setReplies((n) => n + 1)} />
          <Overview describeError={describeError} version={replies} />
        </div>
        {tab === "tickets" && <Tickets describeError={describeError} />}
        {tab === "approvals" && <Approvals describeError={describeError} />}
        {tab === "audit" && <AuditLog describeError={describeError} />}
      </main>
    </div>
  );
}
