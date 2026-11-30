import { useEffect, useState } from "react";
import { API, apiJson, getAdminKey, setAdminKey } from "./api.js";
import "./service.css";

// Shows a small sign in box only when the backend has AUTOGUARD_ADMIN_KEY set.
// Otherwise it renders the dashboard immediately, exactly as before.
export default function AdminGate({ children }) {
  const [state, setState] = useState("checking"); // checking | open | locked
  const [key, setKey] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const health = await fetch(`${API}/health`).then((r) => r.json());
        if (!health.auth_required) return !cancelled && setState("open");
        if (getAdminKey()) {
          try {
            await apiJson("/auth-check");
            return !cancelled && setState("open");
          } catch {
            setAdminKey("");
          }
        }
        if (!cancelled) setState("locked");
      } catch {
        // Backend unreachable: let the dashboard show its own connection error panel.
        if (!cancelled) setState("open");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const submit = async (event) => {
    event.preventDefault();
    setAdminKey(key.trim());
    try {
      await apiJson("/auth-check");
      setState("open");
    } catch {
      setAdminKey("");
      setError("That admin key was not accepted.");
    }
  };

  if (state === "open") return children;
  if (state === "checking") {
    return (
      <div className="sr-standalone">
        <div className="sr-card sr-center">Connecting to AutoGuard...</div>
      </div>
    );
  }
  return (
    <div className="sr-standalone">
      <form className="sr-card sr-login" onSubmit={submit}>
        <div className="sr-brand">AutoGuard</div>
        <h2>Admin sign-in</h2>
        <p className="sr-muted">Enter the admin key configured on the server to open the dashboard.</p>
        <input
          type="password"
          autoFocus
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder="Admin key"
          aria-label="Admin key"
        />
        {error && <div className="sr-alert sr-alert-red">{error}</div>}
        <button type="submit" className="sr-btn sr-btn-primary" disabled={!key.trim()}>
          Open dashboard
        </button>
      </form>
    </div>
  );
}
