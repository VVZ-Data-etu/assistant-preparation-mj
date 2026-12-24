"""
Mesure de l'analyste des joueurs contre les projets de joueurs prévus dans _solution.md.

Lit donnees/campagnes/<campagne>/_mesure_joueurs.json, JAMAIS donné aux agents. Une prédiction
correspond à un projet attendu si elle concerne ce joueur (ou le groupe) et si un groupe de mots-clés
apparaît dans son titre, son résumé, sa cible ou ses extraits. Une même prédiction peut couvrir
plusieurs projets (« Tobiah retourne à la tour puis va voir Aubin »).

Limite assumée : un comportement humain ne se vérifie qu'en jouant. Une prédiction hors liste n'est
donc PAS comptée comme une erreur, elle est affichée « à relire ».
"""

import json

from evaluation.mesure_zones import _groupes_trouves
from outils.campagne import dossier_campagne, normaliser


def mesurer_predictions(campagne, predictions):
    fichier = dossier_campagne(campagne) / "_mesure_joueurs.json"
    attendues = json.loads(fichier.read_text(encoding="utf-8"))["attendues"]
    trouvees, hors_liste = set(), []
    for prediction in predictions:
        texte = normaliser(" ".join([prediction["titre"], prediction["resume"], prediction["cible"],
                                     *(s["extrait"] for s in prediction["sources"])]))
        ids = {a["id"] for a in attendues
               if (a["joueur"] in prediction["joueurs"] or "groupe" in prediction["joueurs"])
               and _groupes_trouves(texte, a["mots"])}
        trouvees |= ids
        if not ids:
            hors_liste.append(prediction["titre"])
    return {"campagne": campagne, "trouvees": len(trouvees), "total": len(attendues),
            "manquees": [f"{a['joueur']} : {a['titre']}" for a in attendues if a["id"] not in trouvees],
            "a_relire": hors_liste}
