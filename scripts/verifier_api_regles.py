"""
Vérifie que l'API des règles D&D 5e (SRD) répond (phase 0 du plan).

Source : https://www.dnd5eapi.co (gratuite, sans clé, contenu sous licence SRD 5.1).
Ce sera le « vrai outil » du créateur : chercher un monstre et ses statistiques
au lieu de les inventer.

Lancer (depuis la racine du dépôt) :  python scripts/verifier_api_regles.py
"""

import requests

BASE = "https://www.dnd5eapi.co/api/2014"


def chercher_monstre(index):
    """Renvoie les statistiques utiles d'un monstre (index = nom en minuscules avec tirets, ex. 'wolf')."""
    r = requests.get(f"{BASE}/monsters/{index}", timeout=10)
    r.raise_for_status()
    m = r.json()
    return {"nom": m["name"], "type": m["type"], "taille": m["size"],
            "facteur_de_puissance": m["challenge_rating"], "xp": m["xp"],
            "points_de_vie": m["hit_points"], "classe_armure": m["armor_class"][0]["value"]}


def monstres_par_puissance(fp):
    """Liste les monstres d'un facteur de puissance (FP) donné, ex. 0.25, 1, 5."""
    r = requests.get(f"{BASE}/monsters", params={"challenge_rating": fp}, timeout=10)
    r.raise_for_status()
    return [m["name"] for m in r.json()["results"]]


if __name__ == "__main__":
    print("Un monstre :", chercher_monstre("wolf"))
    liste = monstres_par_puissance(0.25)
    print(f"{len(liste)} monstres de FP 1/4, par exemple : {', '.join(liste[:5])}")
    print("OK : l'API des règles répond.")
