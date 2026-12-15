import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Me, PaymentRequestOut, RequestStatus } from "../api/types";
import DecisionBadge, { ExtraStatus } from "../components/DecisionBadge";
import { ErrorBox, PageTitle } from "../components/MetricCards";
import { usePolling } from "../hooks/usePolling";
import { dt, dzd, parseDzdToCentimes, STATUS_FR } from "../lib/format";
import { RequireRole } from "./guard";

type Hist = { id: string; payer_user_id: string; amount_centimes: number; decision: string | null; status: string; created_at: string; source: string };

function MerchantInner() {
  const [me, setMe] = useState<Me | null>(null);
  const [amount, setAmount] = useState("1850");
  const [req, setReq] = useState<PaymentRequestOut | null>(null);
  const [qr, setQr] = useState<string>("");
  const [st, setSt] = useState<RequestStatus | null>(null);
  const [hist, setHist] = useState<Hist[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());

  const refresh = async () => {
    setMe(await api<Me>("/api/me"));
    setHist(await api<Hist[]>("/api/merchant/payments?limit=15"));
  };
  useEffect(() => { refresh().catch((e) => setErr(e.message)); }, []);

  const payLink = req ? `${window.location.origin}/pay/${req.token}` : "";
  useEffect(() => { if (payLink) QRCode.toDataURL(payLink, { width: 400, margin: 2 }).then(setQr); }, [payLink]);
  const localOnly = ["localhost", "127.0.0.1", "::1", "[::1]"].includes(window.location.hostname);

  const active = !!req && (!st || st.status === "PENDING");
  usePolling(async () => {
    if (!req) return;
    const s = await api<RequestStatus>(`/api/merchant/payment-requests/${req.token}`);
    setSt(s);
    if (s.status !== "PENDING") await refresh();
  }, 1500, active);
  usePolling(() => setNow(Date.now()), 1000, active);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    const c = parseDzdToCentimes(amount);
    if (c === null) { setErr("Montant invalide (ex. 1850 ou 1850,50)."); return; }
    try {
      const r = await api<PaymentRequestOut>("/api/merchant/payment-requests", { method: "POST", body: { amount_centimes: c } });
      setReq(r); setSt(null); setQr("");
    } catch (e) { setErr((e as Error).message); }
  };
  const left = req ? Math.max(0, Math.floor((new Date(req.expires_at).getTime() - now) / 1000)) : 0;

  return (
    <div>
      <PageTitle title={me?.merchant?.name ?? "Commerçant"} sub={<>Solde du portefeuille simulé : <strong data-testid="merchant-balance">{dzd(me?.wallet?.balance_centimes)}</strong> · compte {me?.wallet?.account_id}</>} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-3 font-semibold">Nouvelle demande de paiement</h2>
          <form onSubmit={create} className="flex items-end gap-2">
            <div className="flex-1">
              <label className="label" htmlFor="amount">Montant (DZD)</label>
              <input id="amount" className="input text-lg" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
            </div>
            <button className="btn-primary" type="submit" data-testid="create-request">Générer le QR</button>
          </form>
          <p className="mt-2 text-xs text-slate-500">QR dynamique unique, valable 5 minutes, utilisable une seule fois. Le montant est enregistré côté serveur : le client ne peut pas le modifier.</p>
          <div className="mt-3"><ErrorBox error={err} /></div>
          {req && (
            <div className="mt-5 flex flex-col items-center gap-3 border-t border-slate-100 pt-5" data-testid="qr-block">
              <div className="text-3xl font-bold tabular-nums">{dzd(req.amount_centimes)}</div>
              {qr && <img src={qr} alt="QR de paiement" className="aspect-square w-full max-w-[320px] rounded-xl bg-white p-2" />}
              {localOnly && <p className="note text-center" data-testid="localhost-warning">Ce QR pointe vers <strong>{window.location.host}</strong> : un téléphone ne pourra pas l'ouvrir. Ouvrez cette page par l'adresse du tunnel ou du Wi-Fi local.</p>}
              <a href={payLink} target="_blank" rel="noreferrer" className="max-w-full truncate text-xs text-brand-700 underline" data-testid="pay-link">{payLink}</a>
              <div className="flex flex-wrap items-center justify-center gap-2 text-sm">
                <span className="text-slate-500">Statut :</span>
                <strong className="rounded-full border border-slate-300 px-3 py-1" data-testid="request-status">{STATUS_FR[st?.status ?? "PENDING"]}</strong>
                {st?.payment && <DecisionBadge decision={st.payment.decision} />}
              </div>
              {(!st || st.status === "PENDING") && <div className="font-mono text-2xl tabular-nums text-slate-800" data-testid="countdown" aria-label="Temps restant">{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</div>}
              {(!st || st.status === "PENDING") && <div className="text-[11px] text-slate-500">Statut mis à jour automatiquement (interrogation toutes les 1,5 s)</div>}
              {st?.payment && <div className="text-sm" data-testid="request-payment-status">{STATUS_FR[st.payment.status]}</div>}
            </div>
          )}
        </div>
        <div className="card">
          <h2 className="mb-3 font-semibold">Derniers paiements reçus</h2>
          <table className="w-full"><thead><tr><th className="th">Date</th><th className="th">Client</th><th className="th">Montant</th><th className="th">Décision</th></tr></thead>
            <tbody>{hist.map((h) => (
              <tr key={h.id}><td className="td text-xs">{dt(h.created_at)}</td><td className="td">{h.payer_user_id}</td>
                <td className="td tabular-nums">{dzd(h.amount_centimes)}</td>
                <td className="td"><DecisionBadge decision={h.decision as never} /><ExtraStatus decision={h.decision as never} status={h.status} /></td></tr>
            ))}</tbody></table>
        </div>
      </div>
    </div>
  );
}

export default function Merchant() { return <RequireRole role="merchant"><MerchantInner /></RequireRole>; }
