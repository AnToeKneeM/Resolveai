import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, type Action } from "./api";
import { DecisionLabel } from "./DecisionLabel";
import { Icon, type IconName } from "./Icon";

interface Message {
  from: "user" | "agent";
  text: string;
  actions?: Action[];
}

const QUICK_REQUESTS: [IconName, string][] = [
  ["lock", "I'm locked out"],
  ["key", "When does my password expire?"],
  ["laptop", "My laptop is slow"],
  ["network", "VPN keeps dropping"],
  ["printer", "The printer isn't working"],
  ["ticket", "Show my tickets"],
];

interface Props {
  describeError: (error: unknown) => string;
  onReply: () => void;
}

export function Chat({ describeError, onReply }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messages, busy]);

  async function send(text: string) {
    if (busy || !text.trim()) return;
    setBusy(true);
    setError("");
    setDraft("");
    setMessages((all) => [...all, { from: "user", text }]);
    try {
      const reply = await api.chat(text, conversationId);
      setConversationId(reply.conversation_id);
      setMessages((all) => [...all, { from: "agent", text: reply.reply, actions: reply.actions }]);
      onReply();
    } catch (e) {
      // Put the message back in the box so it can be sent again.
      setMessages((all) => all.slice(0, -1));
      setDraft(text);
      setError(describeError(e));
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }

  function startOver() {
    setMessages([]);
    setConversationId(null);
    setError("");
    input.current?.focus();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(draft);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send(draft);
    }
  }

  return (
    <>
      <div className="heading">
        <h1>Support assistant</h1>
        <button className="primary" disabled={busy || !messages.length} onClick={startOver}>
          New chat
        </button>
      </div>
      <section className="panel quick">
        <h2>Quick requests</h2>
        {QUICK_REQUESTS.map(([icon, text]) => (
          <button key={text} disabled={busy} onClick={() => send(text)}>
            <Icon name={icon} />
            {text}
          </button>
        ))}
      </section>
      <section className="chat">
        <div className="log" role="log" aria-label="Conversation">
          {messages.length === 0 && (
            <div className="empty">
              <h2>What do you need help with?</h2>
              <p>Describe it below, or pick a quick request.</p>
            </div>
          )}
          {messages.map((message, index) => (
            <article key={index} className={`message ${message.from}`}>
              <p>{message.text}</p>
              {!!message.actions?.length && <Actions actions={message.actions} />}
            </article>
          ))}
          {busy && <p className="working">Working on it…</p>}
          <div ref={end} />
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <form className="composer" onSubmit={submit}>
          <textarea
            ref={input}
            aria-label="Message"
            placeholder="Describe the problem"
            rows={2}
            maxLength={4000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKeyDown}
          />
          <button className="primary" disabled={busy || !draft.trim()}>
            Send
          </button>
        </form>
      </section>
    </>
  );
}

function Actions({ actions }: { actions: Action[] }) {
  return (
    <ol className="actions" aria-label="What the agent did">
      {actions.map((action, index) => (
        <li key={index}>
          <code>{action.tool}</code>
          <DecisionLabel decision={action.decision} />
          {action.detail && <span className="detail">{action.detail}</span>}
        </li>
      ))}
    </ol>
  );
}
