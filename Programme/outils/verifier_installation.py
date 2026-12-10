"""
Vérifie que le programme est prêt à fonctionner HORS LIGNE.
À lancer après preparer_cle.bat, et sur le PC de test (Wi-Fi coupé) :

    python\\python.exe outils\\verifier_installation.py      (Windows, depuis Programme)
    python outils/verifier_installation.py                   (autre système)
"""
import importlib
import platform
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import paths  # noqa: E402

resultats = []


def etape(nom, fonction):
    debut = time.time()
    try:
        detail = fonction() or ""
        resultats.append(True)
        print(f"[ OK  ] {nom} {detail} ({time.time() - debut:.1f} s)")
    except Exception as e:
        resultats.append(False)
        print(f"[ECHEC] {nom} : {type(e).__name__} : {e}")
        traceback.print_exc(limit=2)


def verifier_python():
    v = sys.version_info
    if (v.major, v.minor) != (3, 11):
        print(f"        attention : Python {v.major}.{v.minor} (prévu : 3.11)")
    return f"- Python {platform.python_version()} ({sys.executable})"


def verifier_imports():
    from importlib.metadata import version
    modules = {"numpy": "numpy", "cv2": "opencv-python-headless", "PIL": "pillow",
               "torch": "torch", "torchvision": "torchvision", "ultralytics": "ultralytics",
               "easyocr": "easyocr", "flask": "flask"}
    versions = []
    for module, distribution in modules.items():
        importlib.import_module(module)
        versions.append(f"{module} {version(distribution)}")
    return "- " + ", ".join(versions)


def verifier_fichiers():
    attendus = [paths.YOLO_MODELE, paths.EASYOCR_DOSSIER / "craft_mlt_25k.pth",
                paths.EASYOCR_DOSSIER / "english_g2.pth", paths.VEHICULES_AUTORISES,
                paths.LISTE_ALERTE, paths.SETTINGS]
    manquants = [str(f.relative_to(paths.PROGRAMME)) for f in attendus if not f.exists()]
    if manquants:
        raise FileNotFoundError(", ".join(manquants))


def verifier_systeme_expert():
    from app.expert.decision import analyser
    from app.expert.facts import evenement_manuel
    cas = {("LT123AB", 10): "ACCES_ACCORDE", ("LT123AB", 22): "ACCES_REFUSE",
           ("CE999ZZ", 10): "VALIDATION_OPERATEUR", ("OU555XY", 10): "ALERTE"}
    for (plaque, heure), attendu in cas.items():
        obtenu = analyser(evenement_manuel(plaque, heure=heure))["decision"]
        if obtenu != attendu:
            raise AssertionError(f"{plaque} à {heure}h : {obtenu} au lieu de {attendu}")
    return "- les 4 décisions sont correctes"


def verifier_vision():
    from app.vision.pipeline import PipelineVision
    pipeline = PipelineVision()          # échoue si un modèle devait être téléchargé
    images = sorted(f for f in paths.DEMO.iterdir()
                    if f.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not images:
        return "- modèles chargés (aucune image de démo pour tester)"
    evenement, _ = pipeline.analyser_fichier(images[0])
    return f"- {images[0].name} : plaque lue « {evenement['plate']['normalized']} »"


if __name__ == "__main__":
    print("Vérification de l'installation du programme Parking intelligent\n")
    etape("Python", verifier_python)
    etape("Bibliothèques", verifier_imports)
    etape("Fichiers (modèles et données)", verifier_fichiers)
    etape("Système expert", verifier_systeme_expert)
    etape("Vision hors ligne (YOLO + EasyOCR)", verifier_vision)
    print()
    if all(resultats):
        print("TOUT EST PRÊT. Lancez LANCER.bat.")
    else:
        print("PROBLÈME DÉTECTÉ : voir les lignes [ECHEC] ci-dessus.")
        print("La saisie manuelle de l'interface reste utilisable si seul le test vision échoue.")
    sys.exit(0 if all(resultats) else 1)
