"""
Point d'entrée du système expert : événement (JSON vision) -> décision expliquée.

    sortie = analyser(evenement)

Étapes :
 1. construire la base de faits (facts.py) ;
 2. lancer le chaînage avant avec la base de règles (engine.py + rules.py) ;
 3. choisir la décision finale : parmi les faits « decision » déduits avec un
    CF >= 0.2, on retient le plus prioritaire
    (ALERTE > ACCES_REFUSE > VALIDATION_OPERATEUR > ACCES_ACCORDE > AUCUNE_ACTION) ;
 4. rédiger une explication en français à partir des faits et de la trace.
"""

from typing import Optional

from app import paths
from app.expert.engine import MoteurInference, SEUIL_CF
from app.expert.facts import charger_referentiel, construire_faits
from app.expert.rules import construire_regles, ORDRE_DECISIONS


def choisir_decision(base) -> tuple[str, float]:
    candidates = base.valeurs("decision")
    for decision in ORDRE_DECISIONS:
        cf = candidates.get(decision)
        if cf is not None and cf >= SEUIL_CF:
            return decision, cf
    # Aucune règle de décision n'a conclu : par prudence, on demande l'opérateur
    return "VALIDATION_OPERATEUR", 0.0


def _fmt(x: float) -> str:
    """0.78 -> '0,78' (affichage à la française)."""
    return f"{x:.2f}".replace(".", ",")


def rediger_explication(evenement: dict, base, decision: str, cf: float,
                        referentiel: dict, seuil_fiable: float) -> str:
    plaque = (evenement.get("plate") or {}).get("normalized") or ""
    contexte = evenement.get("context") or {}
    heure = contexte.get("hour")
    phrases = []

    if not plaque:
        if decision == "AUCUNE_ACTION":
            return "Aucun véhicule ni aucune plaque n'ont été détectés : aucune action."
        phrases.append("Un véhicule a été détecté mais aucune plaque n'a pu être lue.")
    else:
        if evenement.get("manual_input"):
            phrases.append(f"La plaque {plaque} a été saisie manuellement par l'opérateur.")
        else:
            conf = (evenement.get("plate") or {}).get("ocr_confidence") or 0.0
            niveau = "élevée" if conf >= seuil_fiable else "moyenne" if conf >= 0.5 else "faible"
            phrases.append(f"La plaque {plaque} a été lue avec une confiance {niveau} ({_fmt(conf)}).")
        if (base.cf("format_valide") or 0) < 0:
            phrases.append("Son format ne correspond pas au format camerounais attendu.")
        if plaque in referentiel["alerte"]:
            phrases.append(f"Elle figure dans la LISTE D'ALERTE (motif : "
                           f"{referentiel['alerte'][plaque]['motif']}).")
        elif plaque in referentiel["autorises"]:
            v = referentiel["autorises"][plaque]
            h = referentiel["profils"][v["profil"]]["horaires"]
            fin = f", valable jusqu'au {v['valide_jusqu_au']}" if v.get("valide_jusqu_au") else ""
            phrases.append(f"Elle est autorisée ({v['proprietaire']}, profil {v['profil']}, "
                           f"horaires {h[0]}h-{h[1]}h{fin}) ; heure de passage : {heure}h.")
        else:
            phrases.append("Elle ne figure pas dans la liste des véhicules autorisés.")

    motifs = {
        "ALERTE": "Décision : ALERTE, l'accès est refusé et la sécurité doit être prévenue.",
        "ACCES_REFUSE": "Décision : accès refusé.",
        "VALIDATION_OPERATEUR": "Décision : une validation par l'opérateur est requise.",
        "ACCES_ACCORDE": "Décision : accès accordé.",
        "AUCUNE_ACTION": "Décision : aucune action.",
    }
    phrases.append(motifs[decision] + f" (certitude {_fmt(cf)})")
    if decision == "ACCES_REFUSE":
        if (base.cf("parking_plein") or 0) > 0:
            phrases.append("Motif : le parking est complet.")
        if (base.cf("dans_horaires") or 0) < 0:
            phrases.append("Motif : passage en dehors des horaires du profil.")
        if (base.cf("autorisation_valide") or 0) < 0:
            phrases.append("Motif : l'autorisation de ce véhicule a expiré.")
        if base.cf("anomalie", "ZONE_NON_AUTORISEE"):
            phrases.append(f"Motif : la zone {contexte.get('zone_requested')} "
                           "n'est pas autorisée pour ce profil.")
    if decision == "VALIDATION_OPERATEUR":
        if base.cf("plaque_incertaine"):
            phrases.append(f"La confiance de lecture est inférieure au seuil de {_fmt(seuil_fiable)}.")
        if base.cf("profil", "VISITEUR"):
            phrases.append("Le véhicule est considéré comme visiteur.")
        if (base.cf("plaque_fiable") or 0) < 0:
            phrases.append("La lecture n'est pas fiable : vérifier ou saisir la plaque manuellement.")
    return " ".join(phrases)


def analyser(evenement: dict, referentiel: Optional[dict] = None,
             reglages: Optional[dict] = None) -> dict:
    """Analyse un événement et renvoie la sortie du système expert (format du contrat)."""
    referentiel = referentiel or charger_referentiel()
    reglages = reglages or paths.settings()
    seuil_fiable = reglages.get("seuil_ocr_fiable", 0.85)
    seuil_min = reglages.get("seuil_ocr_minimum", 0.50)

    base = construire_faits(evenement, referentiel)
    faits_initiaux = base.en_liste()
    moteur = MoteurInference(construire_regles(seuil_fiable, seuil_min))
    trace = moteur.executer(base)
    decision, cf = choisir_decision(base)

    return {
        "event_id": evenement.get("event_id"),
        "decision": decision,
        "certainty": cf,
        "fired_rules": [{"id": d.regle.id, "description": d.regle.description,
                         "cf": d.regle.cf_regle} for d in trace],
        "explanation": rediger_explication(evenement, base, decision, cf,
                                           referentiel, seuil_fiable),
        "trace": [d.en_dict() for d in trace],
        "faits_initiaux": faits_initiaux,
        "faits_finaux": base.en_liste(),
    }
