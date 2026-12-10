"""
Construction des faits à partir du JSON produit par la vision (le « contrat »).

Le module vision ne connaît rien aux règles : il décrit ce qu'il a vu
(véhicule, texte de la plaque, confiance...). Ici, on traduit cette description
en faits pour la base de faits du moteur, en consultant les données métier
(véhicules autorisés, liste d'alerte, profils et horaires).

Convention : un fait booléen vaut True avec CF +1.0 (vrai) ou -1.0 (faux).
"""

import itertools
from datetime import datetime
from typing import Optional

from app import paths
from app.expert.engine import BaseDeFaits

_compteur = itertools.count(1)


# ---------------------------------------------------------------------------
# Données métier
# ---------------------------------------------------------------------------
def charger_referentiel() -> dict:
    """Lit les fichiers JSON des véhicules autorisés et de la liste d'alerte."""
    autorises = paths.charger_json(paths.VEHICULES_AUTORISES)
    alerte = paths.charger_json(paths.LISTE_ALERTE)
    return {
        "profils": autorises["profils"],
        "autorises": {v["plaque"]: v for v in autorises["vehicules"]},
        "alerte": {v["plaque"]: v for v in alerte["vehicules"]},
    }


# ---------------------------------------------------------------------------
# Construction d'un événement au format du contrat JSON
# ---------------------------------------------------------------------------
def nouvel_evenement(source: str, vehicle: dict, plate: dict, *,
                     manual: bool = False, heure: Optional[int] = None,
                     porte: str = "ENTREE_PRINCIPALE",
                     zone: Optional[str] = None,
                     parking_plein: Optional[bool] = None) -> dict:
    maintenant = datetime.now().replace(microsecond=0)
    horodatage = maintenant.isoformat()
    evenement = {
        "event_id": f"{horodatage}_{next(_compteur):04d}",
        "timestamp": horodatage,
        "source": source,
        "vehicle": vehicle,
        "plate": plate,
        "context": {
            "gate": porte,
            "hour": maintenant.hour if heure is None else int(heure),
            "zone_requested": zone or None,
        },
        "manual_input": manual,
    }
    if parking_plein is not None:          # bonus : connu seulement si occupation calculée
        evenement["context"]["parking_full"] = bool(parking_plein)
    return evenement


def evenement_manuel(texte_plaque: str, **contexte) -> dict:
    """Événement créé par la SAISIE MANUELLE (mode secours, sans vision)."""
    from app.vision.plate_reader import post_traiter   # module léger (pas d'OCR chargé)
    plate = post_traiter(texte_plaque, confiance=1.0)
    vehicle = {"detected": True, "class": "saisie_manuelle",
               "detection_confidence": 1.0, "bbox": None}
    return nouvel_evenement("saisie manuelle", vehicle, plate, manual=True, **contexte)


# ---------------------------------------------------------------------------
# Traduction événement -> faits
# ---------------------------------------------------------------------------
def _booleen(base: BaseDeFaits, nom: str, vrai: bool):
    base.ajouter(nom, True, 1.0 if vrai else -1.0)


def dans_plage_horaire(heure: int, horaires: list) -> bool:
    debut, fin = horaires
    return debut <= heure < fin


def autorisation_en_cours(fiche: dict, horodatage: Optional[str]) -> bool:
    """Vrai si la fiche n'a pas de date de fin, ou si le passage a lieu au plus
    tard ce jour-là (le dernier jour est inclus)."""
    fin = fiche.get("valide_jusqu_au")
    if not fin:
        return True
    jour = (horodatage or datetime.now().isoformat())[:10]   # « AAAA-MM-JJ »
    return jour <= fin


def construire_faits(evenement: dict, referentiel: dict) -> BaseDeFaits:
    base = BaseDeFaits()
    vehicule = evenement.get("vehicle") or {}
    plaque = evenement.get("plate") or {}
    contexte = evenement.get("context") or {}
    manuel = bool(evenement.get("manual_input"))
    texte = plaque.get("normalized") or ""

    _booleen(base, "vehicule_detecte", bool(vehicule.get("detected")))
    _booleen(base, "plaque_lue", bool(texte))
    _booleen(base, "saisie_manuelle", manuel)

    if texte:
        _booleen(base, "format_valide", bool(plaque.get("format_valid")))
        # La confiance OCR n'a de sens que pour une lecture automatique
        if not manuel and plaque.get("ocr_confidence") is not None:
            base.ajouter("ocr_confidence", round(float(plaque["ocr_confidence"]), 3), 1.0)

        en_alerte = texte in referentiel["alerte"]
        autorise = texte in referentiel["autorises"]
        _booleen(base, "plaque_en_alerte", en_alerte)
        _booleen(base, "plaque_autorisee", autorise)

        if autorise:
            nom_profil = referentiel["autorises"][texte]["profil"]
            profil = referentiel["profils"][nom_profil]
            base.ajouter("profil", nom_profil, 1.0)
            _booleen(base, "dans_horaires",
                     dans_plage_horaire(int(contexte.get("hour", 12)), profil["horaires"]))
            # Date de fin d'autorisation (facultative) : comparée au jour du passage
            _booleen(base, "autorisation_valide",
                     autorisation_en_cours(referentiel["autorises"][texte],
                                           evenement.get("timestamp")))
            zone = contexte.get("zone_requested")
            if zone:                                   # bonus : contrôle de la zone
                _booleen(base, "zone_autorisee", zone in profil["zones"])

    if "parking_full" in contexte:                     # bonus : occupation des places
        _booleen(base, "parking_plein", bool(contexte["parking_full"]))

    return base
