"""
Point d'entrée de l'application « Parking intelligent » (IASE, groupe 10).

    python app/main.py            (ou double-clic sur LANCER.bat sous Windows)

1. démarre le chargement des modèles de vision en arrière-plan ;
2. démarre le serveur local Flask (http://127.0.0.1:5000) ;
3. ouvre la page de supervision dans le navigateur par défaut.
Pour arrêter : fermer la fenêtre noire (console) ou Ctrl+C.
"""
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

# Le dossier « Programme » doit être dans le chemin d'import pour trouver le
# paquet « app », même avec le Python portable (qui ignore le dossier du script).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Mode hors ligne et réglages d'ultralytics rangés dans le dossier du programme
_PROGRAMME = Path(__file__).resolve().parent.parent
os.environ.setdefault("YOLO_OFFLINE", "1")
os.environ.setdefault("YOLO_CONFIG_DIR", str(_PROGRAMME / "sorties" / "ultralytics"))
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")   # conflit OpenMP torch/opencv sous Windows

from app import paths                                    # noqa: E402
from app.ui.window import EtatVision, creer_application  # noqa: E402


def port_libre(port: int) -> int:
    """Renvoie `port` s'il est libre, sinon le suivant disponible."""
    for p in range(port, port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return port


def main():
    sans_navigateur = "--sans-navigateur" in sys.argv
    paths.SORTIES.mkdir(exist_ok=True)

    vision = EtatVision()
    threading.Thread(target=vision.charger, daemon=True).start()

    port = port_libre(paths.settings()["port_serveur"])
    adresse = f"http://127.0.0.1:{port}"
    print("=" * 60)
    print(" PARKING INTELLIGENT - IASE Groupe 10")
    print(f" Interface : {adresse}")
    if sans_navigateur:
        print(" (ouvrez cette adresse dans votre navigateur)")
    else:
        print(" (le navigateur va s'ouvrir ; ne fermez pas cette fenêtre)")
    print("=" * 60)
    if not sans_navigateur:
        threading.Timer(1.5, lambda: webbrowser.open(adresse)).start()

    application = creer_application(vision)
    # Adresse d'écoute : 127.0.0.1 (ce PC seulement). Dans Docker, PARKING_HOTE=0.0.0.0
    # pour que le serveur soit joignable depuis l'extérieur du conteneur.
    hote = os.environ.get("PARKING_HOTE", "127.0.0.1")
    application.run(host=hote, port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
