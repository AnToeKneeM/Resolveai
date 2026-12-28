import { api } from "./api";
import { useLoad } from "./useLoad";

export function Tickets({ describeError }: { describeError: (error: unknown) => string }) {
  const { data, error } = useLoad(api.myTickets, describeError);

  return (
    <section className="page">
      <div className="heading">
        <h1>My tickets</h1>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {data?.length === 0 && <p>You have no tickets. Ask the assistant to open one.</p>}
      <ul className="cards">
        {data?.map((ticket) => (
          <li key={ticket.id}>
            <h2>
              <span className="number">{ticket.id}</span> {ticket.subject}
            </h2>
            <p className="meta">
              {ticket.status.replace("_", " ")}, {ticket.priority} priority, opened{" "}
              {new Date(ticket.created_at).toLocaleDateString()}
            </p>
            <p>{ticket.description}</p>
            {ticket.notes.map((note, index) => (
              <p key={index} className="meta">
                {note.author}, {new Date(note.created_at).toLocaleString()}: {note.body}
              </p>
            ))}
            {ticket.resolution && <p>Resolution: {ticket.resolution}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}
