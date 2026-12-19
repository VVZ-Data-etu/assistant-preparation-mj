"""
Tests sans LLM ni Internet : on remplace le modèle par un faux qui joue un scénario fixe.
Vérifie les outils (accès refusé à _solution.md et aux notes des joueurs), le contrôle des
citations en code, et la mesure.

Lancer :  python -m unittest discover tests
"""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents import analyste_monde
from evaluation.mesure_zones import mesurer
from outils.campagne import autorise, citation_trouvee, detecter_noms_sans_fiche, outils_analyste_monde


def appel(nom, arguments, numero):
    return SimpleNamespace(id=f"appel{numero}", function=SimpleNamespace(name=nom, arguments=json.dumps(arguments)))


REPONSE_FINALE = {"zones": [
    {"type": "pnj_fantome", "titre": "La vieille Maëlle", "resume": "Citée, sans fiche.",
     "sources": [{"fichier": "journal/seance_03.md", "extrait": "La vieille Maëlle, au marché"}],
     "enjeu": "x", "priorite": "haute", "contraintes": [], "question_mj": None},
    {"type": "contradiction", "titre": "Le baron : vivant ou mort ?", "resume": "Notes contre journal.",
     "sources": [{"fichier": "mj/pnj/baron_ostrel.md", "extrait": "Toujours vivant, au manoir, alité."},
                 {"fichier": "journal/seance_03.md", "extrait": "le baron est mort l'hiver dernier"}],
     "enjeu": "x", "priorite": "haute", "contraintes": [], "question_mj": "Pell ment-il ?"},
    {"type": "piste_ouverte", "titre": "Le dragon", "resume": "Inventé.",
     "sources": [{"fichier": "journal/seance_01.md", "extrait": "un dragon survole le village"}],
     "enjeu": "x", "priorite": "basse", "contraintes": [], "question_mj": None},
    {"type": "ambiance", "titre": "Type inventé", "resume": "x",
     "sources": [{"fichier": "mj/monde.md", "extrait": "Brume"}], "enjeu": "x", "priorite": "basse"},
    {"type": "pnj_fantome", "titre": "Hugues", "resume": "Suspect.",
     "sources": [{"fichier": "mj/pnj/meunier_hugues.md", "extrait": "Gros bonhomme jovial"}],
     "enjeu": "x", "priorite": "basse", "contraintes": [], "question_mj": None},
]}


class FauxModele:
    """Tour 1 : lit tout et appelle noms_sans_fiche. Tour 2 : rend le JSON (entouré de ```json)."""
    def __init__(self):
        self.tour = 0
        self.vus = []

    def __call__(self, messages, tools=None, agent="?", temperature=0.3):
        self.tour += 1
        self.vus.append(messages[-1])
        if self.tour == 1:
            appels = [appel("lire_dossier", {"dossier": d}, i) for i, d in enumerate(["mj", "journal", "fiches_joueurs"])]
            appels.append(appel("noms_sans_fiche", {}, 9))
            return SimpleNamespace(content="", tool_calls=appels)
        return SimpleNamespace(content="```json\n" + json.dumps(REPONSE_FINALE, ensure_ascii=False) + "\n```", tool_calls=None)


class TestOutils(unittest.TestCase):
    def test_acces_refuse(self):
        self.assertFalse(autorise("_solution.md"))
        self.assertFalse(autorise("_mesure.json"))
        self.assertFalse(autorise("joueurs/brannoc_notes.md"))
        self.assertFalse(autorise("../hautecrete/mj/monde.md"))
        self.assertTrue(autorise("joueurs/brannoc_fiche.json"))
        lire = {s["function"]["name"]: f for f, s in outils_analyste_monde("brumeval")}["lire_fichier"]
        self.assertIn("erreur", lire("_solution.md"))
        self.assertIn("erreur", lire("joueurs/liss_notes.md"))

    def test_argument_oublie(self):
        outils = dict((s["function"]["name"], (f, s)) for f, s in outils_analyste_monde("brumeval"))
        for nom in ["chercher", "lire_fichier", "lire_dossier"]:
            fonction, schema = outils[nom]
            self.assertEqual(schema["function"]["parameters"]["required"], [])  # Groq ne refuse pas l'appel
            self.assertIn("erreur", fonction())                                  # le modèle reçoit l'erreur

    def test_noms_sans_fiche(self):
        noms = [c["nom"] for c in detecter_noms_sans_fiche("brumeval")["candidats"]]
        for attendu in ["Maëlle", "Tomas", "Garet", "Brunesève"]:
            self.assertIn(attendu, noms)
        self.assertNotIn("Isolde", " ".join(noms))  # elle a une fiche

    def test_citation(self):
        self.assertTrue(citation_trouvee("brumeval", "journal/seance_03.md", "« le baron est mort l'hiver dernier »"))
        self.assertTrue(citation_trouvee("brumeval", "journal/seance_03.md", "La vieille Maëlle ... une carte des collines"))
        self.assertFalse(citation_trouvee("brumeval", "journal/seance_01.md", "un dragon"))
        self.assertFalse(citation_trouvee("brumeval", "_solution.md", "Zones"))


class TestAnalyste(unittest.TestCase):
    def test_scenario_complet(self):
        faux = FauxModele()
        with mock.patch("common.agent.chat", faux):
            resultat = analyste_monde.analyser("brumeval")
        titres = [z["titre"] for z in resultat["zones"]]
        self.assertEqual(titres, ["La vieille Maëlle", "Le baron : vivant ou mort ?", "Hugues"])
        rejetees = {r["zone"]["titre"] for r in resultat["rejetees"]}
        self.assertEqual(rejetees, {"Le dragon", "Type inventé"})
        # aucun outil n'a renvoyé le contenu de _solution.md
        self.assertNotIn("Fausses pistes", json.dumps(faux.vus, ensure_ascii=False))

        mesure = mesurer("brumeval", resultat["zones"])
        self.assertEqual(mesure["trouvees"], 2)
        self.assertEqual(mesure["fausses_pistes_signalees"], 1)
        self.assertIn("#5 La forêt de Brunesève", mesure["manquees"])

    def test_json_illisible_repare(self):
        with mock.patch("common.agent.chat", lambda *a, **k: SimpleNamespace(content="pas du json", tool_calls=None)), \
             mock.patch("agents.analyste_monde.chat", lambda *a, **k: SimpleNamespace(content='{"zones": []}', tool_calls=None)):
            self.assertEqual(analyste_monde.analyser("les_saules")["zones"], [])


if __name__ == "__main__":
    unittest.main()
