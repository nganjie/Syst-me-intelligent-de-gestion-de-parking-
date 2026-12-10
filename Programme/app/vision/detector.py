"""
Détection des véhicules avec YOLOv8n pré-entraîné sur COCO (aucun entraînement).

On ne garde que les classes utiles : car, truck, bus, motorcycle.
Si plusieurs véhicules sont visibles, on retient le plus grand (le plus proche
de la caméra, donc celui qui se présente à la barrière).

Test isolé :  python -m app.vision.detector data/demo/mon_image.jpg
"""

import os
import sys

from app import paths

# Mode hors ligne : ultralytics ne doit jamais tenter d'accéder à Internet
os.environ.setdefault("YOLO_OFFLINE", "1")


class Detecteur:
    def __init__(self):
        from ultralytics import YOLO               # import lourd, fait une seule fois
        if not paths.YOLO_MODELE.exists():
            raise FileNotFoundError(f"Modèle introuvable : {paths.YOLO_MODELE}")
        self.modele = YOLO(str(paths.YOLO_MODELE))
        reglages = paths.settings()
        self.classes = set(reglages["yolo_classes"])
        self.confiance_min = reglages["yolo_confiance_min"]

    def detecter(self, image_bgr) -> list[dict]:
        """Renvoie la liste des véhicules : {class, detection_confidence, bbox}."""
        resultat = self.modele.predict(image_bgr, conf=self.confiance_min,
                                       verbose=False, device="cpu")[0]
        vehicules = []
        for boite in resultat.boxes:
            nom = resultat.names[int(boite.cls)]
            if nom in self.classes:
                x1, y1, x2, y2 = [int(v) for v in boite.xyxy[0].tolist()]
                vehicules.append({"class": nom,
                                  "detection_confidence": round(float(boite.conf), 3),
                                  "bbox": [x1, y1, x2, y2]})
        return vehicules

    def vehicule_principal(self, image_bgr) -> dict:
        """Bloc « vehicle » du contrat JSON (le plus grand véhicule détecté)."""
        vehicules = self.detecter(image_bgr)
        if not vehicules:
            return {"detected": False, "class": None,
                    "detection_confidence": 0.0, "bbox": None}
        aire = lambda v: (v["bbox"][2] - v["bbox"][0]) * (v["bbox"][3] - v["bbox"][1])
        principal = max(vehicules, key=aire)
        return {"detected": True, **principal, "nb_vehicules": len(vehicules)}


if __name__ == "__main__":
    import json
    from app.vision.pipeline import lire_image
    image = lire_image(sys.argv[1])
    d = Detecteur()
    print(json.dumps(d.detecter(image), indent=2))
    print("Véhicule principal :", d.vehicule_principal(image))
