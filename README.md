# Parking intelligent : contrôle d'accès par vision et système expert

Projet IASE, ENSPD, GLO 5 Alternance, 2026-2027, **Groupe 10**.
Le dépôt reproduit l'arborescence de la clé USB : `Programme/`, `Rapport/` (rapport.docx et rapport.pdf), `LISEZ-MOI.txt` (à ajouter : `Video/`).

## Chaîne de traitement

```
image / vidéo ──► YOLOv8n (véhicule) ──► EasyOCR + règles (plaque) ──► JSON « contrat »
                                                                         │
saisie manuelle de la plaque (mode secours) ─────────────────────────────┤
                                                                         ▼
          interface Flask ◄── décision + certitude + trace ◄── système expert
                                                              (chaînage avant + CF MYCIN)
```

| Fichier | Rôle |
|---|---|
| `app/expert/engine.py` | Moteur d'inférence **écrit par nous** : base de faits, prémisses, chaînage avant, priorités, CF MYCIN, trace |
| `app/expert/rules.py` | Base de règles R0 à R13 (déclarative) |
| `app/expert/facts.py` | JSON de la vision → faits (listes autorisés/alerte, profils, horaires) |
| `app/expert/decision.py` | `analyser(evenement)` : faits → inférence → décision → explication |
| `app/vision/detector.py` | YOLOv8n : véhicule principal (car, truck, bus, motorcycle) |
| `app/vision/plate_reader.py` | EasyOCR, puis normalisation, corrections O↔0, I↔1, B↔8, S↔5, Z↔2 et regex |
| `app/vision/pipeline.py` | Image/vidéo → événement JSON + image annotée |
| `app/ui/window.py`, `templates/`, `static/` | Interface de supervision (Flask local, sans Internet) |
| `app/storage/history.py` | Historique CSV |
| `app/storage/referentiel.py` | Gestion par l'opérateur des véhicules autorisés et de la liste d'alerte (contrôles de saisie, écriture atomique, journal, restauration depuis `data/origine/`) |
| `app/vision/occupancy.py` | (Bonus) occupation des places : polygones de `config/places.json` + `cv2.pointPolygonTest` → fait `parking_plein` (R13) |
| `config/settings.json` | Seuils OCR, regex, gabarits de plaque, port |
| `data/*.json` | Véhicules autorisés, profils et horaires, liste d'alerte |

## Base de règles

| ID | SI | ALORS | CF |
|---|---|---|---|
| R1 | pas de véhicule ET pas de plaque | decision = AUCUNE_ACTION | 1.0 |
| R0 | saisie manuelle ET format valide | plaque_fiable = vrai | 1.0 |
| R2 | plaque lue ET format invalide | plaque_fiable = faux | 0.9 |
| R2b | véhicule détecté ET aucune plaque lue | plaque_fiable = faux | 1.0 |
| R3 | ocr ≥ 0.85 ET format valide | plaque_fiable = vrai | 0.95 |
| R4 | 0.50 ≤ ocr < 0.85 | plaque_incertaine = vrai | 0.8 |
| R5 | ocr < 0.50 | plaque_fiable = faux | 0.9 |
| R8 | plaque fiable ET non autorisée ET non en alerte | profil = VISITEUR | 0.85 |
| R12 | plaque fiable ET zone non autorisée | anomalie = ZONE_NON_AUTORISEE | 0.9 |
| R6 | plaque en liste d'alerte | decision = ALERTE | 1.0 |
| R13 | parking plein | decision = ACCES_REFUSE | 1.0 |
| R11 | fiable ET autorisée ET hors horaires | decision = ACCES_REFUSE | 0.85 |
| R12b | anomalie de zone | decision = ACCES_REFUSE | 0.9 |
| R8b | profil = VISITEUR | decision = VALIDATION_OPERATEUR | 0.85 |
| R9 | plaque incertaine | decision = VALIDATION_OPERATEUR | 0.8 |
| R10 | plaque non fiable | decision = VALIDATION_OPERATEUR | 0.9 |
| R15 | fiable ET autorisée ET autorisation expirée | decision = ACCES_REFUSE | 0.9 |
| R7 | fiable ET autorisée ET autorisation valide ET dans les horaires | decision = ACCES_ACCORDE | 0.95 |

* **CF signés** : un fait booléen « faux » est représenté par un CF négatif. Par exemple, `plaque_fiable` à −0.9 signifie « la plaque n'est pas fiable ». Deux conclusions sur le même fait se combinent avec la formule MYCIN complète. Une prémisse n'est satisfaite que si |CF| ≥ 0.2.
* **CF d'une conclusion** = min(CF des prémisses) × CF de la règle.
* **Résolution des conflits** : la règle de plus forte priorité s'exécute en premier. Les faits intermédiaires (priorité 100 et 95) passent avant les décisions (90 à 60).
* **Décision finale** : la plus prioritaire parmi celles déduites, dans l'ordre ALERTE > ACCES_REFUSE > VALIDATION_OPERATEUR > ACCES_ACCORDE.

## Tester (développement, Python 3.11)

```bash
cd Programme
pip install -r requirements.txt
python outils/telecharger_modeles.py         # une fois : yolov8n.pt + EasyOCR dans models/
python -m pytest tests -v                    # 37 tests : moteur, CF, décisions, plaques, gestion des plaques
python -m app.expert.engine                  # 4 scénarios avec leur trace d'inférence
python -m app.expert.rules                   # affiche la base de règles
python -m app.vision.plate_reader "lt 12O ab"                    # post-traitement seul
python -m app.vision.pipeline data/demo/vehicule_01_CE594FL.jpg  # vision + décision (photo réelle)
python app/main.py                           # interface : http://127.0.0.1:5000
python outils/verifier_installation.py       # contrôle complet hors ligne
python outils/evaluer.py data/demo           # taux de lecture et précision des décisions (verite_terrain.csv)
```

## Lancer sous Linux avec Docker

Pour un PC Ubuntu (ou tout Linux) avec Docker et Docker Compose, depuis la racine du dépôt :

```bash
docker compose up --build
```

La première construction télécharge torch (version processeur), les bibliothèques et les modèles : 10 à 20 minutes. Ouvrir ensuite http://localhost:5000 (le message « Vision prête » apparaît en haut à droite après quelques secondes). `Ctrl+C` arrête l'application ; `docker compose up` la relance sans reconstruire.

* L'historique et les images annotées sont conservés dans le volume Docker `parking-sorties`.
* Les plaques ajoutées depuis l'onglet de gestion sont perdues si l'image est reconstruite (bouton « Restaurer les données de démonstration » pour repartir de zéro).
* Si le téléchargement de torch échoue : `TORCH_INDEX=https://pypi.org/simple docker compose up --build` (image plus lourde, version CUDA).
* L'application n'est accessible que depuis le PC qui la lance (`127.0.0.1:5000`), car elle n'a pas d'authentification.

Sous Windows, `LANCER.bat` et `VERIFIER.bat` utilisent le Python portable de `Programme\python` s'il existe ; sinon, le Python installé sur le PC (`python` ou `py -3`) s'il a les bibliothèques de `requirements.txt` (mode développement). La clé destinée au professeur doit contenir le Python portable.

## Préparer la clé USB (Windows)

1. Sur un PC Windows x64 **avec Internet**, double-cliquer sur `Programme\outils\preparer_cle.bat`. Il installe Python 3.11.9 embeddable dans `Programme\python\`, puis les bibliothèques de `requirements.txt` (torch CPU), les DLL Visual C++ et les modèles, et termine par la vérification.
2. Copier `Programme\` et `LISEZ-MOI.txt` sur la clé.
3. Tester `LANCER.bat` sur **un autre PC, sans Python et Wi-Fi coupé**.

`python/`, les modèles et `sorties/` ne sont pas versionnés (fichiers trop gros, ou générés).

## À faire par l'équipe

* Compléter les photos réelles de `data/demo/` (6 véhicules camerounais) par **nos vidéos** et d'autres photos ; mettre à jour `data/demo/verite_terrain.csv`. Les images synthétiques des premiers tests sont dans `data/synthetique/`.
* Ajuster `regex_plaque` et `gabarits_plaque` dans `config/settings.json` si nos plaques ont un autre format.
* (Bonus) Redessiner les polygones de `config/places.json` pour l'image de notre caméra de parking. Le bouton « Occupation des places » de l'interface coche alors automatiquement « Parking complet ».

## Guides individuels (préparation de l'oral et de la vidéo)

`Guides_membres/` contient un guide Word et PDF par membre : sa partie expliquée avec les photos de démonstration, la chaîne complète, le plan commun de la vidéo, le script minuté de ses séquences et les questions probables de l'oral. Ces guides sont internes au groupe : ils ne vont pas sur la clé USB.
