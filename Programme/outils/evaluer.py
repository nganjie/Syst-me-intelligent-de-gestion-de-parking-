"""
Évaluation de la chaîne complète sur un jeu d'images de test (section « Résultats » du rapport).

Le dossier doit contenir les images et un fichier verite_terrain.csv :
    fichier;plaque_attendue;heure;decision_attendue
    vehicule_05_LT661HM.jpg;LT661HM;10;ACCES_ACCORDE
    ...
Lancer (depuis Programme) :
    python outils/evaluer.py data/test
Produit : <dossier>/resultats.csv et un résumé à l'écran
(taux de lecture exacte, taux de format valide, précision des décisions, temps moyen).
"""
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.expert.decision import analyser  # noqa: E402
from app.vision.pipeline import PipelineVision  # noqa: E402


def main(dossier: Path):
    with open(dossier / "verite_terrain.csv", encoding="utf-8-sig") as f:
        cas = list(csv.DictReader(f, delimiter=";"))
    pipeline = PipelineVision()
    lignes = []
    for c in cas:
        debut = time.time()
        evenement, _ = pipeline.analyser_fichier(dossier / c["fichier"], heure=int(c["heure"]))
        sortie = analyser(evenement)
        duree = time.time() - debut
        p, v = evenement["plate"], evenement["vehicle"]
        lignes.append({
            "fichier": c["fichier"], "plaque_attendue": c["plaque_attendue"],
            "plaque_lue": p["normalized"], "lecture_exacte": p["normalized"] == c["plaque_attendue"],
            "confiance_ocr": p["ocr_confidence"], "format_valide": p["format_valid"],
            "corrections": " ".join(p["corrections_applied"]),
            "vehicule_detecte": v["detected"],
            "decision_attendue": c["decision_attendue"], "decision": sortie["decision"],
            "decision_correcte": sortie["decision"] == c["decision_attendue"],
            # Erreur DANGEREUSE : accès accordé à tort, ou véhicule en alerte non signalé.
            # (Une validation opérateur à la place de la bonne décision est une erreur
            #  « sûre » : un humain vérifie.)
            "erreur_dangereuse": (sortie["decision"] == "ACCES_ACCORDE" != c["decision_attendue"])
                                 or (c["decision_attendue"] == "ALERTE" != sortie["decision"]),
            "certitude": sortie["certainty"],
            "regles": " ".join(r["id"] for r in sortie["fired_rules"]),
            "duree_s": round(duree, 2),
        })
        l = lignes[-1]
        print(f"{l['fichier']:32} attendu {l['plaque_attendue']:9} lu {l['plaque_lue']:9} "
              f"({l['confiance_ocr']:.2f}) -> {l['decision']:21} "
              f"{'OK' if l['decision_correcte'] else 'ERREUR'}  {l['duree_s']} s")

    with open(dossier / "resultats.csv", "w", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=list(lignes[0]), delimiter=";")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)

    n = len(lignes)
    taux = lambda cle: sum(l[cle] for l in lignes) / n * 100
    print(f"\n{n} images")
    print(f"Lecture exacte de la plaque : {taux('lecture_exacte'):.0f} %")
    print(f"Format valide               : {taux('format_valide'):.0f} %")
    print(f"Décision correcte           : {taux('decision_correcte'):.0f} %")
    print(f"Erreurs dangereuses         : {sum(l['erreur_dangereuse'] for l in lignes)}")
    print(f"Temps moyen par image       : {sum(l['duree_s'] for l in lignes) / n:.2f} s")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/test"))
