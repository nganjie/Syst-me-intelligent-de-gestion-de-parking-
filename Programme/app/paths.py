"""
Chemins du programme, tous calculés RELATIVEMENT à l'emplacement de ce fichier.
Le programme peut donc être lancé depuis la clé USB, quelle que soit la lettre
du lecteur (E:, F:, ...). Aucun chemin absolu n'est écrit en dur.
"""
from pathlib import Path

APP = Path(__file__).resolve().parent          # Programme/app
PROGRAMME = APP.parent                          # Programme
MODELS = PROGRAMME / "models"
DATA = PROGRAMME / "data"
DEMO = DATA / "demo"
CONFIG = PROGRAMME / "config"
SORTIES = PROGRAMME / "sorties"                 # images annotées + historique

YOLO_MODELE = MODELS / "yolov8n.pt"
EASYOCR_DOSSIER = MODELS / "easyocr"
SETTINGS = CONFIG / "settings.json"
PLACES = CONFIG / "places.json"
VEHICULES_AUTORISES = DATA / "vehicules_autorises.json"
LISTE_ALERTE = DATA / "liste_alerte.json"
HISTORIQUE = SORTIES / "historique.csv"


def charger_json(chemin: Path) -> dict:
    import json
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def settings() -> dict:
    return charger_json(SETTINGS)
