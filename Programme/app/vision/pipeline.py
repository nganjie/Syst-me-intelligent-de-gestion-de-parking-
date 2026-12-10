"""
Chaîne de vision complète : image (ou vidéo) -> événement JSON (contrat) + image annotée.

  1. YOLOv8n détecte le véhicule principal ;
  2. EasyOCR lit la plaque dans le recadrage du véhicule
     (si aucun véhicule n'est détecté ou si rien n'est lu dans le recadrage,
      l'OCR est tenté sur l'image entière : utile pour les photos rapprochées) ;
  3. l'événement est construit au format du contrat JSON (facts.nouvel_evenement).

Pour une vidéo, on analyse quelques images réparties sur toute la durée et on
garde celle dont la lecture de plaque est la meilleure.

Test isolé :  python -m app.vision.pipeline data/demo/mon_image.jpg
"""

import sys
from pathlib import Path

import cv2
import numpy as np

from app import paths
from app.expert.facts import nouvel_evenement
from app.vision.detector import Detecteur
from app.vision.plate_reader import LecteurPlaque, plaque_vide

EXTENSIONS_VIDEO = (".mp4", ".avi", ".mov", ".mkv")
COULEURS = {   # BGR
    "ACCES_ACCORDE": (60, 170, 60), "ACCES_REFUSE": (40, 40, 220),
    "VALIDATION_OPERATEUR": (0, 165, 255), "ALERTE": (180, 0, 200),
    "AUCUNE_ACTION": (128, 128, 128),
}


LARGEUR_MAX = 1280          # largeur maximale des images analysées (pixels)


def reduire(image: np.ndarray) -> np.ndarray:
    """Les grandes photos (téléphone : 2000 px et plus) sont réduites à 1280 px de
    large : l'analyse est deux à trois fois plus rapide. Si la plaque n'est pas lue
    sur l'image réduite, on relit la photo en pleine résolution."""
    if image.shape[1] > LARGEUR_MAX:
        facteur = LARGEUR_MAX / image.shape[1]
        image = cv2.resize(image, None, fx=facteur, fy=facteur, interpolation=cv2.INTER_AREA)
    return image


def lire_image(chemin) -> np.ndarray:
    """Lecture compatible avec les accents dans les chemins Windows
    (cv2.imread échoue sur « C:/Users/Félix/... »)."""
    donnees = np.fromfile(str(chemin), dtype=np.uint8)
    image = cv2.imdecode(donnees, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Image illisible : {chemin}")
    return image


def ecrire_image(chemin, image):
    ok, tampon = cv2.imencode(Path(chemin).suffix or ".jpg", image)
    if ok:
        tampon.tofile(str(chemin))


def images_video(chemin, nb_images: int = 12) -> list[np.ndarray]:
    """Extrait `nb_images` images réparties régulièrement dans la vidéo."""
    capture = cv2.VideoCapture(str(chemin))
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    images = []
    for i in range(nb_images):
        capture.set(cv2.CAP_PROP_POS_FRAMES, int(i * total / nb_images))
        ok, image = capture.read()
        if ok:
            images.append(image)
    capture.release()
    if not images:
        raise ValueError(f"Vidéo illisible : {chemin}")
    return images


class PipelineVision:
    """Charge les modèles UNE SEULE FOIS (au démarrage de l'application)."""

    def __init__(self):
        self.detecteur = Detecteur()
        self.lecteur = LecteurPlaque()

    def analyser_image(self, image) -> tuple[dict, dict]:
        """Renvoie (bloc vehicle, bloc plate) pour une image OpenCV."""
        vehicule = self.detecteur.vehicule_principal(image)
        plaque = plaque_vide()
        if vehicule["detected"]:
            x1, y1, x2, y2 = vehicule["bbox"]
            recadrage = image[max(0, y1):y2, max(0, x1):x2]
            if recadrage.size:
                plaque = self.lecteur.lire(recadrage)
        if not plaque["format_valid"]:
            # Repli : OCR sur l'image entière
            plaque_entiere = self.lecteur.lire(image)
            if plaque_entiere["format_valid"] or not plaque["normalized"]:
                plaque = plaque_entiere
        return vehicule, plaque

    def analyser_fichier(self, chemin, **contexte) -> tuple[dict, np.ndarray]:
        """Fichier image ou vidéo -> (événement au format du contrat, image retenue)."""
        chemin = Path(chemin)
        if chemin.suffix.lower() in EXTENSIONS_VIDEO:
            meilleur = None
            for image in map(reduire, images_video(chemin)):
                vehicule, plaque = self.analyser_image(image)
                score = (plaque["format_valid"], plaque["ocr_confidence"])
                if meilleur is None or score > meilleur[0]:
                    meilleur = (score, vehicule, plaque, image)
            _, vehicule, plaque, image = meilleur
        else:
            originale = lire_image(chemin)
            image = reduire(originale)
            vehicule, plaque = self.analyser_image(image)
            if not plaque["format_valid"] and image is not originale:
                # Dernier recours : relire la photo en pleine résolution (plus lent)
                plaque_hd = self.lecteur.lire(originale)
                if plaque_hd["format_valid"]:
                    plaque = plaque_hd

        try:
            source = chemin.resolve().relative_to(paths.PROGRAMME).as_posix()
        except ValueError:
            source = chemin.name
        evenement = nouvel_evenement(source, vehicule, plaque, **contexte)
        return evenement, image


def annoter(image: np.ndarray, evenement: dict, decision: str = None) -> np.ndarray:
    """Dessine la boîte du véhicule, la plaque lue et la décision."""
    sortie = image.copy()
    couleur = COULEURS.get(decision, (255, 200, 0))
    epaisseur = max(2, sortie.shape[1] // 400)
    echelle = max(0.6, sortie.shape[1] / 1200)
    vehicule = evenement.get("vehicle") or {}
    plaque = evenement.get("plate") or {}

    if vehicule.get("bbox"):
        x1, y1, x2, y2 = vehicule["bbox"]
        cv2.rectangle(sortie, (x1, y1), (x2, y2), couleur, epaisseur)
        etiquette = f"{vehicule['class']} {vehicule['detection_confidence']:.2f}"
        cv2.putText(sortie, etiquette, (x1, max(25, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX,
                    echelle, couleur, epaisseur)

    lignes = [f"Plaque : {plaque.get('display') or plaque.get('normalized') or '-'}"
              f"  (OCR {plaque.get('ocr_confidence', 0):.2f})"]
    if decision:
        lignes.append(decision)
    hauteur = int(40 * echelle) * len(lignes) + 10
    cv2.rectangle(sortie, (0, 0), (sortie.shape[1], hauteur), (0, 0, 0), -1)
    for i, ligne in enumerate(lignes):
        cv2.putText(sortie, ligne, (10, int(32 * echelle) + i * int(40 * echelle)),
                    cv2.FONT_HERSHEY_SIMPLEX, echelle,
                    couleur if i == 1 else (255, 255, 255), epaisseur)
    return sortie


if __name__ == "__main__":
    import json
    from app.expert.decision import analyser
    pipeline = PipelineVision()
    evenement, image = pipeline.analyser_fichier(sys.argv[1])
    sortie = analyser(evenement)
    print(json.dumps(evenement, indent=2, ensure_ascii=False))
    print("Décision :", sortie["decision"], sortie["certainty"])
    paths.SORTIES.mkdir(exist_ok=True)
    fichier = paths.SORTIES / "test_pipeline.jpg"
    ecrire_image(fichier, annoter(image, evenement, sortie["decision"]))
    print("Image annotée :", fichier)
