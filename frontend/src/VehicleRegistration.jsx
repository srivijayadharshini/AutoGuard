import { useCallback, useEffect, useState } from "react";
import { apiJson, formatTime } from "./api.js";
import "./service.css";

const EMPTY = {
  registration_number: "",
  owner_name: "",
  owner_email: "",
  owner_phone: "",
  make: "",
  model: "",
  year: "",
  fuel_type: "Petrol",
  odometer_km: "",
  vin: "",
  city: "",
  preferred_center_id: "",
};

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function validate(f) {
  const e = {};
  const reg = f.registration_number.replace(/[\s-]/g, "").toUpperCase();
  if (!/^[A-Z0-9]{4,14}$/.test(reg)) e.registration_number = "Enter the number plate, e.g. TN37AB1234.";
  if (f.owner_name.trim().length < 2) e.owner_name = "Enter the owner's name.";
  if (!EMAIL_RE.test(f.owner_email.trim())) e.owner_email = "Enter a valid email - service alerts are sent here.";
  if (f.owner_phone.trim() && !/^\+?[0-9][0-9 -]{6,17}$/.test(f.owner_phone.trim())) {
    e.owner_phone = "Enter a valid phone number.";
  }
  if (!f.make.trim()) e.make = "Enter the make.";
  if (!f.model.trim()) e.model = "Enter the model.";
  const year = Number(f.year);
  if (!Number.isInteger(year) || year < 1990 || year > new Date().getFullYear() + 1) {
    e.year = `Year between 1990 and ${new Date().getFullYear() + 1}.`;
  }
  if (f.odometer_km !== "" && (!/^\d+$/.test(String(f.odometer_km)) || Number(f.odometer_km) > 2000000)) {
    e.odometer_km = "Whole kilometres, 0 to 2,000,000.";
  }
  if (f.vin.trim() && !/^[A-HJ-NPR-Z0-9]{17}$/i.test(f.vin.trim())) {
    e.vin = "17 characters (no I, O or Q).";
  }
  if (f.city.trim().length < 2) e.city = "Enter the city.";
  return e;
}

function Field({ label, error, hint, children, wide }) {
  return (
    <label className={`sr-field ${wide ? "sr-wide" : ""} ${error ? "sr-has-error" : ""}`}>
      <span className="sr-label">{label}</span>
      {children}
      {error ? <span className="sr-error">{error}</span> : hint ? <span className="sr-hint">{hint}</span> : null}
    </label>
  );
}

const STEPS = [
  ["1", "Register vehicle", "Owner and vehicle details"],
  ["2", "Live monitoring", "Telemetry and health scoring"],
  ["3", "Fault detected", "Owner emailed with a proposed slot"],
  ["4", "Owner responds", "Accept or schedule another time"],
  ["5", "Service centre notified", "Job card with approximate requirements"],
];

export function WorkflowStepper({ active = 1 }) {
  return (
    <ol className="sr-stepper" aria-label="Service workflow">
      {STEPS.map(([n, title, sub]) => (
        <li key={n} className={Number(n) === active ? "sr-step sr-step-active" : "sr-step"}>
          <span className="sr-step-num">{n}</span>
          <span>
            <strong>{title}</strong>
            <small>{sub}</small>
          </span>
        </li>
      ))}
    </ol>
  );
}

export default function VehicleRegistration({ onOpenMonitoring, onOpenRequests }) {
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState(null);
  const [vehicles, setVehicles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null); // {type, text}

  const load = useCallback(async () => {
    try {
      const [list, info] = await Promise.all([apiJson("/registered-vehicles"), apiJson("/workflow/status")]);
      setVehicles(list.vehicles || []);
      setStatus(info);
    } catch {
      /* backend may still be starting; the next poll retries */
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [load]);

  const set = (key) => (event) => {
    setForm((prev) => ({ ...prev, [key]: event.target.value }));
    if (errors[key]) setErrors((prev) => ({ ...prev, [key]: undefined }));
  };

  const submit = async (event) => {
    event.preventDefault();
    const found = validate(form);
    setErrors(found);
    if (Object.keys(found).length) {
      setNotice({ type: "red", text: "Please correct the highlighted fields." });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      const body = {
        ...form,
        registration_number: form.registration_number.trim(),
        year: Number(form.year),
        odometer_km: form.odometer_km === "" ? 0 : Number(form.odometer_km),
      };
      const data = await apiJson("/registered-vehicles", { method: "POST", body: JSON.stringify(body) });
      setNotice({ type: "green", text: data.message, done: true });
      setForm(EMPTY);
      setErrors({});
      load();
    } catch (err) {
      if (err.errors && Object.keys(err.errors).length) setErrors(err.errors);
      setNotice({ type: "red", text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const demo = async (vehicleId, action) => {
    try {
      const data = await apiJson(`/registered-vehicles/${vehicleId}/${action}`, { method: "POST" });
      setNotice({ type: "blue", text: data.message });
      load();
    } catch (err) {
      setNotice({ type: "red", text: err.message });
    }
  };

  const centers = status?.service_centers || [];
  const fuels = status?.fuel_types || ["Petrol", "Diesel", "Electric", "Hybrid", "CNG"];
  const emailReady = Boolean(status?.email?.provider);

  return (
    <div className="sr-page">
      <section className="welcome">
        <div>
          <h2>Vehicle Registration</h2>
          <p>
            Register a vehicle and its owner. It joins live monitoring immediately; if a fault needing prompt
            service is detected, the owner is emailed a proposed appointment to accept or reschedule.
          </p>
        </div>
        <div className="welcome-tag">STEP 1 OF 5</div>
      </section>

      <WorkflowStepper active={1} />

      {status && !emailReady && (
        <div className="sr-alert sr-alert-amber" role="status">
          <strong>Email is not configured.</strong> Vehicles will still be monitored and requests created, but no
          email is sent until SMTP or Resend settings are added to <code>backend/.env</code>.
        </div>
      )}

      {notice && (
        <div className={`sr-alert sr-alert-${notice.type}`} role="status">
          {notice.text}
          {notice.done && (
            <span className="sr-inline-actions">
              <button type="button" className="sr-btn sr-btn-small" onClick={onOpenMonitoring}>
                Open Live Monitoring
              </button>
            </span>
          )}
        </div>
      )}

      <form className="sr-card" onSubmit={submit} noValidate>
        <h3 className="sr-section-title">Owner details</h3>
        <div className="sr-grid">
          <Field label="Owner name" error={errors.owner_name}>
            <input value={form.owner_name} onChange={set("owner_name")} placeholder="Asha Raman" autoComplete="name" />
          </Field>
          <Field label="Owner email" error={errors.owner_email} hint="Service alerts and confirmations are sent here">
            <input
              type="email"
              value={form.owner_email}
              onChange={set("owner_email")}
              placeholder="owner@example.com"
              autoComplete="email"
            />
          </Field>
          <Field label="Phone (optional)" error={errors.owner_phone} hint="Shared with the service centre">
            <input value={form.owner_phone} onChange={set("owner_phone")} placeholder="+91 98765 43210" autoComplete="tel" />
          </Field>
          <Field label="City" error={errors.city}>
            <input value={form.city} onChange={set("city")} placeholder="Coimbatore" />
          </Field>
        </div>

        <h3 className="sr-section-title">Vehicle details</h3>
        <div className="sr-grid">
          <Field label="Registration number" error={errors.registration_number} hint="Spaces and dashes are ignored">
            <input
              value={form.registration_number}
              onChange={set("registration_number")}
              placeholder="TN37 AB 1234"
              style={{ textTransform: "uppercase" }}
            />
          </Field>
          <Field label="Make" error={errors.make}>
            <input value={form.make} onChange={set("make")} placeholder="Hyundai" />
          </Field>
          <Field label="Model" error={errors.model}>
            <input value={form.model} onChange={set("model")} placeholder="Creta" />
          </Field>
          <Field label="Model year" error={errors.year}>
            <input inputMode="numeric" value={form.year} onChange={set("year")} placeholder="2022" />
          </Field>
          <Field label="Fuel / drive" error={errors.fuel_type}>
            <select value={form.fuel_type} onChange={set("fuel_type")}>
              {fuels.map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </Field>
          <Field label="Odometer (km)" error={errors.odometer_km}>
            <input inputMode="numeric" value={form.odometer_km} onChange={set("odometer_km")} placeholder="18250" />
          </Field>
          <Field label="VIN (optional)" error={errors.vin} hint="17 characters">
            <input value={form.vin} onChange={set("vin")} placeholder="MALHB51CLNM123456" style={{ textTransform: "uppercase" }} />
          </Field>
          <Field label="Preferred service centre" error={errors.preferred_center_id} hint="Used for the proposed appointment">
            <select value={form.preferred_center_id} onChange={set("preferred_center_id")}>
              <option value="">No preference (earliest available)</option>
              {centers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} - {c.location}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <div className="sr-actions">
          <button type="submit" className="sr-btn sr-btn-primary" disabled={busy}>
            {busy ? "Registering..." : "Register vehicle"}
          </button>
          <button type="button" className="sr-btn" onClick={() => { setForm(EMPTY); setErrors({}); setNotice(null); }}>
            Clear form
          </button>
        </div>
      </form>

      <section className="sr-card">
        <div className="sr-card-head">
          <div>
            <h3 className="sr-section-title" style={{ margin: 0 }}>
              Registered vehicles ({vehicles.length})
            </h3>
            <p className="sr-muted">Live health from the monitoring engine. Owners are emailed only for registered vehicles.</p>
          </div>
          <button type="button" className="sr-btn" onClick={onOpenRequests}>
            View service requests
          </button>
        </div>

        {vehicles.length === 0 ? (
          <div className="empty-state">
            <strong>No registered vehicles yet</strong>
            <p>Register your first vehicle above to start owner-notified monitoring.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Vehicle</th>
                  <th>Owner</th>
                  <th>Live health</th>
                  <th>Latest service request</th>
                  <th>Registered</th>
                  {status?.demo_tools && <th>Demo tools</th>}
                </tr>
              </thead>
              <tbody>
                {vehicles.map((v) => (
                  <tr key={v.vehicle_id}>
                    <td>
                      <div className="sr-vname">
                        {v.year} {v.make} {v.model}
                      </div>
                      <div className="sr-muted">
                        {v.registration_number} · {v.vehicle_id} · {v.fuel_type}
                      </div>
                    </td>
                    <td>
                      <div>{v.owner_name}</div>
                      <div className="sr-muted">{v.owner_email}</div>
                    </td>
                    <td>
                      {v.live?.status ? (
                        <>
                          <span className={`sr-pill sr-health-${String(v.live.status).toLowerCase()}`}>{v.live.status}</span>{" "}
                          <span className="sr-muted">{v.live.health}%</span>
                        </>
                      ) : (
                        "-"
                      )}
                    </td>
                    <td>
                      {v.latest_request ? (
                        <span className={`sr-pill sr-pill-${v.latest_request.status.toLowerCase().replace(/\s+/g, "-")}`}>
                          {v.latest_request.status}
                        </span>
                      ) : (
                        <span className="sr-muted">None</span>
                      )}
                    </td>
                    <td>{formatTime(v.registered_at)}</td>
                    {status?.demo_tools && (
                      <td>
                        <div className="sr-inline-actions">
                          <button type="button" className="sr-btn sr-btn-small sr-btn-danger" onClick={() => demo(v.vehicle_id, "simulate-fault")}>
                            Simulate fault
                          </button>
                          <button type="button" className="sr-btn sr-btn-small" onClick={() => demo(v.vehicle_id, "reset-telemetry")}>
                            Reset
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {status?.demo_tools && (
          <p className="sr-hint" style={{ marginTop: 10 }}>
            Demo tools inject fault readings so you can watch the full flow without waiting. Disable them in
            production with <code>AUTOGUARD_DEMO_TOOLS=0</code>.
          </p>
        )}
      </section>
    </div>
  );
}
