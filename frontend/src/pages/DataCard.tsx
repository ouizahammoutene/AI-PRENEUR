import { PageTitle } from "../components/MetricCards";
import KnownLeak from "../components/KnownLeak";
import { FAMILY_FR } from "../lib/format";

export default function DataCard() {
  return (
    <div className="max-w-3xl space-y-4">
      <PageTitle title="Données utilisées" />
      <KnownLeak />
      <div className="card space-y-3 text-sm leading-relaxed">
        <p><strong>Toutes les données sont synthétiques.</strong> Elles ont été produites par notre générateur (dossier <code>backend/sim</code>) :
          2 000 clients, 320 commerçants, 10 wilayas, 60 jours, 113 217 paiements, dont 1,34 % de fraudes injectées. Elles ne sont ni réelles ni
          représentatives des paiements QR en Algérie.</p>
        <p>Pour la démo, l'historique est décalé pour se terminer la veille d'aujourd'hui ; les paiements faits pendant la démo s'y ajoutent.</p>
        <p>Familles de fraude simulées : {["static_qr_swap", "burst_new_device", "mule_fanin", "unusual_amount"].map((f) => FAMILY_FR[f]).join(", ")} ;
          réservées au test (jamais vues à l'entraînement) : {FAMILY_FR.beneficiary_mismatch_dynamic}, {FAMILY_FR.impossible_travel}.</p>
        <p>Des paiements légitimes « difficiles » (nouveau téléphone, gros achat, voyage, nouveau commerce populaire…) servent à mesurer les fausses alertes.</p>
        <p className="text-slate-500">Méthode complète : <code>docs/DATA_CARD.md</code>. Métriques et limites : <code>docs/METRICS.md</code>.</p>
      </div>
    </div>
  );
}
