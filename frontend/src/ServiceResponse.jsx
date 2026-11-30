import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API, ApiError, apiJson, formatSlot } from "./api.js";
import "./service.css";

function Shell({ children }) {
  return (
    <div className="sr-standalone">
      <header className="sr-topbar">
        <div className="sr-brand">AutoGuard</div>
        <div className="sr-topbar-sub">VEHICLE CARE</div>
      </header>
      <main className="sr-owner">{children}</main>
      <footer className="sr-footer">
        These are monitoring indicators, not a confirmed mechanical diagnosis. A technician confirms the cause after inspection.
      </footer>
    </div>
  );
}

function Readings({ readings }) {
  return (
    <div className="table-wrap">
      <table style={{ minWidth: 0 }}>
        <thead>
          <tr>
            <th>Parameter</th>
            <th>Reading</th>
            <th>Alert level</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {readings.map((r) => (
            <tr key={r.key}>
              <td>{r.label}</td>
              <td>
                {r.value} {r.unit}
              </td>
              <td className="sr-muted">{r.threshold_text}</td>
              <td>
                <span className={r.flagged ? "sr-flag sr-flag-bad" : "sr-flag sr-flag-ok"}>{r.flagged ? "Outside limit" : "Normal"}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SlotPicker({ slots, proposed, onConfirm, busy }) {
  const days = useMemo(() => {
    const map = new Map();
    slots.forEach((s) => {
      if (!map.has(s.day)) map.set(s.day, []);
      map.get(s.day).push(s);
    });
    return [...map.entries()];
  }, [slots]);

  const [slot, setSlot] = useState("");
  const [centerId, setCenterId] = useState("");
  const [note, setNote] = useState("");

  const chosen = slots.find((s) => s.slot === slot);
  const open = chosen ? chosen.centers.filter((c) => c.remaining > 0) : [];

  const pickSlot = (s) => {
    setSlot(s.slot);
    const available = s.centers.filter((c) => c.remaining > 0);
    const keep = available.find((c) => c.center_id === (centerId || proposed.center_id));
    setCenterId((keep || available[0] || {}).center_id || "");
  };

  return (
    <div className="sr-picker">
      <h4 className="sr-mini">Pick a time that suits you</h4>
      {days.map(([day, list]) => (
        <div key={day} className="sr-day">
          <div className="sr-day-label">{day}</div>
          <div className="sr-slot-row">
            {list.map((s) => {
              const free = s.centers.some((c) => c.remaining > 0);
              return (
                <button
                  type="button"
                  key={s.slot}
                  disabled={!free}
                  className={`sr-slot ${slot === s.slot ? "sr-slot-active" : ""}`}
                  onClick={() => pickSlot(s)}
                  aria-pressed={slot === s.slot}
                >
                  {s.time}
                  {!free && <small>Full</small>}
                </button>
              );
            })}
          </div>
        </div>
      ))}

      {chosen && (
        <label className="sr-field" style={{ marginTop: 14 }}>
          <span className="sr-label">Service centre</span>
          <select value={centerId} onChange={(e) => setCenterId(e.target.value)}>
            {open.map((c) => (
              <option key={c.center_id} value={c.center_id}>
                {c.name} - {c.location} ({c.remaining} place{c.remaining === 1 ? "" : "s"} left)
              </option>
            ))}
          </select>
        </label>
      )}

      <label className="sr-field" style={{ marginTop: 12 }}>
        <span className="sr-label">Note for the service centre (optional)</span>
        <textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. please call before 9 am" />
      </label>

      <button type="button" className="sr-btn sr-btn-primary" disabled={!slot || !centerId || busy} onClick={() => onConfirm(slot, centerId, note)}>
        {busy ? "Booking..." : "Confirm this time"}
      </button>
    </div>
  );
}

export default function ServiceResponse({ token, intent }) {
  const [view, setView] = useState(null);
  const [state, setState] = useState("loading"); // loading | ready | invalid | error
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [showPicker, setShowPicker] = useState(intent === "schedule");
  const [confirmDecline, setConfirmDecline] = useState(false);
  const acceptRef = useRef(null);

  const load = useCallback(async () => {
    try {
      setView(await apiJson(`/respond/${encodeURIComponent(token)}`));
      setState("ready");
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setState("invalid");
      else {
        setError(err.message);
        setState("error");
      }
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (intent === "accept" && acceptRef.current) acceptRef.current.focus();
  }, [intent, state]);

  const submit = async (body, key) => {
    setBusy(key);
    setError("");
    try {
      const out = await apiJson(`/respond/${encodeURIComponent(token)}`, { method: "POST", body: JSON.stringify(body) });
      setMessage(out.message);
      setView(out.request);
    } catch (err) {
      setError(err.message);
      if (err.status === 409 || err.status === 410) load();
    } finally {
      setBusy("");
    }
  };

  if (state === "loading") return <Shell><div className="sr-card sr-center">Loading your service alert...</div></Shell>;
  if (state === "invalid")
    return (
      <Shell>
        <div className="sr-card sr-center">
          <h2>This link is not valid</h2>
          <p className="sr-muted">Please use the most recent email from AutoGuard, or contact your service centre.</p>
        </div>
      </Shell>
    );
  if (state === "error")
    return (
      <Shell>
        <div className="sr-card sr-center">
          <h2>We could not load this page</h2>
          <p className="sr-muted">{error}</p>
          <button type="button" className="sr-btn sr-btn-primary" onClick={load}>Try again</button>
        </div>
      </Shell>
    );

  const v = view;
  const car = `${v.vehicle.year} ${v.vehicle.make} ${v.vehicle.model}`;
  const answered = v.status !== "Awaiting Owner";
  const booked = v.status === "Accepted" || v.status === "Scheduled";

  return (
    <Shell>
      <section className="sr-card">
        <span className={`sr-pill sr-pill-${v.status.toLowerCase().replace(/\s+/g, "-")}`}>
          {v.status === "Awaiting Owner" ? "Action required" : v.status}
        </span>
        <h1 className="sr-owner-title">
          {booked ? "Your appointment is scheduled" : v.status === "Declined" ? "No appointment booked" : v.status === "Expired" ? "This alert has expired" : "Immediate service recommended"}
        </h1>
        <p className="sr-muted" style={{ marginTop: 4 }}>
          Hello {v.owner_first_name} - {car} ({v.vehicle.registration_number})
        </p>
        {message && <div className="sr-alert sr-alert-green" role="status">{message}</div>}
        {error && <div className="sr-alert sr-alert-red" role="alert">{error}</div>}
      </section>

      {v.status === "Expired" && (
        <section className="sr-card">
          <p>
            This link has expired. If the issue is still present, AutoGuard will send a new alert. If you are worried
            about your vehicle, contact your service centre directly.
          </p>
        </section>
      )}

      {booked && v.final && (
        <section className="sr-card">
          <div className="sr-booked">
            <div>
              <div className="sr-label">Date and time</div>
              <div className="sr-big">{v.final.slot_label}</div>
            </div>
            <div>
              <div className="sr-label">Service centre</div>
              <div className="sr-big">{v.final.center_name}</div>
              <div className="sr-muted">{v.final.center_location}</div>
            </div>
          </div>
          <p className="sr-muted">
            The service centre has been sent your vehicle details and an approximate requirement list. You will also
            receive a confirmation email.
          </p>
          <a className="sr-btn sr-btn-primary" href={`${API}/respond/${encodeURIComponent(token)}/pdf`} download>
            ⬇ Download appointment summary (PDF)
          </a>
        </section>
      )}

      {!booked && v.status !== "Expired" && (
        <section className="sr-card">
          <h3 className="sr-section-title">What we noticed</h3>
          <ul className="sr-list">
            {v.findings.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
          <Readings readings={v.readings} />
          {!answered && (
            <p style={{ marginTop: 10 }}>
              <a href={`${API}/respond/${encodeURIComponent(token)}/pdf`} download className="sr-link">
                ⬇ Download this alert as PDF
              </a>
            </p>
          )}
        </section>
      )}

      {!answered && (
        <section className="sr-card">
          <h3 className="sr-section-title">Proposed appointment</h3>
          <div className="sr-booked">
            <div>
              <div className="sr-label">Date and time</div>
              <div className="sr-big">{v.proposed.slot_label}</div>
            </div>
            <div>
              <div className="sr-label">Service centre</div>
              <div className="sr-big">{v.proposed.center_name}</div>
              <div className="sr-muted">{v.proposed.center_location}</div>
            </div>
          </div>
          <p className="sr-muted">
            {v.service_types.join(" + ")} · {v.labour_text} · respond before {v.expires_label}. Nothing is booked until you choose below.
          </p>

          <div className="sr-actions sr-wrap">
            <button
              ref={acceptRef}
              type="button"
              className="sr-btn sr-btn-success"
              disabled={Boolean(busy)}
              onClick={() => submit({ action: "accept" }, "accept")}
            >
              {busy === "accept" ? "Accepting..." : "Accept this appointment"}
            </button>
            <button type="button" className="sr-btn" onClick={() => setShowPicker((s) => !s)} aria-expanded={showPicker}>
              Choose a different time
            </button>
            {!confirmDecline ? (
              <button type="button" className="sr-btn sr-btn-ghost" onClick={() => setConfirmDecline(true)}>
                Not now
              </button>
            ) : (
              <span className="sr-inline-actions">
                <span className="sr-muted">Skip this service?</span>
                <button type="button" className="sr-btn sr-btn-small sr-btn-danger" disabled={Boolean(busy)} onClick={() => submit({ action: "decline" }, "decline")}>
                  Yes, decline
                </button>
                <button type="button" className="sr-btn sr-btn-small" onClick={() => setConfirmDecline(false)}>
                  Cancel
                </button>
              </span>
            )}
          </div>

          {showPicker && (
            <SlotPicker
              slots={v.slots}
              proposed={v.proposed}
              busy={busy === "schedule"}
              onConfirm={(slot, centerId, note) => submit({ action: "schedule", slot, center_id: centerId, note }, "schedule")}
            />
          )}

          <div className="sr-alert sr-alert-amber" style={{ marginTop: 16 }}>
            <strong>Safety first:</strong> if you see a warning light, smoke, a burning smell, or the vehicle loses power,
            pull over safely and contact your service centre or roadside assistance.
          </div>
        </section>
      )}

      {v.status === "Declined" && (
        <section className="sr-card">
          <p>
            No appointment was booked. If the issue persists, AutoGuard may send another alert later. You can contact
            your service centre any time. Proposed slot was {formatSlot(v.proposed.slot)}.
          </p>
        </section>
      )}
    </Shell>
  );
}
