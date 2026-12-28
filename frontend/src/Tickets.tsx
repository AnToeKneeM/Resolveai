import { api } from "./api";
import { useLoad } from "./useLoad";

export function Tickets({ describeError }: { describeError: (error: unknown) => string }) {
  const { data, error } = useLoad(api.myTickets, describeError);

  return (
    <section className="page">
      <h2>My tickets</h2>
      {error && <p role="alert" className="error">{error}</p>}
      {data?.length === 0 && <p>You have no tickets. Ask the assistant to open one.</p>}
      <ul className="tickets">
        {data?.map((ticket) => (
          <li key={ticket.id}>
            <h3>
              <span className="number">{ticket.id}</span> {ticket.subject}
            </h3>
            <p className="meta">
              {ticket.status.replace("_", " ")}, {ticket.priority} priority, opened{" "}
              {new Date(ticket.created_at).toLocaleDateString()}
            </p>
            <p>{ticket.description}</p>
            {ticket.resolution && <p>Resolution: {ticket.resolution}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}
