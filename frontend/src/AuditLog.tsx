import { api } from "./api";
import { DecisionLabel } from "./DecisionLabel";
import { useLoad } from "./useLoad";

export function AuditLog({ describeError }: { describeError: (error: unknown) => string }) {
  const { data, error, reload } = useLoad(api.auditLog, describeError);

  return (
    <section className="page">
      <div className="heading">
        <h1>Audit log</h1>
        <button className="primary" onClick={reload}>
          Refresh
        </button>
      </div>
      <p>The 100 most recent actions, by people and by the agent on their behalf.</p>
      {error && <p role="alert" className="error">{error}</p>}
      {data && (
        <div className="panel scroll">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Person</th>
                <th>Tool</th>
                <th>Decision</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {data.map((row) => (
                <tr key={row.id}>
                  <td className="nowrap">{new Date(row.created_at).toLocaleString()}</td>
                  <td className="nowrap">{row.actor}</td>
                  <td className="nowrap">
                    <code>{row.tool_name}</code>
                  </td>
                  <td className="nowrap">
                    <DecisionLabel decision={row.decision} />
                  </td>
                  <td className="wide">
                    {row.detail}
                    {Object.keys(row.arguments).length > 0 && (
                      <code className="args">{JSON.stringify(row.arguments)}</code>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
