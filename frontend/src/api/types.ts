export type Role = "payer" | "merchant" | "analyst";
export type Decision = "AUTHORIZE" | "REVIEW" | "BLOCK";
export type PaymentStatus = "SETTLED" | "HELD_REVIEW" | "BLOCKED" | "REJECTED_FUNDS";
export type Verdict = "CONFIRMED_FRAUD" | "LEGITIMATE" | "TRANSFERRED";

export interface DemoAccount { user_id: string; label: string; description: string; role: Role; display_name: string }
export interface Session { session_token: string; user_id: string; role: Role; display_name: string }
export interface Me {
  id: string; role: Role; display_name: string; home_wilaya: string | null;
  wallet: { account_id: string; balance_centimes: number } | null;
  merchant?: { id: string; name: string; category: string; wilaya: string } | null;
  usual_device?: { device_id: string; device_os: string } | null;
  last_location?: { lat: number; lon: number } | null;
}
export interface Reason { code: string; label: string; weight: number }
export interface PaymentRequestOut {
  token: string; pay_url: string; merchant_id: string; amount_centimes: number; expires_at: string; status: string;
}
export interface RequestStatus {
  token: string; merchant_id: string; amount_centimes: number; status: string; created_at: string; expires_at: string;
  payment: { id: string; decision: Decision; status: PaymentStatus; created_at: string } | null;
}
export interface PayView {
  merchant_id: string; merchant_name: string; merchant_category: string; merchant_wilaya: string;
  merchant_lat: number; merchant_lon: number; amount_centimes: number; expires_at: string; status: string;
}
export interface ConfirmOut {
  payment_id: string; decision: Decision; status: PaymentStatus; status_label: string; amount_centimes: number;
  merchant_id: string; merchant_name: string; score: number; reasons: Reason[]; model_version: string;
  payer_balance_centimes: number; created_at: string; idempotent_replay: boolean;
}
export interface HardCaseOut {
  scenario: string; payer_id: string; merchant_id: string; new_device_id: string; note: string;
  results: { payment_id: string; amount_centimes: number; decision: Decision; status: PaymentStatus; score: number; reasons: Reason[] }[];
}
export interface WalletHistory {
  account_id: string; balance_centimes: number;
  entries: { payment_id: string; delta_centimes: number; balance_after_centimes: number; created_at: string; merchant_id: string; payer_user_id: string }[];
  live_payments: { id: string; merchant_id: string; amount_centimes: number; decision: Decision; status: PaymentStatus; created_at: string }[];
}
export interface QueueItem {
  alert_id: number; decision: Decision; alert_status: string; created_at: string; payment_id: string; payer_user_id: string;
  merchant_id: string; merchant_name: string; amount_centimes: number; score: number; reasons: Reason[];
}
export interface TxItem {
  id: string; created_at: string; payer_user_id: string; merchant_id: string; merchant_name: string; amount_centimes: number;
  decision: Decision | null; status: PaymentStatus; score: number | null; source: string; device_id: string | null;
  alert_id: number | null; alert_status: string | null; verdict: Verdict | null;
}
export interface ScoreBreakdown {
  enregistre: boolean; score_affiche: number | null; probabilite_modele: number | null; seuil_review: number | null;
  seuil_block: number | null; garde_fous_plancher: string[] | null; decision: Decision; features: Record<string, number | null> | null;
}
export interface PaymentDetail {
  score_breakdown: ScoreBreakdown | null;
  id: string; created_at: string; payer_user_id: string; merchant_id: string; merchant_name: string; merchant_category: string;
  merchant_wilaya: string; merchant_account_id: string; beneficiary_account_id: string | null; amount_centimes: number;
  qr_type: string | null; qr_age_s: number | null; device_id: string | null; device_os: string | null;
  payer_lat: number | null; payer_lon: number | null; score: number | null; decision: Decision | null; model_version: string | null;
  status: PaymentStatus; source: string; reasons: Reason[]; payer_home_wilaya: string;
  alert: { id: number; decision: Decision; status: string; created_at: string } | null;
  verdicts: { verdict: Verdict; analyst: string; comment: string; simulated: number; created_at: string }[];
  ledger: { wallet_id: number; delta_centimes: number; balance_after_centimes: number; created_at: string }[];
  payer_context: { n: number; n_devices: number; n_merchants: number; device_seen_before: number };
  payer_recent: { id: string; created_at: string; merchant_id: string; amount_centimes: number; device_id: string | null; decision: Decision | null; status: PaymentStatus }[];
}
export interface Bucket { total: number; REVIEW: number; BLOCK: number; montant_centimes: number }
export interface Reports {
  alertes_total: number;
  humain: { fraudes_confirmees: Bucket; fausses_alertes: Bucket; en_attente: Bucket };
  simule: { fraudes_confirmees: Bucket; fausses_alertes: Bucket };
  paiements_en_direct: { decision: Decision; status: PaymentStatus; n: number; amt: number }[];
  definitions: Record<string, string>;
  evaluation_hors_ligne?: { source: string; fraudes_signalees: number; legitimes_signales_a_tort: number; fraudes_manquees: number; precision: number; rappel: number };
}
export interface AuditEntry { id: number; ts: string; actor: string; action: string; entity_type: string; entity_id: string; details: Record<string, unknown> }
export interface BinMetrics {
  precision: number; recall: number; f1: number; fraudes_signalees: number; legitimes_signales_a_tort: number;
  fraudes_manquees: number; legitimes_autorises: number; taux_fausses_alertes: number; taux_alertes: number;
  matrice_confusion: { vrai_fraude: { signale: number; autorise: number }; vrai_legitime: { signale: number; autorise: number } };
  decisions_par_label: Record<string, { fraude: number; legitime: number }>;
}
export interface SystemMetrics {
  seuils: { review_threshold: number; block_threshold: number; policy: { max_alert_rate: number; block_min_precision: number } } | null;
  validation: BinMetrics; test: BinMetrics;
  test_par_famille: Record<string, { transactions: number; rappel_transactions: number; bloquees: number; attaques: number; attaques_detectees: number; reservee_au_test: boolean }>;
  test_legitimes_difficiles: Record<string, { transactions: number; signales_a_tort: number; taux_signales: number }>;
  test_courbe_pr: { average_precision: number; points: { recall: number; precision: number; threshold: number }[] };
}
export interface ModelMetrics {
  metrics: {
    version: string; backend: string; production_system: string; genere_le: string; avertissement: string;
    donnees: { transactions: number; fraudes: number; par_split: Record<string, { transactions: number; fraudes: number }>; familles_reservees_au_test: string[] };
    regles: { garde_fous: string[]; regles_de_politique: string[]; critere: string; garde_fous_initiaux?: string[]; signaux_non_bloquants?: string[];
      stats_validation: Record<string, { declenchements: number; fraudes: number; precision: number | null }>;
      stats_test: Record<string, { declenchements: number; fraudes: number; precision: number | null }> };
    systemes: Record<string, SystemMetrics>;
    points_de_fonctionnement_test: { seuil_review: number; fraudes_signalees: number; fraudes_manquees: number; legitimes_signales_a_tort: number; precision: number; rappel: number; retenu: boolean }[];
    analyse_erreurs: { fausses_alertes_par_regle: Record<string, number>; fraudes_manquees_par_famille: Record<string, number> };
    systeme_initial?: string;
    configuration?: { nom: string; version: string; decision: { decide_par: string; date: string; raison: string; analyse: string; modele_reentraine: boolean; seuils_modifies: boolean } };
  };
  registry: { version: string; path: string; status: string; approved_by: string | null; approved_at: string | null; metrics: Record<string, number>; configuration?: string }[];
}

export interface LabScenario { name: string; label: string; description: string; counts: Record<string, number> }
export interface ProdConfig { version: string; review_threshold: number; block_threshold: number; floor_rules: string[]; derived_from?: string | null }
export interface LabMeta { scenarios: LabScenario[]; rules: string[]; policy_rules: string[]; production: ProdConfig | null }
export interface Candidate { review_threshold: number; block_threshold: number; floor_rules: string[] }
export interface LabSystem {
  config: unknown; metriques: BinMetrics;
  par_famille: SystemMetrics["test_par_famille"]; legitimes_difficiles: SystemMetrics["test_legitimes_difficiles"];
  courbe_pr: SystemMetrics["test_courbe_pr"] | null;
}
export interface GateOut { passed: boolean; note: string; checks: { critere: string; ok: boolean; valeur: string }[] }
export interface LabRun {
  id: number; created_at: string; created_by: string; scenario: string; candidate: Candidate | null; promoted_version: string | null;
  gate: GateOut | null;
  report: {
    scenario: string; scenario_label: string; description: string; avertissement: string; transactions: number; fraudes: number;
    systemes: Record<string, LabSystem>;
    analyse_erreurs: {
      systeme: string; fraudes_manquees: number; fraudes_manquees_par_famille: Record<string, number>;
      features_distinctives: { feature: string; manquees: number; attrapees: number; ecart_standardise: number }[];
      exemples_manques: { tx_id: string; famille: string; montant_centimes: number; appareil_connu: boolean; paiements_1h: number;
        montant_x_habituel: number; distance_precedent_km: number; signaux: string[] }[];
      fausses_alertes_par_type: Record<string, number>; fausses_alertes_par_regle: Record<string, number>;
    };
  };
}
export interface LabRunSummary {
  id: number; created_at: string; created_by: string; scenario: string; candidate: Candidate | null; gate_passed: boolean | null;
  promoted_version: string | null; fraudes: number; systemes: Record<string, { recall: number; precision: number; fp: number }>;
}
export interface LabRuns { runs: LabRunSummary[]; robustesse: Record<string, Record<string, { recall: number; precision: number; fp: number }>> }

// ---- Security Operations Center (lecture seule ; live, historique et simulations séparés)
export interface SocOverview {
  periode: string;
  live: { volume: number; montant_centimes: number; AUTHORIZE: number; REVIEW: number; BLOCK: number; solde_insuffisant: number };
  historique_synthetique: { volume: number; montant_centimes: number; debut: string | null; fin: string | null; note: string };
  alertes_live: { ouvertes: number; fermees: number };
  verdicts: { humain: { fraudes_confirmees: number; fausses_alertes: number; en_attente: number }; simule: { fraudes_confirmees: number; fausses_alertes: number } };
  simulations: { nombre: number; note: string };
  note: string;
}
export interface FeedItem {
  kind: "live" | "historique" | "simulation"; id: string; created_at: string; payer_user_id: string; merchant_id: string | null;
  merchant_name: string | null; amount_centimes: number | null; decision: Decision | null; status: PaymentStatus | null;
  score: number | null; alert_id: number | null; simulation?: string;
}
export interface Feed { items: FeedItem[]; cursor: string | null; mode: string }
export interface PriorityAlert {
  alert_id: number; decision: Decision; alert_status: string; created_at: string; payment_id: string; payer_user_id: string;
  merchant_id: string; merchant_name: string; amount_centimes: number; score: number; model_proba: number | null;
  verdict: Verdict | null; reasons: Reason[];
}
export interface Series<T> { question: string; note?: string; series: T[] }
export interface SocAnalytics {
  live_decisions_par_heure: Series<{ heure: string; AUTHORIZE: number; REVIEW: number; BLOCK: number }>;
  live_regles_sur_alertes: Series<{ code: string; alertes: number }> & { alertes: number };
  live_par_categorie: Series<{ categorie: string; paiements: number; alertes: number }>;
  historique_par_jour: Series<{ jour: string; paiements: number; montant_centimes: number }>;
  historique_montants: Series<{ tranche_dzd: string; paiements: number }>;
}
export interface SimulationResult {
  simulation: string; simulation_id: string; titre: string; description: string; merchant_id: string; merchant_name: string;
  compte_commercant: string; compte_beneficiaire_qr: string; amount_centimes: number; decision: Decision; score: number;
  probabilite_modele: number | null; seuil_review: number; seuil_block: number; garde_fous_plancher: string[];
  reasons: Reason[]; model_version: string; enregistre_dans_les_statistiques: boolean;
}

// ---- Investigation Center : traçabilité et relations
export interface TimelineEvent { ts: string | null; label: string; source: string; details: Record<string, unknown>; enregistre: boolean }
export interface Timeline { payment_id: string; source: string; regle: string; steps: { etape: string; titre: string; evenements: TimelineEvent[] }[] }
export interface GraphNode { id: string; type: string; ref: string; label: string; center: boolean; alertes?: number; decision?: Decision | null; alerte?: number | null }
export interface GraphEdge { source: string; target: string; type: string; label: string; sql: string; count: number }
export interface Graph { center: string; nodes: GraphNode[]; edges: GraphEdge[]; notes: string[]; voisins_affiches: number; voisins_total: number; limite: number; tronque: boolean; avertissement: string }
export interface EntityHit { type: string; ref: string; label: string }
