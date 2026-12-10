"""
Base de règles du système expert (déclarative).

Chaque règle :  Regle(id, description, [prémisses...], (fait, valeur), cf_regle, priorite)
Toutes les prémisses d'une règle sont reliées par ET.

Les priorités servent à la résolution des conflits dans le chaînage avant :
  100 : évaluation de la lecture de la plaque (faits intermédiaires)
   95 : déductions intermédiaires (profil visiteur, anomalie de zone)
   90 -> 60 : décisions, dans l'ordre ALERTE > ACCES_REFUSE > VALIDATION > ACCORDE
Ainsi les faits intermédiaires sont complètement établis (et leurs CF combinés)
avant que les règles de décision ne s'en servent.

Faits d'entrée (construits par facts.py) :
  vehicule_detecte, plaque_lue, format_valide, saisie_manuelle,
  plaque_autorisee, plaque_en_alerte, dans_horaires,
  autorisation_valide (date de fin non dépassée)       (booléens, CF +1 ou -1)
  ocr_confidence (numérique), profil (PERSONNEL / ETUDIANT / ADMIN)
  zone_autorisee, parking_plein   (bonus, présents seulement s'ils sont connus)
"""

from app.expert.engine import Regle, est_vrai, est_faux, egal, teste

# Valeurs possibles de la décision, de la plus prioritaire à la moins prioritaire
ORDRE_DECISIONS = ["ALERTE", "ACCES_REFUSE", "VALIDATION_OPERATEUR",
                   "ACCES_ACCORDE", "AUCUNE_ACTION"]


def construire_regles(seuil_fiable: float = 0.85, seuil_min: float = 0.50) -> list[Regle]:
    """Construit la base de règles. Les seuils OCR viennent de config/settings.json."""
    return [
        # ---------------- Cas trivial ----------------
        Regle("R1", "Aucun véhicule détecté et aucune plaque lue : rien à faire",
              [est_faux("vehicule_detecte"), est_faux("plaque_lue")],
              ("decision", "AUCUNE_ACTION"), 1.0, priorite=100),

        # ---------------- Fiabilité de la lecture ----------------
        Regle("R0", "Plaque saisie manuellement par l'opérateur et au bon format : plaque fiable",
              [est_vrai("saisie_manuelle"), est_vrai("format_valide")],
              ("plaque_fiable", True), 1.0, priorite=100),

        Regle("R2", "Plaque lue mais au format invalide : plaque non fiable",
              [est_vrai("plaque_lue"), est_faux("format_valide")],
              ("plaque_fiable", False), 0.9, priorite=100),

        Regle("R2b", "Véhicule détecté mais aucune plaque lisible : plaque non fiable",
              [est_vrai("vehicule_detecte"), est_faux("plaque_lue")],
              ("plaque_fiable", False), 1.0, priorite=100),

        Regle("R3", f"Confiance OCR >= {seuil_fiable} et format valide : plaque fiable",
              [teste("ocr_confidence", lambda c: c >= seuil_fiable, f">= {seuil_fiable}"),
               est_vrai("format_valide")],
              ("plaque_fiable", True), 0.95, priorite=100),

        Regle("R4", f"Confiance OCR moyenne ({seuil_min} à {seuil_fiable}) : plaque incertaine",
              [teste("ocr_confidence", lambda c: seuil_min <= c < seuil_fiable,
                     f"dans [{seuil_min} ; {seuil_fiable}[")],
              ("plaque_incertaine", True), 0.8, priorite=100),

        Regle("R5", f"Confiance OCR < {seuil_min} : plaque non fiable",
              [teste("ocr_confidence", lambda c: c < seuil_min, f"< {seuil_min}")],
              ("plaque_fiable", False), 0.9, priorite=100),

        # ---------------- Déductions intermédiaires ----------------
        Regle("R8", "Plaque fiable mais inconnue (ni autorisée, ni en alerte) : profil visiteur",
              [est_vrai("plaque_fiable"), est_faux("plaque_autorisee"),
               est_faux("plaque_en_alerte")],
              ("profil", "VISITEUR"), 0.85, priorite=95),

        Regle("R12", "Zone demandée non autorisée pour le profil : anomalie de zone",
              [est_vrai("plaque_fiable"), est_faux("zone_autorisee")],
              ("anomalie", "ZONE_NON_AUTORISEE"), 0.9, priorite=95),

        # ---------------- Décisions ----------------
        Regle("R6", "Plaque présente dans la liste d'alerte : ALERTE (accès refusé)",
              [est_vrai("plaque_en_alerte")],
              ("decision", "ALERTE"), 1.0, priorite=90),

        Regle("R13", "Parking complet : accès refusé",
              [est_vrai("parking_plein")],
              ("decision", "ACCES_REFUSE"), 1.0, priorite=85),

        Regle("R11", "Plaque fiable et autorisée mais hors des horaires du profil : accès refusé",
              [est_vrai("plaque_fiable"), est_vrai("plaque_autorisee"),
               est_faux("dans_horaires")],
              ("decision", "ACCES_REFUSE"), 0.85, priorite=80),

        Regle("R15", "Plaque fiable et autorisée mais autorisation expirée : accès refusé",
              [est_vrai("plaque_fiable"), est_vrai("plaque_autorisee"),
               est_faux("autorisation_valide")],
              ("decision", "ACCES_REFUSE"), 0.9, priorite=80),

        Regle("R12b", "Anomalie de zone : accès refusé pour la zone demandée",
              [egal("anomalie", "ZONE_NON_AUTORISEE")],
              ("decision", "ACCES_REFUSE"), 0.9, priorite=80),

        Regle("R8b", "Profil visiteur : validation par l'opérateur",
              [egal("profil", "VISITEUR")],
              ("decision", "VALIDATION_OPERATEUR"), 0.85, priorite=70),

        Regle("R9", "Plaque incertaine : validation par l'opérateur",
              [est_vrai("plaque_incertaine")],
              ("decision", "VALIDATION_OPERATEUR"), 0.8, priorite=70),

        Regle("R10", "Plaque non fiable : validation par l'opérateur (ou saisie manuelle)",
              [est_faux("plaque_fiable")],
              ("decision", "VALIDATION_OPERATEUR"), 0.9, priorite=70),

        Regle("R7", "Plaque fiable, autorisée, autorisation valide et dans les horaires du profil : accès accordé",
              [est_vrai("plaque_fiable"), est_vrai("plaque_autorisee"),
               est_vrai("autorisation_valide"), est_vrai("dans_horaires")],
              ("decision", "ACCES_ACCORDE"), 0.95, priorite=60),
    ]


if __name__ == "__main__":
    # Affiche la base de règles de façon lisible :  python -m app.expert.rules
    for r in construire_regles():
        si = " ET ".join(p.libelle for p in r.premisses)
        fait, val = r.conclusion
        val = "vrai" if val is True else "faux" if val is False else val
        print(f"{r.id:4} (prio {r.priorite:3}, CF {r.cf_regle}) SI {si} ALORS {fait} = {val}")
