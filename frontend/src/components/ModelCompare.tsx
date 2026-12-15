import type { SystemMetrics } from "../api/types";
import { dec, num, pct, SYSTEM_FR } from "../lib/format";

export default function ModelCompare({ systems, production }: { systems: Record<string, SystemMetrics>; production: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full" data-testid="model-compare"><thead><tr>
        <th className="th">Système</th><th className="th">Précision</th><th className="th">Rappel</th><th className="th">F1</th>
        <th className="th">Fraudes signalées</th><th className="th">Légitimes signalés à tort</th><th className="th">Fraudes manquées</th>
        <th className="th">Taux de fausses alertes</th><th className="th">AP</th></tr></thead>
        <tbody>{Object.entries(systems).map(([k, s]) => (
          <tr key={k} className={k === production ? "bg-brand-50 font-semibold" : ""}>
            <td className="td">{SYSTEM_FR[k] ?? k}</td><td className="td tabular-nums">{dec(s.test.precision)}</td>
            <td className="td tabular-nums">{dec(s.test.recall)}</td><td className="td tabular-nums">{dec(s.test.f1)}</td>
            <td className="td tabular-nums">{num(s.test.fraudes_signalees)}</td><td className="td tabular-nums">{num(s.test.legitimes_signales_a_tort)}</td>
            <td className="td tabular-nums">{num(s.test.fraudes_manquees)}</td><td className="td tabular-nums">{pct(s.test.taux_fausses_alertes, 2)}</td>
            <td className="td tabular-nums">{dec(s.test_courbe_pr.average_precision)}</td></tr>))}</tbody></table>
    </div>
  );
}
