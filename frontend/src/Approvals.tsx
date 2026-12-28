import { useState } from "react";
import { api, type Approval } from "./api";
import { useLoad } from "./useLoad";

export function Approvals({ describeError }: { describeError: (error: unknown) => string }) {
  const { data, error, reload } = useLoad(api.approvals, describeError);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ text: string; failed: boolean } | null>(null);

  async function decide(item: Approval, approve: boolean) {
    setBusy(true);
    try {
      const { detail } = await api.decide(item.id, approve);
      setResult({ text: detail, failed: false });
    } catch (e) {
      setResult({ text: describeError(e), failed: true });
    } finally {
      setBusy(false);
      reload(); // also after a failure: someone else may have decided it
    }
  }

  return (
    <section className="page">
      <div className="heading">
        <h1>Unlock requests</h1>
        <button className="primary" onClick={reload}>
          Refresh
        </button>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {result && (
        <p role={result.failed ? "alert" : "status"} className={result.failed ? "error" : ""}>
          {result.text}
        </p>
      )}
      {data?.length === 0 && <p>No requests are waiting.</p>}
      <ul className="cards">
        {data?.map((item) => (
          <li key={item.id}>
            <h2>{item.name}</h2>
            <p className="meta">
              {item.username}, {item.department}. Account {item.account_status} after{" "}
              {item.failed_logins} failed sign-ins.
            </p>
            <p>Reason given: {item.reason}</p>
            <p className="meta">
              Requested by {item.requested_by}, {new Date(item.created_at).toLocaleString()}
            </p>
            {item.can_decide ? (
              <div className="buttons">
                <button className="primary" disabled={busy} onClick={() => decide(item, true)}
                  aria-label={`Approve unlock for ${item.name}`}>
                  Approve unlock
                </button>
                <button disabled={busy} onClick={() => decide(item, false)}
                  aria-label={`Deny unlock for ${item.name}`}>
                  Deny
                </button>
              </div>
            ) : (
              <p>Another technician must decide this one, because you are involved.</p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
