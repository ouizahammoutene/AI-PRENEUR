import type { LabSystem } from "../api/types";
import { dec, num, pct, SYSTEM_FR } from "../lib/format";

export default function ScenarioResultsTable({ systems }: { systems: Record<string, LabSystem> }) {
  return (
    <table className="w-full" data-testid="lab-results"><thead><tr>
      <th className="th">Système</th><th className="th">Rappel</th><th className="th">Précision</th><th className="th">F1</th>
      <th className="th">Fraudes signalées</th><th className="th">Fraudes manquées</th><th className="th">Légitimes signalés à tort</th>
      <th className="th">Taux de fausses alertes</th></tr></thead>
      <tbody>{Object.entries(systems).map(([k, s]) => (
        <tr key={k} className={k === "candidat" ? "bg-violet-50 font-semibold" : k === "production" ? "bg-brand-50" : ""} data-testid={`lab-row-${k}`}>
          <td className="td">{SYSTEM_FR[k] ?? k}</td><td className="td tabular-nums">{dec(s.metriques.recall)}</td>
          <td className="td tabular-nums">{dec(s.metriques.precision)}</td><td className="td tabular-nums">{dec(s.metriques.f1)}</td>
          <td className="td tabular-nums">{num(s.metriques.fraudes_signalees)}</td><td className="td tabular-nums">{num(s.metriques.fraudes_manquees)}</td>
          <td className="td tabular-nums">{num(s.metriques.legitimes_signales_a_tort)}</td>
          <td className="td tabular-nums">{pct(s.metriques.taux_fausses_alertes, 2)}</td></tr>))}</tbody></table>
  );
}
