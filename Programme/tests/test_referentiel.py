"""Tests de la gestion des véhicules autorisés et de la liste d'alerte.
Chaque test travaille sur une COPIE des fichiers de données (dossier temporaire)."""
import shutil

import pytest

from app import paths
from app.expert.decision import analyser
from app.expert.facts import evenement_manuel
from app.storage import referentiel
from app.storage.referentiel import ErreurSaisie


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    (tmp_path / "origine").mkdir()
    for nom in ("vehicules_autorises.json", "liste_alerte.json"):
        shutil.copy(paths.DATA / "origine" / nom, tmp_path / nom)
        shutil.copy(paths.DATA / "origine" / nom, tmp_path / "origine" / nom)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(paths, "VEHICULES_AUTORISES", tmp_path / "vehicules_autorises.json")
    monkeypatch.setattr(paths, "LISTE_ALERTE", tmp_path / "liste_alerte.json")
    monkeypatch.setattr(paths, "SORTIES", tmp_path / "sorties")


def decision(plaque, heure=10):
    return analyser(evenement_manuel(plaque, heure=heure))["decision"]


def test_ajout_change_la_decision_sans_toucher_aux_regles():
    assert decision("CE777AB") == "VALIDATION_OPERATEUR"          # inconnue
    r = referentiel.ajouter_vehicule("ce-777 ab", "M. Essomba", "PERSONNEL")
    assert r["plaque"] == "CE777AB"                                # normalisée comme l'OCR
    assert decision("CE 777 AB") == "ACCES_ACCORDE"               # pris en compte aussitôt


def test_saisies_refusees():
    with pytest.raises(ErreurSaisie, match="format"):
        referentiel.ajouter_vehicule("ABC", "x", "PERSONNEL")
    with pytest.raises(ErreurSaisie, match="déjà"):
        referentiel.ajouter_vehicule("LT 123 AB", "x", "PERSONNEL")
    with pytest.raises(ErreurSaisie, match="Profil"):
        referentiel.ajouter_vehicule("CE777AB", "x", "PILOTE")
    with pytest.raises(ErreurSaisie, match="Date"):
        referentiel.ajouter_vehicule("CE777AB", "x", "PERSONNEL", "31/12/2026")


def test_modification_et_suppression():
    referentiel.modifier_vehicule("LT123AB", "Dr. Mbarga", "ETUDIANT")
    assert decision("LT123AB", heure=19) == "ACCES_REFUSE"         # étudiant : 7h-18h
    referentiel.supprimer_vehicule("LT123AB")
    assert decision("LT123AB") == "VALIDATION_OPERATEUR"
    with pytest.raises(ErreurSaisie):
        referentiel.supprimer_vehicule("LT123AB")


def test_autorisation_expiree_regle_R15():
    referentiel.ajouter_vehicule("CE777AB", "Stagiaire", "PERSONNEL", "2020-01-31")
    s = analyser(evenement_manuel("CE777AB", heure=10))
    assert s["decision"] == "ACCES_REFUSE"
    ids = [r["id"] for r in s["fired_rules"]]
    assert "R15" in ids and "R7" not in ids


def test_dernier_jour_de_validite_inclus():
    referentiel.ajouter_vehicule("CE777AB", "Invité", "INVITE", "2099-12-31")
    assert decision("CE777AB") == "ACCES_ACCORDE"


def test_liste_alerte_et_conflit():
    referentiel.ajouter_alerte("CE 666 XX", "Véhicule volé")
    assert decision("CE666XX") == "ALERTE"
    r = referentiel.ajouter_alerte("LT123AB", "Badge perdu")      # déjà autorisée
    assert r["avertissements"]                                       # l'opérateur est prévenu
    assert decision("LT123AB") == "ALERTE"                          # l'alerte est prioritaire
    referentiel.supprimer_alerte("LT123AB")
    assert decision("LT123AB") == "ACCES_ACCORDE"


def test_restauration_des_donnees_de_demo():
    referentiel.supprimer_vehicule("LT123AB")
    referentiel.restaurer_demo()
    assert decision("LT123AB") == "ACCES_ACCORDE"
