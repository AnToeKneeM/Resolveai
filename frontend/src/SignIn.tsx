import { useState, type FormEvent } from "react";
import { api, type User } from "./api";
import { Icon, type IconName } from "./Icon";

const PEOPLE: [IconName, string, string, string][] = [
  ["lock", "maya.chen", "Maya Chen", "Locked out after failed sign-ins"],
  ["warning", "victor.hale", "Victor Hale", "Locked by a security hold"],
  ["laptop", "lucia.romano", "Lucia Romano", "Laptop is almost out of space"],
  ["key", "jonas.berg", "Jonas Berg", "Password is about to expire"],
  ["printer", "eric.lund", "Eric Lund", "Has a ticket hiding a prompt injection"],
  ["approve", "sam.okafor", "Sam Okafor", "Technician who approves unlocks"],
];

interface Props {
  notice: string;
  onSignedIn: (user: User) => void;
}

export function SignIn({ notice, onSignedIn }: Props) {
  const [username, setUsername] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(name: string) {
    setBusy(true);
    setError("");
    try {
      onSignedIn(await api.signIn(name));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (username.trim()) signIn(username);
  }

  return (
    <div className="signin">
      <h1>
        Resolve<b>AI</b>
      </h1>
      <p>IT support for a fictional company. Choose who to sign in as. No password is needed.</p>
      {(error || notice) && (
        <p role="alert" className="error">
          {error || notice}
        </p>
      )}
      <ul>
        {PEOPLE.map(([icon, id, name, situation]) => (
          <li key={id}>
            <button disabled={busy} onClick={() => signIn(id)}>
              <Icon name={icon} />
              <strong>{name}</strong>
              <span>{situation}</span>
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={submit}>
        <label htmlFor="username">Someone else</label>
        <input
          id="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="first.last"
          autoCapitalize="none"
          autoComplete="off"
        />
        <button className="primary" disabled={busy || !username.trim()}>
          Sign in
        </button>
      </form>
    </div>
  );
}
