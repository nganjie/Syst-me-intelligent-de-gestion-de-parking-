"""Tests du post-traitement des plaques (sans modèle OCR)."""
from app.vision.plate_reader import post_traiter, normaliser


def test_normalisation():
    assert normaliser(" lt-123.ab ") == "LT123AB"


def test_plaque_correcte_sans_correction():
    p = post_traiter("LT 123 AB", 0.9)
    assert p["normalized"] == "LT123AB" and p["format_valid"]
    assert p["corrections_applied"] == []
    assert p["display"] == "LT 123 AB"


def test_correction_lettre_en_chiffre():
    p = post_traiter("LT 12O AB", 0.78)
    assert p["normalized"] == "LT120AB"
    assert p["corrections_applied"] == ["O->0 position 5"]


def test_correction_chiffre_en_lettre():
    p = post_traiter("1T 123 A8", 0.8)                 # 1->I et 8->B
    assert p["normalized"] == "IT123AB"
    assert len(p["corrections_applied"]) == 2


def test_plaque_quatre_chiffres():
    assert post_traiter("LT 4521 CD", 0.9)["normalized"] == "LT4521CD"


def test_caracteres_parasites_ignores():
    p = post_traiter("CMR LT 123 AB", 0.9)
    assert p["normalized"] == "LT123AB" and p["format_valid"]


def test_format_invalide():
    p = post_traiter("HELLO", 0.9)
    assert not p["format_valid"]


# ------------------------------------------------------------- Bonus : occupation
def test_occupation_des_places():
    from app.vision.occupancy import etat_places
    places = [{"id": "P1", "zone": "A", "polygone": [[0, 0], [0.5, 0], [0.5, 1], [0, 1]]},
              {"id": "P2", "zone": "A", "polygone": [[0.5, 0], [1, 0], [1, 1], [0.5, 1]]}]
    voiture_gauche = {"bbox": [10, 10, 90, 90]}            # centre (50, 50) dans P1
    voiture_droite = {"bbox": [110, 10, 190, 90]}          # centre (150, 50) dans P2
    e = etat_places([voiture_gauche], places, 200, 100)
    assert [p["occupee"] for p in e["places"]] == [True, False] and not e["plein"]
    e = etat_places([voiture_gauche, voiture_droite], places, 200, 100)
    assert e["plein"] and e["nb_libres"] == 0
