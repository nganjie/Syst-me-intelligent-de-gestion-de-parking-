"""
Télécharge les modèles dans Programme/models (À FAIRE UNE SEULE FOIS, avec Internet).
Appelé par outils/preparer_cle.bat. À l'exécution, l'application ne télécharge rien.

    python outils/telecharger_modeles.py
"""
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import paths  # noqa: E402

URL_YOLO = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8n.pt"


def main():
    paths.MODELS.mkdir(exist_ok=True)
    paths.EASYOCR_DOSSIER.mkdir(exist_ok=True)

    if paths.YOLO_MODELE.exists() and paths.YOLO_MODELE.stat().st_size > 1_000_000:
        print("[OK] yolov8n.pt déjà présent")
    else:
        print("Téléchargement de yolov8n.pt ...")
        urllib.request.urlretrieve(URL_YOLO, paths.YOLO_MODELE)
        print("[OK] yolov8n.pt")

    attendus = ["craft_mlt_25k.pth", "english_g2.pth"]
    if all((paths.EASYOCR_DOSSIER / f).exists() for f in attendus):
        print("[OK] modèles EasyOCR déjà présents")
    else:
        print("Téléchargement des modèles EasyOCR (environ 100 Mo) ...")
        import easyocr
        easyocr.Reader(["en"], gpu=False, model_storage_directory=str(paths.EASYOCR_DOSSIER),
                       download_enabled=True, verbose=False)
        print("[OK] modèles EasyOCR")
    # Fichiers temporaires éventuellement laissés par EasyOCR
    for f in paths.EASYOCR_DOSSIER.glob("*.zip"):
        f.unlink()


if __name__ == "__main__":
    main()
