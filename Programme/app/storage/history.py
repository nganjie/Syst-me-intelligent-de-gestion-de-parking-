"""
Historique des passages, enregistré dans sorties/historique.csv.
(Encodage utf-8-sig : le fichier s'ouvre correctement dans Excel sous Windows.)

Test isolé :  python -m app.storage.history
"""
import csv
import threading

from app import paths

COLONNES = ["event_id", "horodatage", "source", "plaque", "confiance_ocr",
            "saisie_manuelle", "heure", "zone", "decision", "certitude",
            "regles", "decision_operateur"]
_verrou = threading.Lock()


def _lire() -> list[dict]:
    if not paths.HISTORIQUE.exists():
        return []
    with open(paths.HISTORIQUE, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _ecrire(lignes: list[dict]):
    paths.SORTIES.mkdir(exist_ok=True)
    with open(paths.HISTORIQUE, "w", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES)
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def enregistrer(evenement: dict, sortie: dict):
    plaque = evenement.get("plate") or {}
    contexte = evenement.get("context") or {}
    ligne = {
        "event_id": evenement["event_id"],
        "horodatage": evenement["timestamp"],
        "source": evenement["source"],
        "plaque": plaque.get("normalized", ""),
        "confiance_ocr": plaque.get("ocr_confidence", ""),
        "saisie_manuelle": "oui" if evenement.get("manual_input") else "non",
        "heure": contexte.get("hour", ""),
        "zone": contexte.get("zone_requested") or "",
        "decision": sortie["decision"],
        "certitude": sortie["certainty"],
        "regles": " ".join(r["id"] for r in sortie["fired_rules"]),
        "decision_operateur": "",
    }
    with _verrou:
        lignes = _lire()
        lignes.append(ligne)
        _ecrire(lignes)


def decision_operateur(event_id: str, choix: str) -> bool:
    """L'opérateur confirme (ACCES_ACCORDE) ou refuse (ACCES_REFUSE) un passage."""
    with _verrou:
        lignes = _lire()
        for ligne in lignes:
            if ligne["event_id"] == event_id:
                ligne["decision_operateur"] = choix
                _ecrire(lignes)
                return True
    return False


def derniers(n: int = 50) -> list[dict]:
    with _verrou:
        return list(reversed(_lire()))[:n]


if __name__ == "__main__":
    for ligne in derniers(10):
        print(ligne)
