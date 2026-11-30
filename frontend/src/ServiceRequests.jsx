import { useCallback, useEffect, useState } from "react";
import { apiJson, downloadPdf, formatSlot, formatTime } from "./api.js";
import { WorkflowStepper } from "./VehicleRegistration.jsx";
import "./service.css";

const slug = (s) => String(s || "").toLowerCase().replace(/\s+/g, "-");

function emailState(item) {
  switch (item?.status) {
    case "Sent":
      return "done";
    case "Failed":
    case "No contact":
      return "bad";
    case "Not configured":
      return "warn";
    default:
      return "wait";
  }
}

function Timeline({ r }) {
  const decision = r.status;
  const steps = [
    { title: "Fault detected", state: "done", note: formatTime(r.created_at) },
    {
      title: "Owner emailed",
      state: emailState(r.owner_alert),
      note: r.owner_alert.status + (r.owner_alert.detail && r.owner_alert.status !== "Sent" ? ` - ${r.owner_alert.detail}` : ""),
    },
    {
      title: "Owner response",
      state: decision === "Accepted" || decision === "Scheduled" ? "done" : decision === "Awaiting Owner" ? "wait" : "bad",
      note:
        decision === "Awaiting Owner"
          ? `Waiting - link expires ${formatTime(r.expires_at)}`
          : decision === "Accepted"
          ? "Accepted proposed slot"
          : decision === "Scheduled"
          ? "Chose a different slot"
          : decision,
    },
    {
      title: "Service centre notified",
      state: r.center_email.status === "Not requested" ? "idle" : emailState(r.center_email),
      note: r.center_email.status === "Not requested" ? "After owner accepts" : r.center_email.status + (r.center_email.detail && r.center_email.status !== "Sent" ? ` - ${r.center_email.detail}` : ""),
    },
    {
      title: "Owner confirmation",
      state: r.owner_confirmation.status === "Not requested" ? "idle" : emailState(r.owner_confirmation),
      note: r.owner_confirmation.status === "Not requested" ? "After owner accepts" : r.owner_confirmation.status,
    },
  ];
  return (
    <ol className="sr-timeline">
      {steps.map((s) => (
        <li key={s.title} className={`sr-tl sr-tl-${s.state}`}>
          <span className="sr-tl-dot" />
          <div>
            <strong>{s.title}</strong>
            <small>{s.note}</small>
          </div>
        </li>
      ))}
    </ol>
  );
}

function RequestCard({ r, onChanged, notify }) {
  const [busy, setBusy] = useState("");
  const accepted = r.status === "Accepted" || r.status === "Scheduled";

  const run = async (key, fn) => {
    setBusy(key);
    try {
      await fn();
    } catch (err) {
      notify({ type: "red", text: err.message });
    } finally {
      setBusy("");
    }
  };

  const resend = (target) =>
    run(`resend-${target}`, async () => {
      const out = await apiJson(`/service-requests/${r.request_id}/resend`, {
        method: "POST",
        body: JSON.stringify({ target }),
      });
      notify({ type: out.status === "Sent" ? "green" : "amber", text: `${target.replace("_", " ")}: ${out.status}. ${out.detail}` });
      onChanged();
    });

  const pdf = (kind) =>
    run(`pdf-${kind}`, () => downloadPdf(`/service-requests/${r.request_id}/pdf?kind=${kind}`));

  const failed = (item) => ["Failed", "Not configured", "No contact"].includes(item.status);

  return (
    <article className="sr-card sr-request">
      <header className="sr-card-head">
        <div>
          <h3 className="sr-section-title" style={{ margin: 0 }}>
            {r.registration_number} <span className="sr-muted">· {r.vehicle}</span>
          </h3>
          <p className="sr-muted">
            {r.request_id} · {r.vehicle_id} · Owner: {r.owner_name} ({r.owner_email}) · Health {r.health}% · Risk {r.risk_level}
          </p>
        </div>
        <span className={`sr-pill sr-pill-${slug(r.status)}`}>{r.status}</span>
      </header>

      <div className="sr-two">
        <div>
          <h4 className="sr-mini">Detected</h4>
          <ul className="sr-list">
            {r.findings.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
          <h4 className="sr-mini">Approximate requirement</h4>
          <p className="sr-muted" style={{ margin: 0 }}>
            {r.service_types.join(" + ")} · {r.labour_text}
          </p>
        </div>
        <div>
          <h4 className="sr-mini">Appointment</h4>
          <dl className="sr-dl">
            <dt>Proposed</dt>
            <dd>
              {formatSlot(r.proposed_slot)}
              <br />
              <span className="sr-muted">{r.proposed_center}</span>
            </dd>
            {r.final_slot && (
              <>
                <dt>Booked</dt>
                <dd>
                  {formatSlot(r.final_slot)}
                  <br />
                  <span className="sr-muted">{r.final_center}</span>
                </dd>
              </>
            )}
            {r.owner_note && (
              <>
                <dt>Owner note</dt>
                <dd>{r.owner_note}</dd>
              </>
            )}
          </dl>
        </div>
      </div>

      <Timeline r={r} />

      <footer className="sr-actions sr-wrap">
        <button type="button" className="sr-btn" disabled={busy === "pdf-owner_alert"} onClick={() => pdf("owner_alert")}>
          ⬇ Owner alert PDF
        </button>
        <button type="button" className="sr-btn" disabled={!accepted || busy === "pdf-owner_confirmation"} onClick={() => pdf("owner_confirmation")} title={accepted ? "" : "Available after the owner accepts"}>
          ⬇ Owner confirmation PDF
        </button>
        <button type="button" className="sr-btn" disabled={!accepted || busy === "pdf-center_jobcard"} onClick={() => pdf("center_jobcard")} title={accepted ? "" : "Available after the owner accepts"}>
          ⬇ Service-centre job card PDF
        </button>
        {r.status === "Awaiting Owner" && failed(r.owner_alert) && (
          <button type="button" className="sr-btn sr-btn-primary" disabled={busy === "resend-owner_alert"} onClick={() => resend("owner_alert")}>
            Resend owner alert
          </button>
        )}
        {accepted && failed(r.center_email) && (
          <button type="button" className="sr-btn sr-btn-primary" disabled={busy === "resend-service_center"} onClick={() => resend("service_center")}>
            Resend to service centre
          </button>
        )}
        {accepted && failed(r.owner_confirmation) && (
          <button type="button" className="sr-btn sr-btn-primary" disabled={busy === "resend-owner_confirmation"} onClick={() => resend("owner_confirmation")}>
            Resend owner confirmation
          </button>
        )}
        {r.respond_url && (
          <a className="sr-btn" href={r.respond_url} target="_blank" rel="noreferrer">
            Open owner response page ↗
          </a>
        )}
      </footer>
    </article>
  );
}

function CenterContacts({ notify }) {
  const [rows, setRows] = useState([]);
  const [fallback, setFallback] = useState(false);
  const [saving, setSaving] = useState("");

  useEffect(() => {
    let alive = true;
    apiJson("/service-center-contacts")
      .then((d) => {
        if (alive) {
          setRows(d.contacts || []);
          setFallback(Boolean(d.fallback_email_configured));
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const edit = (id, key) => (e) => setRows((prev) => prev.map((r) => (r.center_id === id ? { ...r, [key]: e.target.value } : r)));

  const save = async (row) => {
    setSaving(row.center_id);
    try {
      const out = await apiJson(`/service-center-contacts/${row.center_id}`, {
        method: "PUT",
        body: JSON.stringify({ email: row.email, phone: row.phone }),
      });
      notify({ type: "green", text: `${row.name}: ${out.message}` });
    } catch (err) {
      notify({ type: "red", text: `${row.name}: ${err.message}` });
    } finally {
      setSaving("");
    }
  };

  return (
    <section className="sr-card">
      <h3 className="sr-section-title">Service centre contacts</h3>
      <p className="sr-muted">
        The job card and approximate requirement list are emailed to the centre the owner books.
        {fallback ? " Centres left blank use the default address from AUTOGUARD_SERVICE_CENTER_EMAIL." : " Add an email for each centre - blank centres cannot be notified."}
      </p>
      <div className="sr-contacts">
        {rows.map((row) => (
          <div className="sr-contact-row" key={row.center_id}>
            <div>
              <strong>{row.name}</strong>
              <div className="sr-muted">
                {row.location} · {row.capacity_per_slot} per slot
              </div>
            </div>
            <input type="email" placeholder="service@example.com" value={row.email} onChange={edit(row.center_id, "email")} aria-label={`${row.name} email`} />
            <input placeholder="Phone (optional)" value={row.phone} onChange={edit(row.center_id, "phone")} aria-label={`${row.name} phone`} />
            <button type="button" className="sr-btn sr-btn-small sr-btn-primary" disabled={saving === row.center_id} onClick={() => save(row)}>
              Save
            </button>
          </div>
        ))}
      </div>
    </section>
  );
}

export default function ServiceRequests() {
  const [data, setData] = useState({ requests: [], counts: {}, email: null });
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState(null);
  const [checking, setChecking] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await apiJson("/service-requests"));
    } catch (err) {
      setNotice({ type: "red", text: err.message });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [load]);

  const runCheck = async () => {
    setChecking(true);
    try {
      const out = await apiJson("/fault-watch/run", { method: "POST" });
      setNotice({
        type: out.created_requests.length ? "green" : "blue",
        text: out.created_requests.length
          ? `Fault detected - created ${out.created_requests.join(", ")}.`
          : "Check complete: no registered vehicle currently needs immediate service.",
      });
      load();
    } catch (err) {
      setNotice({ type: "red", text: err.message });
    } finally {
      setChecking(false);
    }
  };

  const { requests, counts, email } = data;
  const provider = email?.provider;

  return (
    <div className="sr-page">
      <section className="welcome">
        <div>
          <h2>Service Requests</h2>
          <p>
            Faults needing immediate service, the owner's response, and the service-centre notification - each with
            downloadable PDFs.
          </p>
        </div>
        <div className="welcome-tag">STEPS 3 - 5</div>
      </section>

      <WorkflowStepper active={3} />

      <section className="metrics">
        {[
          ["Awaiting owner", counts["Awaiting Owner"] || 0, "amber"],
          ["Accepted", counts["Accepted"] || 0, "green"],
          ["Rescheduled by owner", counts["Scheduled"] || 0, "blue"],
          ["Declined / expired", (counts["Declined"] || 0) + (counts["Expired"] || 0), "grey"],
        ].map(([title, value, tone]) => (
          <div className="metric-card" key={title}>
            <div className="metric-top">
              <span>{title}</span>
              <span className={`sr-dot sr-dot-${tone}`} />
            </div>
            <div className="metric-value">{value}</div>
          </div>
        ))}
      </section>

      {email && !provider && (
        <div className="sr-alert sr-alert-amber">
          <strong>No email provider configured.</strong> Requests are created but nothing is sent. Set SMTP or
          Resend values in <code>backend/.env</code> and restart - pending alerts are then sent automatically.
        </div>
      )}
      {email && provider && (
        <div className="sr-alert sr-alert-blue">
          Email provider: <strong>{provider.toUpperCase()}</strong>. "Sent" means the provider accepted the message, not
          that it was read.
        </div>
      )}
      {notice && <div className={`sr-alert sr-alert-${notice.type}`} role="status">{notice.text}</div>}

      <div className="sr-actions sr-wrap">
        <button type="button" className="sr-btn sr-btn-primary" onClick={runCheck} disabled={checking}>
          {checking ? "Checking..." : "Run fault check now"}
        </button>
        <span className="sr-muted">The monitor also checks registered vehicles automatically every few seconds.</span>
      </div>

      {loading ? (
        <div className="sr-card sr-center">Loading service requests...</div>
      ) : requests.length === 0 ? (
        <div className="sr-card">
          <div className="empty-state">
            <strong>No service requests yet</strong>
            <p>
              When a registered vehicle shows a fault needing immediate service, a request appears here and the owner
              is emailed. Use <em>Simulate fault</em> on the Vehicle Registration page to try it.
            </p>
          </div>
        </div>
      ) : (
        requests.map((r) => <RequestCard key={r.request_id} r={r} onChanged={load} notify={setNotice} />)
      )}

      <CenterContacts notify={setNotice} />
    </div>
  );
}
