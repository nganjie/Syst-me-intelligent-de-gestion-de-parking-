"""
Moteur d'inférence du système expert (écrit par le groupe 10, sans bibliothèque externe).

Principes
---------
* Base de faits : chaque fait est identifié par un NOM et une VALEUR, et porte un
  facteur de certitude (CF) compris entre -1 et +1.
    - fait booléen  : valeur True ; CF > 0  => « vrai », CF < 0 => « faux »
      (ex. plaque_fiable = True avec CF -0.9 signifie « la plaque n'est PAS fiable »)
    - fait symbolique : ex. decision = "ALERTE" (CF 1.0)
    - fait numérique  : ex. ocr_confidence = 0.78 (CF 1.0, c'est une mesure)
* Règle : SI prémisses ALORS conclusion, avec un CF propre à la règle et une priorité.
* Chaînage avant : tant qu'au moins une règle est applicable, on choisit celle de
  plus forte priorité (résolution des conflits), on la déclenche, et on recommence.
  Chaque règle ne se déclenche qu'une seule fois par événement. On s'arrête à
  saturation (plus aucune règle applicable).
* Facteurs de certitude (modèle MYCIN) :
    - CF(conclusion) = min(CF des prémisses) x CF(règle)
    - combinaison de deux CF pour un même fait :
        cf1, cf2 >= 0 : cf1 + cf2 (1 - cf1)
        cf1, cf2 <  0 : cf1 + cf2 (1 + cf1)
        signes opposés : (cf1 + cf2) / (1 - min(|cf1|, |cf2|))
* Trace : chaque déclenchement est mémorisé (règle, prémisses et leurs CF, fait
  produit, CF calculé, CF après combinaison). Elle sert à l'explication.

Test isolé :  python -m app.expert.engine   (depuis le dossier Programme)
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

# Seuil MYCIN : une prémisse n'est considérée comme vraie que si |CF| >= 0.2
SEUIL_CF = 0.2


# ---------------------------------------------------------------------------
# Combinaison des facteurs de certitude
# ---------------------------------------------------------------------------
def combiner_cf(cf1: float, cf2: float) -> float:
    """Combine deux CF qui concluent sur le même fait (formule MYCIN complète)."""
    if cf1 >= 0 and cf2 >= 0:
        resultat = cf1 + cf2 * (1 - cf1)
    elif cf1 < 0 and cf2 < 0:
        resultat = cf1 + cf2 * (1 + cf1)
    else:
        denominateur = 1 - min(abs(cf1), abs(cf2))
        # cas limite : +1 et -1 (contradiction totale) -> on considère l'ignorance
        resultat = 0.0 if denominateur == 0 else (cf1 + cf2) / denominateur
    return round(max(-1.0, min(1.0, resultat)), 4)


# ---------------------------------------------------------------------------
# Base de faits
# ---------------------------------------------------------------------------
class BaseDeFaits:
    """Stocke les faits sous la forme  {nom: {valeur: cf}}."""

    def __init__(self):
        self.faits: dict[str, dict[Any, float]] = {}

    def ajouter(self, nom: str, valeur: Any, cf: float) -> float:
        """Ajoute un fait. S'il existe déjà, les CF sont combinés. Renvoie le CF final."""
        valeurs = self.faits.setdefault(nom, {})
        if valeur in valeurs:
            valeurs[valeur] = combiner_cf(valeurs[valeur], cf)
        else:
            valeurs[valeur] = round(cf, 4)
        return valeurs[valeur]

    def cf(self, nom: str, valeur: Any = True) -> Optional[float]:
        """CF du fait (nom, valeur), ou None s'il est inconnu."""
        return self.faits.get(nom, {}).get(valeur)

    def valeurs(self, nom: str) -> dict[Any, float]:
        """Toutes les valeurs connues d'un fait avec leur CF."""
        return dict(self.faits.get(nom, {}))

    def en_liste(self) -> list[dict]:
        """Version lisible (pour l'interface et le JSON de sortie)."""
        lignes = []
        for nom, valeurs in self.faits.items():
            for valeur, cf in valeurs.items():
                lignes.append({"fait": nom, "valeur": valeur, "cf": cf})
        return lignes


# ---------------------------------------------------------------------------
# Prémisses (conditions des règles)
# ---------------------------------------------------------------------------
@dataclass
class Premisse:
    """Condition élémentaire. `evaluer` renvoie un CF >= SEUIL_CF si elle est
    satisfaite, ou None sinon."""
    libelle: str
    evaluer: Callable[[BaseDeFaits], Optional[float]]


def est_vrai(nom: str) -> Premisse:
    """Le fait booléen `nom` est vrai (CF >= 0.2)."""
    def evaluer(base):
        cf = base.cf(nom, True)
        return cf if cf is not None and cf >= SEUIL_CF else None
    return Premisse(f"{nom} = vrai", evaluer)


def est_faux(nom: str) -> Premisse:
    """Le fait booléen `nom` est faux (CF <= -0.2). Le CF renvoyé est positif :
    c'est la certitude que le fait est faux."""
    def evaluer(base):
        cf = base.cf(nom, True)
        return -cf if cf is not None and cf <= -SEUIL_CF else None
    return Premisse(f"{nom} = faux", evaluer)


def egal(nom: str, valeur: Any) -> Premisse:
    """Le fait symbolique `nom` a la valeur `valeur`."""
    def evaluer(base):
        cf = base.cf(nom, valeur)
        return cf if cf is not None and cf >= SEUIL_CF else None
    return Premisse(f"{nom} = {valeur}", evaluer)


def teste(nom: str, condition: Callable[[Any], bool], libelle: str) -> Premisse:
    """Test sur la valeur d'un fait numérique (ex. ocr_confidence >= 0.85)."""
    def evaluer(base):
        for valeur, cf in base.valeurs(nom).items():
            if cf >= SEUIL_CF and condition(valeur):
                return cf
        return None
    return Premisse(f"{nom} {libelle}", evaluer)


# ---------------------------------------------------------------------------
# Règles
# ---------------------------------------------------------------------------
@dataclass
class Regle:
    id: str
    description: str
    premisses: list            # liste de Premisse (toutes doivent être vraies : ET)
    conclusion: tuple          # (nom_du_fait, valeur) ; valeur False => CF négatif
    cf_regle: float
    priorite: int = 50

    def evaluer_premisses(self, base: BaseDeFaits) -> Optional[list]:
        """Renvoie la liste [(libellé, cf), ...] si toutes les prémisses sont
        satisfaites, sinon None."""
        resultats = []
        for p in self.premisses:
            cf = p.evaluer(base)
            if cf is None:
                return None
            resultats.append((p.libelle, cf))
        return resultats


@dataclass
class Declenchement:
    """Une ligne de la trace d'inférence."""
    cycle: int
    regle: Regle
    premisses: list            # [(libellé, cf)]
    fait: str
    valeur: Any
    cf_calcule: float          # min(prémisses) x cf_regle (signé)
    cf_resultant: float        # CF du fait après combinaison avec l'existant

    def en_dict(self) -> dict:
        valeur = self.valeur
        if valeur is True:
            valeur = "vrai" if self.cf_calcule >= 0 else "faux"
        return {
            "cycle": self.cycle,
            "id": self.regle.id,
            "description": self.regle.description,
            "cf": self.regle.cf_regle,
            "premisses": [{"condition": l, "cf": c} for l, c in self.premisses],
            "conclusion": f"{self.fait} = {valeur}",
            "cf_calcule": self.cf_calcule,
            "cf_resultant": self.cf_resultant,
        }


# ---------------------------------------------------------------------------
# Moteur : chaînage avant
# ---------------------------------------------------------------------------
class MoteurInference:
    def __init__(self, regles: list[Regle]):
        self.regles = regles

    def executer(self, base: BaseDeFaits) -> list[Declenchement]:
        """Chaînage avant jusqu'à saturation. Modifie `base` et renvoie la trace."""
        deja_declenchees: set[str] = set()
        trace: list[Declenchement] = []
        cycle = 0

        while True:
            cycle += 1
            # 1. Filtrage : ensemble des règles applicables (l'« agenda »)
            agenda = []
            for regle in self.regles:
                if regle.id in deja_declenchees:
                    continue
                premisses = regle.evaluer_premisses(base)
                if premisses is not None:
                    agenda.append((regle, premisses))

            # 2. Saturation : plus rien à déduire
            if not agenda:
                break

            # 3. Résolution des conflits : priorité la plus haute
            #    (à priorité égale, l'ordre d'écriture dans la base de règles)
            regle, premisses = max(agenda, key=lambda x: x[0].priorite)

            # 4. Déclenchement : calcul du CF de la conclusion
            cf_min = min(cf for _, cf in premisses)
            cf_calcule = round(cf_min * regle.cf_regle, 4)
            nom, valeur = regle.conclusion
            if valeur is False:            # conclusion « fait = faux » => CF négatif
                valeur, cf_calcule = True, -cf_calcule
            cf_resultant = base.ajouter(nom, valeur, cf_calcule)

            deja_declenchees.add(regle.id)
            trace.append(Declenchement(cycle, regle, premisses, nom, valeur,
                                       cf_calcule, cf_resultant))
        return trace


# ---------------------------------------------------------------------------
# Démonstration isolée du moteur (sans la vision)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    from app.expert.decision import analyser
    from app.expert.facts import evenement_manuel

    scenarios = [
        ("Personnel dans les horaires", "LT661HM", 10),
        ("Personnel hors horaires", "LT661HM", 22),
        ("Plaque inconnue (visiteur)", "ES796AF", 10),
        ("Plaque en liste d'alerte", "OU835AH", 10),
    ]
    for titre, plaque, heure in scenarios:
        sortie = analyser(evenement_manuel(plaque, heure=heure))
        print("=" * 70)
        print(f"{titre} : {plaque} à {heure}h -> {sortie['decision']} "
              f"(certitude {sortie['certainty']})")
        for d in sortie["trace"]:
            prem = " ET ".join(f"{p['condition']} ({p['cf']})" for p in d["premisses"])
            print(f"  [{d['id']}] SI {prem}  ALORS {d['conclusion']} "
                  f"(CF calculé {d['cf_calcule']}, résultant {d['cf_resultant']})")
        print("  Explication :", sortie["explanation"])
