import { api } from "./api";
import { useLoad } from "./useLoad";

interface Props {
  describeError: (error: unknown) => string;
  version: number; // changes after each reply, because the agent may have changed something
}

const capitalize = (text: string) => text[0].toUpperCase() + text.slice(1);

export function Overview({ describeError, version }: Props) {
  const { data, error } = useLoad(api.overview, describeError, version);
  const days = data?.account.password_expires_in_days ?? 0;

  return (
    <aside className="overview" aria-label="Your status">
      <h2>Your status</h2>
      {error && <p className="error">{error}</p>}
      {data && (
        <>
          <section>
            <h3>Account</h3>
            <div className="row">
              <span>Sign-in</span>
              <strong className={data.account.status === "active" ? "good" : "bad"}>
                {capitalize(data.account.status)}
              </strong>
            </div>
            {data.account.lock_reason === "security_hold" && <p className="note">Security hold</p>}
            <div className="row">
              <span>Two-step sign-in</span>
              <strong>{data.account.mfa_enabled ? "On" : "Off"}</strong>
            </div>
            <Reading value={`${days} ${days === 1 ? "day" : "days"}`} label="until your password expires" low={days <= 7} />
          </section>
          {data.devices.map((device) => (
            <section key={device.asset_tag}>
              <h3>Device</h3>
              <p>{device.model}</p>
              <p className="note">
                {device.os}, {device.asset_tag}
              </p>
              <Reading value={`${device.disk_free_gb} GB`} label="free disk space" low={device.disk_free_gb < 10} />
            </section>
          ))}
          <section>
            <h3>Company services</h3>
            <ul>
              {data.services.map((service) => (
                <li key={service.name}>
                  <div className="row">
                    <span>{service.name}</span>
                    <strong className={{ operational: "good", degraded: "warn", outage: "bad" }[service.state]}>
                      {capitalize(service.state)}
                    </strong>
                  </div>
                  {service.message && <p className="note">{service.message}</p>}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </aside>
  );
}

function Reading({ value, label, low }: { value: string; label: string; low: boolean }) {
  return (
    <p className={low ? "reading low" : "reading"}>
      <strong>{value}</strong> <span>{label}</span>
    </p>
  );
}
