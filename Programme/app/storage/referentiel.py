"""
Gestion des données de référence par l'opérateur :
véhicules autorisés (avec profil et date de fin de validité) et liste d'alerte.

Rappel de conception : modifier ces données NE MODIFIE AUCUNE RÈGLE.
Les règles (rules.py) restent identiques ; seuls les faits d'entrée
(plaque_autorisee, profil, dans_horaires, autorisation_valide...) changent.

Contrôles à la saisie :
  * la plaque est normalisée comme une lecture OCR (post_traiter), pour que la
    comparaison au passage porte sur deux textes normalisés de la même façon ;
  * format invalide, doublon, profil inconnu, date invalide : refusés ;
  * plaque à la fois autorisée et en alerte : acceptée, avec un avertissement
    (au passage, l'ALERTE l'emporte, cf. priorités).
Écriture « atomique » : fichier temporaire puis remplacement, sous verrou.

Test isolé :  python -m app.storage.referentiel
"""
import json
import os
import shutil
import threading
from datetime import date, datetime

from app import paths
from app.vision.plate_reader import post_traiter

_verrou = threading.Lock()


class ErreurSaisie(ValueError):
    """Saisie refusée (le message est affiché tel quel à l'opérateur)."""


# ---------------------------------------------------------------------------
# Lecture / écriture
# ---------------------------------------------------------------------------
def _lire(chemin) -> dict:
    return paths.charger_json(chemin)


def _ecrire(chemin, donnees: dict):
    temporaire = chemin.with_suffix(".tmp")
    with open(temporaire, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)
    os.replace(temporaire, chemin)        # remplacement en une seule opération


def _journaliser(action: str, plaque: str, details: str = ""):
    """Trace des modifications : sorties/journal_referentiel.csv"""
    import csv
    paths.SORTIES.mkdir(exist_ok=True)
    fichier = paths.SORTIES / "journal_referentiel.csv"
    nouveau = not fichier.exists()
    with open(fichier, "a", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.writer(f)
        if nouveau:
            ecrivain.writerow(["horodatage", "action", "plaque", "details"])
        ecrivain.writerow([datetime.now().replace(microsecond=0).isoformat(),
                           action, plaque, details])


def lister() -> dict:
    """Tout le référentiel, pour l'interface."""
    autorises = _lire(paths.VEHICULES_AUTORISES)
    alerte = _lire(paths.LISTE_ALERTE)
    aujourd_hui = date.today().isoformat()
    for v in autorises["vehicules"]:
        fin = v.get("valide_jusqu_au")
        v["expiree"] = bool(fin) and fin < aujourd_hui
    return {"profils": autorises["profils"], "vehicules": autorises["vehicules"],
            "alerte": alerte["vehicules"]}


# ---------------------------------------------------------------------------
# Contrôles
# ---------------------------------------------------------------------------
def normaliser_plaque(texte: str) -> str:
    if not (texte or "").strip():
        raise ErreurSaisie("Saisissez une plaque.")
    plaque = post_traiter(texte, 1.0)
    if not plaque["format_valid"]:
        raise ErreurSaisie(f"« {texte} » n'est pas au format attendu (ex. LT 123 AB).")
    return plaque["normalized"]


def _verifier_date(texte: str):
    if not texte:
        return None
    try:
        return date.fromisoformat(texte).isoformat()
    except ValueError:
        raise ErreurSaisie("Date de fin de validité invalide (format AAAA-MM-JJ).")


# ---------------------------------------------------------------------------
# Véhicules autorisés
# ---------------------------------------------------------------------------
def ajouter_vehicule(plaque: str, proprietaire: str, profil: str,
                     valide_jusqu_au: str = "") -> dict:
    """Renvoie {plaque, avertissements}. Lève ErreurSaisie si la saisie est refusée."""
    plaque = normaliser_plaque(plaque)
    fin = _verifier_date(valide_jusqu_au)
    with _verrou:
        donnees = _lire(paths.VEHICULES_AUTORISES)
        if profil not in donnees["profils"]:
            raise ErreurSaisie(f"Profil inconnu : {profil}.")
        if any(v["plaque"] == plaque for v in donnees["vehicules"]):
            raise ErreurSaisie(f"La plaque {plaque} est déjà enregistrée.")
        fiche = {"plaque": plaque, "proprietaire": (proprietaire or "").strip() or "(non renseigné)",
                 "profil": profil, "ajoute_le": date.today().isoformat()}
        if fin:
            fiche["valide_jusqu_au"] = fin
        donnees["vehicules"].append(fiche)
        _ecrire(paths.VEHICULES_AUTORISES, donnees)
    _journaliser("AJOUT_AUTORISE", plaque, f"{profil} {fiche['proprietaire']} fin={fin or '-'}")
    return {"plaque": plaque, "avertissements": _avertissements(plaque)}


def modifier_vehicule(plaque: str, proprietaire: str, profil: str,
                      valide_jusqu_au: str = "") -> dict:
    plaque = normaliser_plaque(plaque)
    fin = _verifier_date(valide_jusqu_au)
    with _verrou:
        donnees = _lire(paths.VEHICULES_AUTORISES)
        if profil not in donnees["profils"]:
            raise ErreurSaisie(f"Profil inconnu : {profil}.")
        for v in donnees["vehicules"]:
            if v["plaque"] == plaque:
                v["proprietaire"] = (proprietaire or "").strip() or "(non renseigné)"
                v["profil"] = profil
                if fin:
                    v["valide_jusqu_au"] = fin
                else:
                    v.pop("valide_jusqu_au", None)
                break
        else:
            raise ErreurSaisie(f"La plaque {plaque} n'est pas enregistrée.")
        _ecrire(paths.VEHICULES_AUTORISES, donnees)
    _journaliser("MODIF_AUTORISE", plaque, f"{profil} fin={fin or '-'}")
    return {"plaque": plaque, "avertissements": _avertissements(plaque)}


def supprimer_vehicule(plaque: str) -> dict:
    plaque = normaliser_plaque(plaque)
    with _verrou:
        donnees = _lire(paths.VEHICULES_AUTORISES)
        avant = len(donnees["vehicules"])
        donnees["vehicules"] = [v for v in donnees["vehicules"] if v["plaque"] != plaque]
        if len(donnees["vehicules"]) == avant:
            raise ErreurSaisie(f"La plaque {plaque} n'est pas enregistrée.")
        _ecrire(paths.VEHICULES_AUTORISES, donnees)
    _journaliser("SUPPR_AUTORISE", plaque)
    return {"plaque": plaque, "avertissements": []}


# ---------------------------------------------------------------------------
# Liste d'alerte
# ---------------------------------------------------------------------------
def ajouter_alerte(plaque: str, motif: str) -> dict:
    plaque = normaliser_plaque(plaque)
    with _verrou:
        donnees = _lire(paths.LISTE_ALERTE)
        if any(v["plaque"] == plaque for v in donnees["vehicules"]):
            raise ErreurSaisie(f"La plaque {plaque} est déjà dans la liste d'alerte.")
        donnees["vehicules"].append({"plaque": plaque,
                                     "motif": (motif or "").strip() or "(non précisé)",
                                     "ajoute_le": date.today().isoformat()})
        _ecrire(paths.LISTE_ALERTE, donnees)
    _journaliser("AJOUT_ALERTE", plaque, motif)
    return {"plaque": plaque, "avertissements": _avertissements(plaque)}


def supprimer_alerte(plaque: str) -> dict:
    plaque = normaliser_plaque(plaque)
    with _verrou:
        donnees = _lire(paths.LISTE_ALERTE)
        avant = len(donnees["vehicules"])
        donnees["vehicules"] = [v for v in donnees["vehicules"] if v["plaque"] != plaque]
        if len(donnees["vehicules"]) == avant:
            raise ErreurSaisie(f"La plaque {plaque} n'est pas dans la liste d'alerte.")
        _ecrire(paths.LISTE_ALERTE, donnees)
    _journaliser("SUPPR_ALERTE", plaque)
    return {"plaque": plaque, "avertissements": []}


def _avertissements(plaque: str) -> list[str]:
    """Conflit : plaque à la fois autorisée et signalée."""
    autorisee = any(v["plaque"] == plaque for v in _lire(paths.VEHICULES_AUTORISES)["vehicules"])
    en_alerte = any(v["plaque"] == plaque for v in _lire(paths.LISTE_ALERTE)["vehicules"])
    if autorisee and en_alerte:
        return [f"Attention : {plaque} est à la fois autorisée ET dans la liste d'alerte. "
                "Au passage, l'ALERTE sera prioritaire."]
    return []


# ---------------------------------------------------------------------------
# Restauration des données de démonstration
# ---------------------------------------------------------------------------
def restaurer_demo():
    """Remet les fichiers d'origine (copies dans data/origine/)."""
    with _verrou:
        shutil.copyfile(paths.DATA / "origine" / "vehicules_autorises.json", paths.VEHICULES_AUTORISES)
        shutil.copyfile(paths.DATA / "origine" / "liste_alerte.json", paths.LISTE_ALERTE)
    _journaliser("RESTAURATION", "-", "données de démonstration")


if __name__ == "__main__":
    r = lister()
    print("Profils :", ", ".join(r["profils"]))
    for v in r["vehicules"]:
        print(" autorisé :", v)
    for v in r["alerte"]:
        print(" alerte   :", v)
