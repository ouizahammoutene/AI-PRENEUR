/** Bandeau de transparence : fuite connue du générateur synthétique (distance payeur-commerçant). */
export default function KnownLeak({ compact = false }: { compact?: boolean }) {
  if (compact) return <span className="ml-1 rounded bg-orange-100 px-1 text-[10px] font-semibold text-orange-900" title="Aucun paiement légitime à plus de 0,71 km du commerçant ; toutes les transactions de mule sont au-delà.">fuite connue</span>;
  return (
    <div className="rounded-lg border border-orange-300 bg-orange-50 px-4 py-2 text-sm text-orange-950" data-testid="known-leak">
      <strong>Résultat influencé par une fuite connue.</strong> La feature <code>dist_payer_merchant_km</code> reste dans le modèle :
      dans les données synthétiques, aucun paiement légitime n'a lieu à plus de 0,71 km du commerçant, alors que toutes les
      transactions de mule sont au-delà. Le rappel « mule » de 100 % mesure cet artefact du générateur, pas une capacité de détection.
    </div>
  );
}
