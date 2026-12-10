"""
Lecture de la plaque d'immatriculation : EasyOCR + post-traitement par règles.

1. EasyOCR lit tous les textes visibles dans l'image (ou le recadrage du véhicule).
2. On construit des candidats (chaque texte seul, les textes d'une même ligne
   mis bout à bout, et deux lignes superposées pour les plaques sur deux lignes).
3. Chaque candidat est post-traité :
     - normalisation : majuscules, on ne garde que A-Z et 0-9 ;
     - correction des confusions O<->0, I<->1, B<->8, S<->5, Z<->2 selon la position
       attendue (lettre ou chiffre) dans un gabarit de plaque camerounaise
       (2 lettres + 3 ou 4 chiffres + 1 ou 2 lettres, ex. LT 123 AB) ;
     - validation par expression régulière.
4. On retient le meilleur candidat : format valide d'abord, puis confiance la plus haute.
5. Seconde lecture : on zoome sur la zone de la plaque et on relit (lecture plus sûre).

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
    def _elements(resultats: list, dx: float = 0, dy: float = 0, echelle: float = 1) -> list[dict]:
        """Détections EasyOCR -> boîtes simples (x1, y1, x2, y2) dans l'image d'origine."""
        elements = []
        for boite, texte, conf in resultats:
            xs = [p[0] / echelle + dx for p in boite]
            ys = [p[1] / echelle + dy for p in boite]
            elements.append({"x1": min(xs), "x2": max(xs), "y1": min(ys), "y2": max(ys),
                             "h": max(max(ys) - min(ys), 1), "texte": texte, "conf": conf})
        return elements

    @staticmethod
    def _candidats(elements: list) -> list[tuple[str, float, list]]:
        """Construit les textes candidats : (texte, confiance, éléments utilisés).

        - chaque texte seul ;
        - les morceaux d'une même ligne mis bout à bout (« LT 123 » + « AB ») ;
        - deux lignes superposées (plaques sur deux lignes : « CE » au-dessus de « 594 FL »).
        Deux morceaux ne sont assemblés que s'ils ont une hauteur de caractères proche :
        cela écarte les petits textes comme « CMR » ou le nom du garage.
        """
        def hauteurs_proches(a, b, ratio):
            return min(a["h"], b["h"]) / max(a["h"], b["h"]) >= ratio

        candidats = [(e["texte"], e["conf"], [e]) for e in elements]

        # 1) Lignes : chevauchement vertical > 50 % et écart horizontal faible
        lignes = []
        for e in sorted(elements, key=lambda e: e["x1"]):
            for ligne in lignes:
                d = ligne[-1]
                chevauchement = min(d["y2"], e["y2"]) - max(d["y1"], e["y1"])
                if (chevauchement > 0.5 * min(d["h"], e["h"]) and hauteurs_proches(d, e, 0.7)
                        and e["x1"] - d["x2"] < 1.5 * max(d["h"], e["h"])):
                    ligne.append(e)
                    break
            else:
                lignes.append([e])
        for ligne in lignes:
            if len(ligne) > 1:
                candidats.append((" ".join(e["texte"] for e in ligne),
                                  sum(e["conf"] for e in ligne) / len(ligne), ligne))

        # 2) Deux lignes superposées : la ligne du haut touche celle du bas
        def boite(ligne):
            return {"x1": min(e["x1"] for e in ligne), "x2": max(e["x2"] for e in ligne),
                    "y1": min(e["y1"] for e in ligne), "y2": max(e["y2"] for e in ligne),
                    "h": max(e["h"] for e in ligne)}
        for haut in lignes:
            for bas in lignes:
                bh, bb = boite(haut), boite(bas)
                if haut is bas or bh["y1"] >= bb["y1"]:
                    continue
                ecart = bb["y1"] - bh["y2"]
                recouvre = min(bh["x2"], bb["x2"]) - max(bh["x1"], bb["x1"]) > 0
                if (abs(ecart) < 0.5 * bh["h"] and recouvre and hauteurs_proches(bh, bb, 0.5)):
                    morceaux = haut + bas
                    candidats.append((" ".join(e["texte"] for e in morceaux),
                                      sum(e["conf"] for e in morceaux) / len(morceaux), morceaux))
        return candidats

    def _lire_passe(self, gris, dx=0, dy=0) -> tuple[Optional[dict], list]:
        """Une lecture EasyOCR. Renvoie (meilleur bloc « plate », éléments utilisés)."""
        import cv2
        echelle = 1.0
        # Les petites images sont agrandies : l'OCR lit mieux les grands caractères
        if gris.shape[1] < 600:
            echelle = 600 / gris.shape[1]
            gris = cv2.resize(gris, None, fx=echelle, fy=echelle,
                              interpolation=cv2.INTER_CUBIC)
        resultats = self.reader.readtext(
            gris, allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -")
        if not resultats:
            return None, []
        evalues = [(post_traiter(t, c), morceaux)
                   for t, c, morceaux in self._candidats(self._elements(resultats, dx, dy, echelle))]
        # Meilleur : format valide d'abord, puis confiance la plus haute.
        # Si aucun n'est valide : le texte le plus long (c'est sûrement la plaque,
        # et non un petit texte parasite comme « CMR »).
        evalues.sort(key=lambda pm: (pm[0]["format_valid"],
                                     pm[0]["ocr_confidence"] if pm[0]["format_valid"]
                                     else len(pm[0]["normalized"]),
                                     pm[0]["ocr_confidence"]), reverse=True)
        return evalues[0]

    def lire(self, image_bgr) -> dict:
        """Lit la plaque dans une image OpenCV (BGR). Renvoie le bloc « plate ».

        Passe 1 : lecture de toute l'image -> on repère où se trouve la plaque.
        Passe 2 : on recadre la zone de la plaque, on l'agrandit et on relit.
                  On garde la lecture la plus sûre des deux.
        """
        import cv2
        gris = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        meilleur, morceaux = self._lire_passe(gris)
        if meilleur is None or not meilleur["normalized"]:
            return plaque_vide()

        # Passe 2 : zoom sur la zone de la plaque (marge autour des caractères)
        x1 = min(e["x1"] for e in morceaux); x2 = max(e["x2"] for e in morceaux)
        y1 = min(e["y1"] for e in morceaux); y2 = max(e["y2"] for e in morceaux)
        marge = 0.2 * (y2 - y1)
        x1, y1 = int(max(0, x1 - marge)), int(max(0, y1 - marge))
        x2, y2 = int(min(gris.shape[1], x2 + marge)), int(min(gris.shape[0], y2 + marge))
        zone = gris[y1:y2, x1:x2]
        if zone.size and zone.shape[0] >= 8:
            facteur = max(1.0, 120 / zone.shape[0])     # plaque d'environ 120 px de haut
            zone = cv2.resize(zone, None, fx=facteur, fy=facteur, interpolation=cv2.INTER_CUBIC)
            relu, _ = self._lire_passe(zone)
            # On n'accepte la relecture que si c'est bien la même plaque, à 2 caractères
            # près : le zoom ne doit pas « sauter » sur un autre texte (garage, téléphone).
            proche = relu and len(relu["normalized"]) == len(meilleur["normalized"]) and sum(
                a != b for a, b in zip(relu["normalized"], meilleur["normalized"])) <= 2
            if proche and (
                    (relu["format_valid"], relu["ocr_confidence"])
                    > (meilleur["format_valid"], meilleur["ocr_confidence"])):
                meilleur = relu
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
