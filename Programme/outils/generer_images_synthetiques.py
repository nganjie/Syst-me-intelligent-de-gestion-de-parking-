"""
Génère des images SYNTHÉTIQUES de plaques camerounaises pour tester la chaîne
quand on n'a pas encore de vraies photos. Elles sont nommées « synthetique_* ».

!!! Elles ne remplacent pas vos propres photos de véhicules pour la démo et le
!!! rapport : YOLO ne détecte pas de « voiture » dessinée, c'est donc le repli
!!! « OCR sur l'image entière » qui lit la plaque.

Lancer (depuis le dossier Programme) :  python outils/generer_images_synthetiques.py
"""
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import paths  # noqa: E402

POLICES = ["DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"]


def police(taille):
    for nom in POLICES:
        try:
            return ImageFont.truetype(nom, taille)
        except OSError:
            continue
    return ImageFont.load_default()


def dessiner_plaque(texte: str) -> Image.Image:
    plaque = Image.new("RGB", (520, 120), "white")
    d = ImageDraw.Draw(plaque)
    d.rectangle([3, 3, 516, 116], outline="black", width=6)
    d.text((18, 44), "CMR", font=police(22), fill=(0, 100, 0))
    taille = 78                         # police réduite jusqu'à ce que le texte tienne
    while taille > 30 and d.textlength(texte, font=police(taille)) > 420:
        taille -= 2
    d.text((82, 60), texte, font=police(taille), fill="black", anchor="lm")
    return plaque


def scene(texte: str, flou: float = 0.0, graine: int = 0) -> Image.Image:
    """Arrière stylisé d'un véhicule avec la plaque au centre."""
    rnd = random.Random(graine)
    image = Image.new("RGB", (1000, 700), (rnd.randint(150, 200),) * 3)
    d = ImageDraw.Draw(image)
    carrosserie = tuple(rnd.randint(20, 160) for _ in range(3))
    d.rounded_rectangle([120, 150, 880, 620], radius=60, fill=carrosserie)
    d.rounded_rectangle([210, 180, 790, 340], radius=30, fill=(40, 50, 60))   # lunette
    d.rectangle([140, 380, 260, 440], fill=(200, 30, 30))                      # feux
    d.rectangle([740, 380, 860, 440], fill=(200, 30, 30))
    image.paste(dessiner_plaque(texte), (240, 440))
    if flou:
        image = image.filter(ImageFilter.GaussianBlur(flou))
    return image


if __name__ == "__main__":
    dossier = paths.DATA / "synthetique"
    dossier.mkdir(parents=True, exist_ok=True)
    cas = [
        ("synthetique_01_personnel.jpg", "LT 123 AB", 0),
        ("synthetique_02_visiteur.jpg", "CE 999 ZZ", 0),
        ("synthetique_03_alerte.jpg", "OU 555 XY", 0),
        ("synthetique_04_etudiant.jpg", "CE 207 FG", 0),
        ("synthetique_05_floue.jpg", "LT 4521 CD", 3.5),
    ]
    for i, (nom, texte, flou) in enumerate(cas):
        scene(texte, flou, graine=i).save(dossier / nom, quality=90)
        print("créé :", dossier / nom)
