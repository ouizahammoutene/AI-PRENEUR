"""Test de bout en bout ISOLÉ : ne touche ni la vraie base ni le vrai dossier models/.

1. copie models/ dans un dossier temporaire et crée une base de démo NEUVE dans ce dossier ;
2. lance un serveur dédié (port 8765) avec QRS_MODELS_DIR et QRS_DB_PATH pointant sur ces copies ;
3. exécute e2e/e2e_demo.py contre ce serveur (le Lab y promeut puis restaure un modèle : sur la COPIE) ;
4. arrête le serveur, vérifie que l'empreinte SHA-256 du vrai models/ est identique avant/après.

Depuis la racine du projet :  python e2e/run_isolated.py [--chrome CHEMIN] [--keep]
Code de sortie : 0 si le test passe ET si models/ est inchangé.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
MODELS = ROOT / "models"
PORT = 8765


def tree_hash(d: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(x for x in d.rglob("*") if x.is_file()):
        h.update(str(p.relative_to(d)).replace("\\", "/").encode())
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def wait_health(url: str, timeout_s: float = 60) -> bool:
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            with urllib.request.urlopen(url + "/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome", default=None, help="chemin d'un Chrome installé (sinon Chromium de Playwright)")
    ap.add_argument("--shots", default=str(ROOT / "e2e" / "captures"))
    ap.add_argument("--keep", action="store_true", help="garder le dossier temporaire (diagnostic)")
    a = ap.parse_args(argv)

    before = tree_hash(MODELS)
    tmp = Path(tempfile.mkdtemp(prefix="qrs_e2e_"))
    models_copy, db_copy = tmp / "models", tmp / "e2e.db"
    shutil.copytree(MODELS, models_copy)
    env = dict(os.environ, QRS_MODELS_DIR=str(models_copy), QRS_DB_PATH=str(db_copy), PYTHONUTF8="1")
    print(f"[E2E isolé] dossier temporaire : {tmp}")
    subprocess.run([sys.executable, "-m", "scripts.seed_demo", "--db", str(db_copy)], cwd=BACKEND, env=env,
                   check=True, stdout=subprocess.DEVNULL)
    log = open(tmp / "serveur.log", "w", encoding="utf-8")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                               "--port", str(PORT)], cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT)
    code = 1
    try:
        base = f"http://127.0.0.1:{PORT}"
        if not wait_health(base):
            print(f"[E2E isolé] le serveur n'a pas démarré (voir {tmp / 'serveur.log'})")
            return 1
        cmd = [sys.executable, str(ROOT / "e2e" / "e2e_demo.py"), "--base", base, "--shots", a.shots]
        if a.chrome:
            cmd += ["--chrome", a.chrome]
        code = subprocess.run(cmd, cwd=ROOT, env=env).returncode
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    after = tree_hash(MODELS)
    same = before == after
    print(f"[E2E isolé] models/ réel : {'INCHANGÉ' if same else 'MODIFIÉ !'} (SHA-256 {after[:16]})")
    if a.keep:
        print(f"[E2E isolé] dossier conservé : {tmp}")
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if (code == 0 and same) else 1


if __name__ == "__main__":
    sys.exit(main())
