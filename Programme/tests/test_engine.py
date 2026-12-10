"""Tests du système expert : moteur, combinaison des CF et les décisions.

Lancer :  python -m pytest tests -v   (depuis le dossier Programme)
"""
import pytest

from app.expert.engine import (BaseDeFaits, MoteurInference, Regle, combiner_cf,
                               est_vrai, est_faux)
from app.expert.decision import analyser
from app.expert.facts import evenement_manuel, nouvel_evenement
from app.vision.plate_reader import post_traiter


def evenement_ocr(texte, confiance, heure=10, detecte=True, **ctx):
    """Événement simulé comme s'il venait de la vision."""
    vehicle = {"detected": detecte, "class": "car" if detecte else None,
               "detection_confidence": 0.9 if detecte else 0.0, "bbox": None}
    plate = post_traiter(texte, confiance) if texte else {
        "raw_text": "", "normalized": "", "ocr_confidence": 0.0,
        "format_valid": False, "corrections_applied": []}
    return nouvel_evenement("test", vehicle, plate, heure=heure, **ctx)


def ids(sortie):
    return [r["id"] for r in sortie["fired_rules"]]


# ------------------------------------------------------------- CF (MYCIN)
def test_combinaison_cf_positifs():
    assert combiner_cf(0.8, 0.5) == pytest.approx(0.9)


def test_combinaison_cf_negatifs():
    assert combiner_cf(-0.8, -0.5) == pytest.approx(-0.9)


def test_combinaison_cf_signes_opposes():
    assert combiner_cf(0.9, -0.5) == pytest.approx(0.8)      # 0.4 / 0.5
    assert combiner_cf(1.0, -1.0) == 0.0


# ------------------------------------------------------------- Moteur
def test_chainage_avant_et_cf_min_fois_cf_regle():
    regles = [
        Regle("A", "a et b => c", [est_vrai("a"), est_vrai("b")], ("c", True), 0.5),
        Regle("B", "c => d", [est_vrai("c")], ("d", False), 0.8),
    ]
    base = BaseDeFaits()
    base.ajouter("a", True, 0.9)
    base.ajouter("b", True, 0.6)
    trace = MoteurInference(regles).executer(base)
    assert [d.regle.id for d in trace] == ["A", "B"]
    assert base.cf("c") == pytest.approx(0.3)          # min(0.9, 0.6) x 0.5
    assert base.cf("d") == pytest.approx(-0.24)        # 0.3 x 0.8, conclusion « faux »


def test_regle_declenchee_une_seule_fois_et_priorite():
    regles = [
        Regle("BAS", "", [est_vrai("a")], ("x", True), 0.5, priorite=10),
        Regle("HAUT", "", [est_vrai("a")], ("x", True), 0.5, priorite=90),
    ]
    base = BaseDeFaits()
    base.ajouter("a", True, 1.0)
    trace = MoteurInference(regles).executer(base)
    assert [d.regle.id for d in trace] == ["HAUT", "BAS"]
    assert base.cf("x") == pytest.approx(0.75)         # 0.5 + 0.5 x 0.5


def test_premisse_sous_le_seuil_ignoree():
    regles = [Regle("A", "", [est_faux("a")], ("x", True), 1.0)]
    base = BaseDeFaits()
    base.ajouter("a", True, -0.1)                      # |CF| < 0.2 : inconnu
    assert MoteurInference(regles).executer(base) == []


# ------------------------------------------------------------- Les décisions
def test_acces_accorde():
    s = analyser(evenement_ocr("LT 123 AB", 0.93, heure=10))
    assert s["decision"] == "ACCES_ACCORDE"
    assert ids(s) == ["R3", "R7"]
    assert s["certainty"] == pytest.approx(0.95 * 0.95)


def test_acces_refuse_hors_horaires():
    s = analyser(evenement_ocr("LT 123 AB", 0.93, heure=22))
    assert s["decision"] == "ACCES_REFUSE"
    assert "R11" in ids(s)


def test_etudiant_refuse_apres_18h_mais_admin_accepte():
    assert analyser(evenement_manuel("CE207FG", heure=19))["decision"] == "ACCES_REFUSE"
    assert analyser(evenement_manuel("LT900AA", heure=3))["decision"] == "ACCES_ACCORDE"


def test_validation_confiance_moyenne():
    s = analyser(evenement_ocr("LT 12O AB", 0.78))      # cf. exemple du contrat JSON
    assert s["decision"] == "VALIDATION_OPERATEUR"
    assert ids(s) == ["R4", "R9"]


def test_validation_visiteur():
    s = analyser(evenement_ocr("CE 999 ZZ", 0.95))
    assert s["decision"] == "VALIDATION_OPERATEUR"
    assert ids(s) == ["R3", "R8", "R8b"]


def test_validation_confiance_faible():
    s = analyser(evenement_ocr("LT 123 AB", 0.30))
    assert s["decision"] == "VALIDATION_OPERATEUR"
    assert ids(s) == ["R5", "R10"]


def test_validation_format_invalide():
    s = analyser(evenement_ocr("XYZ", 0.95))
    assert s["decision"] == "VALIDATION_OPERATEUR"
    assert "R2" in ids(s)


def test_alerte_prioritaire_meme_si_lecture_incertaine():
    s = analyser(evenement_ocr("OU 555 XY", 0.60))
    assert s["decision"] == "ALERTE"
    assert "R6" in ids(s) and "R9" in ids(s)            # les deux ont conclu, ALERTE gagne


def test_aucune_action():
    s = analyser(evenement_ocr("", 0.0, detecte=False))
    assert s["decision"] == "AUCUNE_ACTION"
    assert ids(s) == ["R1"]


def test_vehicule_sans_plaque_lisible():
    s = analyser(evenement_ocr("", 0.0, detecte=True))
    assert s["decision"] == "VALIDATION_OPERATEUR"
    assert ids(s) == ["R2b", "R10"]


def test_saisie_manuelle():
    s = analyser(evenement_manuel("lt-123-ab", heure=9))
    assert s["decision"] == "ACCES_ACCORDE"
    assert ids(s)[0] == "R0"


def test_saisie_manuelle_format_invalide():
    s = analyser(evenement_manuel("ABC", heure=9))
    assert s["decision"] == "VALIDATION_OPERATEUR"


# ------------------------------------------------------------- Bonus
def test_zone_non_autorisee():
    s = analyser(evenement_manuel("CE207FG", heure=10, zone="A"))   # étudiant : zone C
    assert s["decision"] == "ACCES_REFUSE"
    assert "R12" in ids(s) and "R12b" in ids(s)


def test_parking_plein():
    s = analyser(evenement_manuel("LT123AB", heure=10, parking_plein=True))
    assert s["decision"] == "ACCES_REFUSE"
    assert "R13" in ids(s)


def test_sortie_respecte_le_contrat():
    s = analyser(evenement_ocr("LT 123 AB", 0.93))
    for cle in ("event_id", "decision", "certainty", "fired_rules", "explanation"):
        assert cle in s
    assert {"id", "description", "cf"} <= set(s["fired_rules"][0])
