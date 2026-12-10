"""
Interface de supervision : petit serveur Flask local (http://127.0.0.1:5000),
ouvert automatiquement dans le navigateur. Aucune ressource Internet (pas de CDN).

Routes
  GET  /                 page de supervision
  GET  /api/etat         état du chargement des modèles de vision
  GET  /api/demo         liste des fichiers de data/demo
  POST /api/analyser     analyse d'une image/vidéo (démo ou téléversée)
  POST /api/manuel       saisie manuelle de la plaque (mode secours)
  POST /api/operateur    décision de l'opérateur (valider / refuser)
  POST /api/occupation   (bonus) occupation des places sur une image de caméra fixe
  GET  /api/historique   derniers passages
  GET  /api/referentiel                    véhicules autorisés, profils, liste d'alerte
  POST /api/vehicules[/<plaque>/modifier|supprimer]   gestion des véhicules autorisés
  POST /api/alerte[/<plaque>/supprimer]                gestion de la liste d'alerte
  POST /api/referentiel/restaurer          remet les données de démonstration
"""
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from app import paths
from app.expert.decision import analyser
from app.expert.facts import evenement_manuel
from app.storage import history, referentiel

EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".mp4", ".avi", ".mov", ".mkv")


class EtatVision:
    """Chargement des modèles en arrière-plan : l'interface reste utilisable
    (saisie manuelle) pendant le chargement, et même si celui-ci échoue."""

    def __init__(self):
        self.pipeline = None
        self.etat = "chargement"
        self.message = "Chargement des modèles (YOLOv8n, EasyOCR)…"
        self.verrou = threading.Lock()       # un seul passage dans les modèles à la fois

    def charger(self):
        debut = time.time()
        try:
            from app.vision.pipeline import PipelineVision
            self.pipeline = PipelineVision()
            self.etat = "pret"
            self.message = f"Vision prête (chargée en {time.time() - debut:.0f} s)."
        except Exception as e:                  # la démo continue en saisie manuelle
            traceback.print_exc()
            self.etat = "erreur"
            self.message = (f"Vision indisponible ({type(e).__name__} : {e}). "
                            "Utilisez la saisie manuelle.")


def _contexte(formulaire) -> dict:
    """Heure, porte et zone choisies dans l'interface."""
    heure = formulaire.get("heure")
    return {
        "heure": int(heure) if heure not in (None, "") else datetime.now().hour,
        "porte": formulaire.get("porte") or paths.settings()["porte_par_defaut"],
        "zone": formulaire.get("zone") or None,
        # bonus R13 : connu seulement si la case « Parking complet » est cochée
        "parking_plein": True if formulaire.get("parking_plein") == "1" else None,
    }


def creer_application(vision: EtatVision) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024      # vidéos jusqu'à 200 Mo
    televersements = paths.SORTIES / "televersements"

    def repondre(evenement, sortie, image=None):
        """Enregistre dans l'historique et renvoie le résultat au navigateur."""
        history.enregistrer(evenement, sortie)
        resultat = {"evenement": evenement, "sortie": sortie, "image": None}
        if image is not None:
            from app.vision.pipeline import annoter, ecrire_image
            nom = "annotee_" + evenement["event_id"].replace(":", "-") + ".jpg"
            ecrire_image(paths.SORTIES / nom, annoter(image, evenement, sortie["decision"]))
            resultat["image"] = f"/sorties/{nom}"
        return jsonify(resultat)

    @app.get("/")
    def accueil():
        return render_template("index.html", heure=datetime.now().hour)

    @app.get("/api/etat")
    def etat():
        return jsonify({"etat": vision.etat, "message": vision.message})

    @app.get("/api/demo")
    def demo():
        fichiers = sorted(f.name for f in paths.DEMO.iterdir()
                          if f.suffix.lower() in EXTENSIONS) if paths.DEMO.exists() else []
        return jsonify(fichiers)

    @app.post("/api/analyser")
    def analyser_fichier():
        if vision.etat != "pret":
            return jsonify({"erreur": vision.message}), 503
        chemin, erreur = chemin_source()
        if erreur:
            return jsonify({"erreur": erreur}), 400
        try:
            with vision.verrou:
                evenement, image = vision.pipeline.analyser_fichier(chemin, **_contexte(request.form))
        except Exception as e:
            traceback.print_exc()
            return jsonify({"erreur": f"Échec de la vision : {e}. "
                                      "Utilisez la saisie manuelle."}), 500
        return repondre(evenement, analyser(evenement), image)

    def chemin_source():
        """Fichier téléversé, sinon image de démo choisie. Renvoie (chemin, erreur)."""
        fichier = request.files.get("fichier")
        if fichier and fichier.filename:
            televersements.mkdir(parents=True, exist_ok=True)
            nom = secure_filename(fichier.filename) or "image.jpg"
            if Path(nom).suffix.lower() not in EXTENSIONS:
                return None, "Format non pris en charge."
            chemin = televersements / f"{int(time.time())}_{nom}"
            fichier.save(chemin)
            return chemin, None
        chemin = paths.DEMO / Path(request.form.get("demo", "")).name
        if not chemin.is_file():
            return None, "Choisissez une image de démo ou un fichier."
        return chemin, None

    @app.post("/api/occupation")
    def occupation():
        if vision.etat != "pret":
            return jsonify({"erreur": vision.message}), 503
        chemin, erreur = chemin_source()
        if erreur:
            return jsonify({"erreur": erreur}), 400
        from app.vision.occupancy import annoter_places, charger_places, etat_places
        from app.vision.pipeline import ecrire_image, images_video, lire_image, EXTENSIONS_VIDEO
        places = charger_places()
        if not places:
            return jsonify({"erreur": "Aucune place définie dans config/places.json."}), 400
        image = (images_video(chemin, 1)[0] if chemin.suffix.lower() in EXTENSIONS_VIDEO
                 else lire_image(chemin))
        with vision.verrou:
            vehicules = vision.pipeline.detecteur.detecter(image)
        etat = etat_places(vehicules, places, image.shape[1], image.shape[0])
        nom = f"occupation_{int(time.time() * 1000)}.jpg"
        ecrire_image(paths.SORTIES / nom, annoter_places(image, etat, places, vehicules))
        return jsonify({**etat, "image": f"/sorties/{nom}"})

    @app.post("/api/manuel")
    def manuel():
        plaque = (request.form.get("plaque") or "").strip()
        if not plaque:
            return jsonify({"erreur": "Saisissez une plaque."}), 400
        evenement = evenement_manuel(plaque, **_contexte(request.form))
        return repondre(evenement, analyser(evenement))

    @app.post("/api/operateur")
    def operateur():
        choix = request.form.get("choix")
        if choix not in ("ACCES_ACCORDE", "ACCES_REFUSE"):
            return jsonify({"erreur": "Choix invalide."}), 400
        ok = history.decision_operateur(request.form.get("event_id", ""), choix)
        return jsonify({"ok": ok})

    # ------------------------------------------------------------------
    # Gestion des véhicules autorisés et de la liste d'alerte (opérateur)
    # ------------------------------------------------------------------
    def gerer(action, *args):
        """Exécute une action du référentiel ; les saisies refusées -> erreur 400."""
        try:
            return jsonify({"ok": True, **(action(*args) or {})})
        except referentiel.ErreurSaisie as e:
            return jsonify({"erreur": str(e)}), 400

    @app.get("/api/referentiel")
    def lister_referentiel():
        return jsonify(referentiel.lister())

    @app.post("/api/vehicules")
    def ajouter_vehicule():
        f = request.form
        return gerer(referentiel.ajouter_vehicule, f.get("plaque", ""), f.get("proprietaire", ""),
                     f.get("profil", ""), f.get("valide_jusqu_au", ""))

    @app.post("/api/vehicules/<plaque>/modifier")
    def modifier_vehicule(plaque):
        f = request.form
        return gerer(referentiel.modifier_vehicule, plaque, f.get("proprietaire", ""),
                     f.get("profil", ""), f.get("valide_jusqu_au", ""))

    @app.post("/api/vehicules/<plaque>/supprimer")
    def supprimer_vehicule(plaque):
        return gerer(referentiel.supprimer_vehicule, plaque)

    @app.post("/api/alerte")
    def ajouter_alerte():
        return gerer(referentiel.ajouter_alerte, request.form.get("plaque", ""),
                     request.form.get("motif", ""))

    @app.post("/api/alerte/<plaque>/supprimer")
    def supprimer_alerte(plaque):
        return gerer(referentiel.supprimer_alerte, plaque)

    @app.post("/api/referentiel/restaurer")
    def restaurer():
        return gerer(referentiel.restaurer_demo)

    @app.get("/api/historique")
    def historique():
        return jsonify(history.derniers(50))

    @app.get("/sorties/<path:nom>")
    def sorties(nom):
        return send_from_directory(paths.SORTIES, nom)

    return app
