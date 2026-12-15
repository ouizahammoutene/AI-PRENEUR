"""Exécutions du Lab (table lab_runs) et PROMOTION contrôlée d'un candidat.

Le Lab ne modifie jamais la production de lui-même. Une promotion exige :
  1. une exécution sur le scénario de référence avec un candidat ;
  2. le contrôle automatique (lab/gate.py) réussi ;
  3. une validation humaine explicite : rôle analyste, nom du validateur, confirmation.
Elle crée un NOUVEAU fichier modèle (même modèle XGBoost, nouveaux seuils / garde-fous), met à jour
models/registry.json, models/production.json, la table model_registry, et trace l'audit.
Retour arrière : restore() repromeut une version existante du registre (même exigences humaines).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Optional

from app import config, db
from app.errors import ServiceError, not_found
from app.services import audit_service
from app.services.auth_service import require_role
from engine import model_io

from . import runner
from .gate import evaluate_gate
from .scenarios import SCENARIOS


def list_scenarios() -> list[dict]:
    return [{"name": k, "label": v["label"], "description": v["description"], "counts": v["counts"]}
            for k, v in SCENARIOS.items()]


def create_run(conn: sqlite3.Connection, user: dict, scenario: str, candidate: Optional[dict] = None) -> dict:
    require_role(user, "analyst")
    if scenario not in SCENARIOS:
        raise ServiceError(422, "BAD_SCENARIO", "Scénario inconnu.")
    if candidate:
        try:
            candidate = runner.validate_candidate(candidate)
        except ValueError as e:
            raise ServiceError(422, "BAD_CANDIDATE", str(e))
    db.init_schema(conn)
    report = runner.run(runner.prepare(scenario), candidate)
    gate = None
    if candidate:
        gate = evaluate_gate(scenario, report["systemes"]["candidat"]["metriques"],
                             report["systemes"]["production"]["metriques"])
    now_s = config.fmt(config.now())
    with db.immediate(conn):
        cur = conn.execute(
            "INSERT INTO lab_runs (created_at, created_by, scenario, candidate_json, report_json, gate_json) "
            "VALUES (?,?,?,?,?,?)", (now_s, user["id"], scenario, json.dumps(candidate) if candidate else None,
                                     json.dumps(report, ensure_ascii=False), json.dumps(gate, ensure_ascii=False) if gate else None))
        audit_service.log(conn, user["id"], "LAB_RUN", "lab_run", cur.lastrowid,
                          {"scenario": scenario, "candidate": candidate, "gate_passed": gate["passed"] if gate else None},
                          ts=now_s)
    return get_run(conn, user, cur.lastrowid)


def get_run(conn: sqlite3.Connection, user: dict, run_id: int) -> dict:
    require_role(user, "analyst")
    db.init_schema(conn)
    r = conn.execute("SELECT * FROM lab_runs WHERE id=?", (run_id,)).fetchone()
    if r is None:
        raise not_found("Exécution introuvable.")
    return {"id": r["id"], "created_at": r["created_at"], "created_by": r["created_by"], "scenario": r["scenario"],
            "candidate": json.loads(r["candidate_json"]) if r["candidate_json"] else None,
            "report": json.loads(r["report_json"]), "gate": json.loads(r["gate_json"]) if r["gate_json"] else None,
            "promoted_version": r["promoted_version"]}


def list_runs(conn: sqlite3.Connection, user: dict) -> dict:
    require_role(user, "analyst")
    db.init_schema(conn)
    rows = conn.execute("SELECT id, created_at, created_by, scenario, candidate_json, report_json, gate_json, "
                        "promoted_version FROM lab_runs ORDER BY id DESC LIMIT 100").fetchall()
    runs, latest = [], {}
    for r in rows:
        rep = json.loads(r["report_json"])
        summ = {k: {"recall": v["metriques"]["recall"], "precision": v["metriques"]["precision"],
                    "fp": v["metriques"]["legitimes_signales_a_tort"]} for k, v in rep["systemes"].items()}
        runs.append({"id": r["id"], "created_at": r["created_at"], "created_by": r["created_by"],
                     "scenario": r["scenario"], "candidate": json.loads(r["candidate_json"]) if r["candidate_json"] else None,
                     "gate_passed": json.loads(r["gate_json"])["passed"] if r["gate_json"] else None,
                     "promoted_version": r["promoted_version"], "fraudes": rep["fraudes"], "systemes": summ})
        latest.setdefault(r["scenario"], summ)   # exécution la plus récente par scénario
    return {"runs": runs, "robustesse": latest}


def _registry() -> list:
    p = model_io.MODELS_DIR / "registry.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def _set_production(conn, user: dict, entry: dict, approved_by: str, action: str, details: dict) -> None:
    now_s = config.fmt(config.now())
    reg = _registry()
    for r in reg:
        if r["status"] == "production":
            r["status"] = "candidate"
    reg = [r for r in reg if r["version"] != entry["version"]]
    entry.update(status="production", approved_by=approved_by, approved_at=now_s)
    reg.append(entry)
    (model_io.MODELS_DIR / "registry.json").write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    ptr = {"version": entry["version"], "path": entry["path"]}
    confs = model_io.production_pointer().get("configurations")
    if confs:   # décisions d'équipe par version (garde-fous) : conservées lors d'une promotion / d'un retour arrière
        ptr["configurations"] = confs
    model_io.PRODUCTION_POINTER.write_text(json.dumps(ptr, ensure_ascii=False, indent=1), encoding="utf-8")
    with db.immediate(conn):
        conn.execute("UPDATE model_registry SET status='candidate' WHERE status='production'")
        conn.execute("DELETE FROM model_registry WHERE version=?", (entry["version"],))
        conn.execute("INSERT INTO model_registry (version, path, metrics_json, status, approved_by, approved_at) "
                     "VALUES (?,?,?,?,?,?)", (entry["version"], entry["path"], json.dumps(entry.get("metrics", {})),
                                              "production", approved_by, now_s))
        audit_service.log(conn, user["id"], action, "model", entry["version"], {**details, "approved_by": approved_by},
                          ts=now_s)


def _check_human(user: dict, approved_by, confirm) -> str:
    require_role(user, "analyst")
    if confirm is not True:
        raise ServiceError(422, "CONFIRMATION_REQUIRED", "La promotion exige une confirmation explicite.")
    if not isinstance(approved_by, str) or len(approved_by.strip()) < 3:
        raise ServiceError(422, "APPROVER_REQUIRED", "Indiquer le nom de la personne qui valide.")
    return approved_by.strip()[:100]


def promote(conn: sqlite3.Connection, user: dict, run_id: int, approved_by, confirm) -> dict:
    approver = _check_human(user, approved_by, confirm)
    run = get_run(conn, user, run_id)
    if not run["candidate"]:
        raise ServiceError(409, "NO_CANDIDATE", "Cette exécution ne contient pas de candidat.")
    if run["promoted_version"]:
        raise ServiceError(409, "ALREADY_PROMOTED", "Ce candidat a déjà été promu.")
    if not run["gate"] or not run["gate"]["passed"]:
        raise ServiceError(409, "GATE_FAILED", "Le contrôle automatique n'est pas réussi : promotion refusée.")
    prod = model_io.load_production()
    base = prod["version"].split("-lab")[0]
    version = f"{base}-lab{run_id}"
    fname = f"{version.replace('qrs-', 'qrs_').replace('-', '_')}.joblib"
    cand = run["candidate"]
    model_io.save_bundle({**prod, "version": version, "review_threshold": cand["review_threshold"],
                          "block_threshold": cand["block_threshold"], "floor_rules": cand["floor_rules"],
                          "lab_run_id": run_id, "derived_from": prod["version"]}, model_io.MODELS_DIR / fname)
    m = run["report"]["systemes"]["candidat"]["metriques"]
    entry = {"version": version, "path": fname, "metrics": {k: m[k] for k in ("precision", "recall", "f1", "taux_fausses_alertes")},
             "review_threshold": cand["review_threshold"], "block_threshold": cand["block_threshold"],
             "synthetic_data": True, "lab_run_id": run_id, "derived_from": prod["version"],
             "metrics_source": "Lab, scénario de référence (données synthétiques)"}
    _set_production(conn, user, entry, approver, "LAB_PROMOTION", {"run_id": run_id, "from": prod["version"]})
    with db.immediate(conn):
        conn.execute("UPDATE lab_runs SET promoted_version=? WHERE id=?", (version, run_id))
    return {"version": version, "approved_by": approver, "previous": prod["version"],
            "note": "Nouveau modèle de production actif pour les prochains paiements."}


def restore(conn: sqlite3.Connection, user: dict, version: str, approved_by, confirm) -> dict:
    approver = _check_human(user, approved_by, confirm)
    entry = next((r for r in _registry() if r["version"] == version), None)
    if entry is None or not (model_io.MODELS_DIR / entry["path"]).exists():
        raise not_found("Version inconnue du registre.")
    prev = model_io.load_production()
    _set_production(conn, user, dict(entry), approver, "MODEL_RESTORED", {"from": prev["version"] if prev else None})
    return {"version": version, "approved_by": approver}
