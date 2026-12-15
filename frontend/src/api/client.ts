import type { Session } from "./types";

const KEY = "qrs_session";

/** Session de DÉMO par onglet (sessionStorage) : un onglet commerçant, un onglet client, un onglet analyste. */
export const session = {
  get(): Session | null {
    try { const s = sessionStorage.getItem(KEY); return s ? (JSON.parse(s) as Session) : null; } catch { return null; }
  },
  set(s: Session) {
    try { sessionStorage.setItem(KEY, JSON.stringify(s)); } catch { /* stockage indisponible */ }
    window.dispatchEvent(new Event("qrs-session"));
  },
  clear() {
    try { sessionStorage.removeItem(KEY); } catch { /* ignore */ }
    window.dispatchEvent(new Event("qrs-session"));
  },
};

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

export async function api<T>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const s = session.get();
  const res = await fetch(path, {
    method: opts.method ?? "GET",
    headers: {
      "Content-Type": "application/json",
      ...(s ? { Authorization: `Bearer ${s.session_token}` } : {}),
    },
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const msg = data?.message ?? (Array.isArray(data?.detail) ? "Entrée invalide." : data?.detail) ?? `Erreur ${res.status}`;
    if (res.status === 401) session.clear();
    throw new ApiError(res.status, data?.code ?? "ERROR", msg);
  }
  return data as T;
}

export async function login(user_id: string): Promise<Session> {
  const s = await api<Session>("/api/demo/login", { method: "POST", body: { user_id } });
  session.set(s);
  return s;
}

/** UUID v4 même hors contexte sécurisé (accès par IP du réseau local, sans HTTPS). */
export function uuid(): string {
  const b = new Uint8Array(16);
  crypto.getRandomValues(b);
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
