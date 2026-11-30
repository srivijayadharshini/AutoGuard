// Shared API helpers for the registration / service-request screens.
//
// Dev   : talks to the FastAPI server on 127.0.0.1:8000 (unchanged from before).
// Prod  : same-origin "/api" (the backend serves the built frontend), or set VITE_API_URL at build time
//         when the frontend and backend are hosted separately.
export const API =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "http://127.0.0.1:8000/api" : "/api");

const KEY_NAME = "autoguard_admin_key";

export function getAdminKey() {
  try {
    return sessionStorage.getItem(KEY_NAME) || "";
  } catch {
    return "";
  }
}

export function setAdminKey(value) {
  try {
    if (value) sessionStorage.setItem(KEY_NAME, value);
    else sessionStorage.removeItem(KEY_NAME);
  } catch {
    /* storage unavailable - key just won't persist */
  }
}

// When the backend has AUTOGUARD_ADMIN_KEY set, attach it to every API call - including the existing
// fetch() calls in App.jsx - without touching them.
if (typeof window !== "undefined" && !window.__autoguardFetchPatched) {
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const url = typeof input === "string" ? input : input?.url || "";
    const key = getAdminKey();
    if (key && url.startsWith(API)) {
      const headers = new Headers(init.headers || {});
      headers.set("X-Admin-Key", key);
      return nativeFetch(input, { ...init, headers });
    }
    return nativeFetch(input, init);
  };
  window.__autoguardFetchPatched = true;
}

export class ApiError extends Error {
  constructor(message, status, errors) {
    super(message);
    this.status = status;
    this.errors = errors || {};
  }
}

export async function apiJson(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* non-JSON body */
  }
  if (!response.ok) {
    const detail = data?.detail;
    if (detail && typeof detail === "object") {
      throw new ApiError(detail.message || "Request failed", response.status, detail.errors);
    }
    throw new ApiError(detail || `Request failed (${response.status})`, response.status);
  }
  return data;
}

// Download a PDF through fetch so the admin key header is included, then hand it to the browser.
export async function downloadPdf(path, fallbackName = "autoguard.pdf") {
  const response = await fetch(`${API}${path}`);
  if (!response.ok) {
    let message = `Download failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") message = data.detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, response.status);
  }
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = match ? match[1] : fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function formatSlot(slot) {
  if (!slot) return "-";
  const date = new Date(slot.replace(" ", "T"));
  if (Number.isNaN(date.getTime())) return slot;
  return date.toLocaleString([], {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatTime(iso) {
  if (!iso) return "-";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}
