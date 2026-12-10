"""
(Bonus) Occupation des places de parking, vue par une caméra fixe.

Les places sont des polygones définis dans config/places.json (coordonnées
relatives 0..1). Une place est OCCUPÉE si le centre d'une boîte de véhicule
détectée par YOLO se trouve dans son polygone (cv2.pointPolygonTest).
Le parking est PLEIN si toutes les places sont occupées : ce fait alimente la
règle R13 du système expert.

Test isolé :  python -m app.vision.occupancy data/demo/mon_parking.jpg
"""
import sys

import cv2
import numpy as np

from app import paths


def charger_places() -> list[dict]:
    if not paths.PLACES.exists():
        return []
    return paths.charger_json(paths.PLACES)["places"]


def polygone_pixels(place: dict, largeur: int, hauteur: int) -> np.ndarray:
    return np.array([[x * largeur, y * hauteur] for x, y in place["polygone"]],
                    dtype=np.int32)


def etat_places(vehicules: list[dict], places: list[dict], largeur: int, hauteur: int) -> dict:
    """vehicules : liste de {bbox: [x1, y1, x2, y2], ...} (sortie du détecteur)."""
    resultat = []
    for place in places:
        poly = polygone_pixels(place, largeur, hauteur)
        occupee = False
        for v in vehicules:
            x1, y1, x2, y2 = v["bbox"]
            centre = (float((x1 + x2) / 2), float((y1 + y2) / 2))
            if cv2.pointPolygonTest(poly, centre, False) >= 0:   # dedans ou sur le bord
                occupee = True
                break
        resultat.append({"id": place["id"], "zone": place["zone"], "occupee": occupee})
    nb_occupees = sum(p["occupee"] for p in resultat)
    return {"places": resultat, "nb_places": len(resultat), "nb_occupees": nb_occupees,
            "nb_libres": len(resultat) - nb_occupees,
            "plein": bool(resultat) and nb_occupees == len(resultat)}


def annoter_places(image, etat: dict, places: list[dict], vehicules: list[dict]):
    sortie = image.copy()
    h, w = sortie.shape[:2]
    epaisseur = max(2, w // 400)
    for place, info in zip(places, etat["places"]):
        poly = polygone_pixels(place, w, h)
        couleur = (40, 40, 220) if info["occupee"] else (60, 170, 60)
        calque = sortie.copy()
        cv2.fillPoly(calque, [poly], couleur)
        sortie = cv2.addWeighted(calque, 0.25, sortie, 0.75, 0)
        cv2.polylines(sortie, [poly], True, couleur, epaisseur)
        x, y = poly.min(axis=0)
        cv2.putText(sortie, f"{info['id']} {'occupee' if info['occupee'] else 'libre'}",
                    (int(x) + 8, int(y) + 30), cv2.FONT_HERSHEY_SIMPLEX, max(0.6, w / 1200),
                    couleur, epaisseur)
    for v in vehicules:
        x1, y1, x2, y2 = v["bbox"]
        cv2.rectangle(sortie, (x1, y1), (x2, y2), (255, 200, 0), epaisseur)
        cv2.circle(sortie, ((x1 + x2) // 2, (y1 + y2) // 2), 6, (255, 200, 0), -1)
    return sortie


if __name__ == "__main__":
    from app.vision.detector import Detecteur
    from app.vision.pipeline import lire_image, ecrire_image
    image = lire_image(sys.argv[1])
    vehicules = Detecteur().detecter(image)
    places = charger_places()
    etat = etat_places(vehicules, places, image.shape[1], image.shape[0])
    print(etat)
    paths.SORTIES.mkdir(exist_ok=True)
    ecrire_image(paths.SORTIES / "test_occupation.jpg", annoter_places(image, etat, places, vehicules))
    print("Image annotée :", paths.SORTIES / "test_occupation.jpg")
