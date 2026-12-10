"""
Lecture de la plaque d'immatriculation : EasyOCR + post-traitement par règles.

1. EasyOCR lit tous les textes visibles dans l'image (ou le recadrage du véhicule).
2. On construit des candidats (chaque texte seul, et les textes d'une même ligne
   mis bout à bout, car l'OCR coupe souvent « LT 123 AB » en plusieurs morceaux).
3. Chaque candidat est post-traité :
     - normalisation : majuscules, on ne garde que A-Z et 0-9 ;
     - correction des confusions O<->0, I<->1, B<->8, S<->5, Z<->2 selon la position
       attendue (lettre ou chiffre) dans un gabarit de plaque camerounaise
       (2 lettres + 3 ou 4 chiffres + 1 ou 2 lettres, ex. LT 123 AB) ;
     - validation par expression régulière.
4. On retient le meilleur candidat : format valide d'abord, puis confiance la plus haute.

Test isolé du post-traitement (sans modèle) :
    python -m app.vision.plate_reader "lt 12O ab"
Test avec EasyOCR sur une image :
    python -m app.vision.plate_reader data/demo/mon_image.jpg
"""

import re
import sys
from typing import Optional

from app import paths

# Confusions fréquentes de l'OCR
LETTRE_VERS_CHIFFRE = {"O": "0", "I": "1", "B": "8", "S": "5", "Z": "2"}
CHIFFRE_VERS_LETTRE = {v: k for k, v in LETTRE_VERS_CHIFFRE.items()}

_reglages = paths.settings()
REGEX_PLAQUE = re.compile(_reglages["regex_plaque"])
GABARITS = [tuple(g) for g in _reglages["gabarits_plaque"]]


def normaliser(texte: str) -> str:
    """Majuscules et suppression de tout ce qui n'est pas lettre ou chiffre."""
    return re.sub(r"[^A-Z0-9]", "", (texte or "").upper())


def appliquer_gabarit(texte: str, gabarit: tuple) -> Optional[tuple[str, list]]:
    """Essaie de faire correspondre `texte` au gabarit (nb_lettres, nb_chiffres,
    nb_lettres). Renvoie (texte corrigé, corrections) ou None si impossible."""
    l1, ch, l2 = gabarit
    if len(texte) != l1 + ch + l2:
        return None
    attendus = "L" * l1 + "C" * ch + "L" * l2          # L = lettre, C = chiffre
    resultat, corrections = [], []
    for position, (car, attendu) in enumerate(zip(texte, attendus), start=1):
        if attendu == "L" and car.isdigit():
            if car not in CHIFFRE_VERS_LETTRE:
                return None
            nouveau = CHIFFRE_VERS_LETTRE[car]
            corrections.append(f"{car}->{nouveau} position {position}")
            car = nouveau
        elif attendu == "C" and car.isalpha():
            if car not in LETTRE_VERS_CHIFFRE:
                return None
            nouveau = LETTRE_VERS_CHIFFRE[car]
            corrections.append(f"{car}->{nouveau} position {position}")
            car = nouveau
        resultat.append(car)
    return "".join(resultat), corrections


def formater(plaque: str) -> str:
    """LT123AB -> 'LT 123 AB' (pour l'affichage)."""
    m = re.match(r"^([A-Z]{2})(\d{3,4})([A-Z]{1,2})$", plaque)
    return " ".join(m.groups()) if m else plaque


def post_traiter(texte_brut: str, confiance: float) -> dict:
    """Texte brut de l'OCR -> bloc « plate » du contrat JSON."""
    nettoye = normaliser(texte_brut)
    meilleur = None                    # (nb_corrections, texte, corrections)

    # On essaie le texte entier, puis ses sous-chaînes (l'OCR ajoute parfois
    # des caractères parasites : « CMR », un tiret, un logo lu comme une lettre...)
    for longueur in range(len(nettoye), 5, -1):
        for debut in range(0, len(nettoye) - longueur + 1):
            morceau = nettoye[debut:debut + longueur]
            for gabarit in GABARITS:
                essai = appliquer_gabarit(morceau, gabarit)
                if essai and REGEX_PLAQUE.match(essai[0]):
                    if meilleur is None or len(essai[1]) < meilleur[0]:
                        meilleur = (len(essai[1]), essai[0], essai[1])
        if meilleur:                   # on garde la plus longue sous-chaîne valide
            break

    if meilleur:
        normalisee, corrections, valide = meilleur[1], meilleur[2], True
    else:
        normalisee, corrections, valide = nettoye, [], False

    return {
        "raw_text": texte_brut,
        "normalized": normalisee,
        "display": formater(normalisee),
        "ocr_confidence": round(float(confiance), 3),
        "format_valid": valide,
        "corrections_applied": corrections,
    }


def plaque_vide() -> dict:
    return {"raw_text": "", "normalized": "", "display": "", "ocr_confidence": 0.0,
            "format_valid": False, "corrections_applied": []}


# ---------------------------------------------------------------------------
# Lecteur EasyOCR (chargé une seule fois, au démarrage de l'application)
# ---------------------------------------------------------------------------
class LecteurPlaque:
    def __init__(self):
        import easyocr                 # import lourd : seulement si on lit des images
        self.reader = easyocr.Reader(
            ["en"], gpu=False,
            model_storage_directory=str(paths.EASYOCR_DOSSIER),
            download_enabled=False,    # aucun téléchargement : modèles déjà sur la clé
            verbose=False,
        )

    @staticmethod
    def _candidats(resultats: list) -> list[tuple[str, float]]:
        """Construit les textes candidats à partir des détections EasyOCR."""
        candidats = [(texte, conf) for _, texte, conf in resultats]
        # Regroupement par ligne : centres verticaux proches
        elements = []
        for boite, texte, conf in resultats:
            ys = [p[1] for p in boite]
            xs = [p[0] for p in boite]
            elements.append({"y": sum(ys) / 4, "h": max(ys) - min(ys), "x": min(xs),
                             "texte": texte, "conf": conf})
        elements.sort(key=lambda e: e["y"])
        lignes = []
        for e in elements:
            if lignes and abs(e["y"] - lignes[-1][-1]["y"]) < 0.6 * max(e["h"], 1):
                lignes[-1].append(e)
            else:
                lignes.append([e])
        for ligne in lignes:
            if len(ligne) > 1:
                ligne.sort(key=lambda e: e["x"])
                texte = " ".join(e["texte"] for e in ligne)
                conf = sum(e["conf"] for e in ligne) / len(ligne)
                candidats.append((texte, conf))
        return candidats

    def lire(self, image_bgr) -> dict:
        """Lit la plaque dans une image OpenCV (BGR). Renvoie le bloc « plate »."""
        import cv2
        gris = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        # Les petits recadrages sont agrandis : l'OCR lit mieux les grands caractères
        if gris.shape[1] < 600:
            facteur = 600 / gris.shape[1]
            gris = cv2.resize(gris, None, fx=facteur, fy=facteur,
                              interpolation=cv2.INTER_CUBIC)
        resultats = self.reader.readtext(
            gris, allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -")
        if not resultats:
            return plaque_vide()

        evalues = [post_traiter(t, c) for t, c in self._candidats(resultats)]
        # Meilleur : format valide d'abord, puis confiance la plus haute.
        # Si aucun n'est valide : le texte le plus long (c'est sûrement la plaque,
        # et non un petit texte parasite comme « CMR »).
        evalues.sort(key=lambda p: (p["format_valid"],
                                    p["ocr_confidence"] if p["format_valid"] else len(p["normalized"]),
                                    p["ocr_confidence"]), reverse=True)
        meilleur = evalues[0]
        if not meilleur["normalized"]:
            return plaque_vide()
        return meilleur


if __name__ == "__main__":
    import json
    argument = " ".join(sys.argv[1:]) or "lt 12O ab"
    if argument.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
        import cv2
        image = cv2.imread(argument)
        print(json.dumps(LecteurPlaque().lire(image), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(post_traiter(argument, 0.9), indent=2, ensure_ascii=False))
