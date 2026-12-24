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


def analyste_monde_consigne():
    from agents.agent_econome import CONSIGNE_FIN
    return CONSIGNE_FIN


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

    def test_citation_fiche_json(self):
        """Le modèle voit une fiche sous la forme « cle : valeur » : un extrait copié ainsi est accepté."""
        self.assertTrue(citation_trouvee("brumeval", "joueurs/brannoc_fiche.json",
                                         "objectif : retrouver la trace de son frère disparu"))

    def test_citation_trop_courte_refusee(self):
        self.assertFalse(citation_trouvee("brumeval", "journal/seance_03.md", "e"))
        self.assertFalse(citation_trouvee("brumeval", "journal/seance_03.md", "le ... de"))
        self.assertFalse(citation_trouvee("brumeval", "journal/seance_03.md", "dans le"))
        self.assertTrue(citation_trouvee("brumeval", "mj/intrigues/lanterne_grise.md", "3. ???"))

    def test_noms_sans_fiche(self):
        noms = detecter_noms_sans_fiche("brumeval")["candidats"]
        for attendu in ["Maëlle", "Tomas", "Garet", "Brunesève"]:
            self.assertTrue(any(n.startswith(attendu + " ") for n in noms), attendu)
        self.assertNotIn("Isolde", " ".join(noms))  # elle a une fiche

    def test_citation(self):
        self.assertTrue(citation_trouvee("brumeval", "journal/seance_03.md", "« le baron est mort l'hiver dernier »"))
        self.assertTrue(citation_trouvee("brumeval", "journal/seance_03.md", "La vieille Maëlle ... une carte des collines"))
        self.assertFalse(citation_trouvee("brumeval", "journal/seance_01.md", "un dragon"))
        self.assertFalse(citation_trouvee("brumeval", "_solution.md", "Zones"))


class TestAnalyste(unittest.TestCase):
    def test_scenario_complet(self):
        faux = FauxModele()
        with mock.patch("agents.agent_econome.chat", faux):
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

    def test_contexte_trop_gros_force_la_fin(self):
        """Si le contexte dépasse le plafond, l'appel part sans outils et l'agent conclut."""
        faux = FauxModele()
        outils_recus = []
        def espion(messages, tools=None, **kw):
            outils_recus.append(tools)
            return faux(messages, tools, **kw)
        agent = analyste_monde.creer_agent("brumeval")
        agent.max_tokens_contexte = 10      # plafond minuscule : dès le 1er appel
        with mock.patch("agents.agent_econome.chat", espion):
            reponse = agent.run("test")
        # 1er appel sans outils ; le faux modèle tente quand même un outil (réponse vide) :
        # une seule nouvelle demande, toujours sans outils, qui rend le JSON
        self.assertEqual(outils_recus, [None, None])
        self.assertTrue(faux.vus[-1]["content"].endswith(analyste_monde_consigne()))
        self.assertIn('"zones"', reponse)

    def test_reponse_coupee(self):
        """Réponse coupée en plein milieu : les zones complètes sont gardées, sans nouvel appel."""
        texte = json.dumps(REPONSE_FINALE, ensure_ascii=False)
        coupe = texte[:texte.index('"Le dragon"') + 5]
        with mock.patch("agents.agent_econome.chat", lambda *a, **k: SimpleNamespace(content=coupe, tool_calls=None)), \
             mock.patch("agents.analyste_monde.chat_avec_reessai", side_effect=AssertionError("pas d'appel de réparation")):
            resultat = analyste_monde.analyser("brumeval")
        self.assertTrue(resultat["reponse_coupee"])
        self.assertEqual([z["titre"] for z in resultat["zones"]], ["La vieille Maëlle", "Le baron : vivant ou mort ?"])

    def test_outil_invente_reessaye(self):
        """Erreur 400 de Groq pour un outil inventé : l'appel est refait au lieu d'arrêter l'analyse."""
        from common.llm import ErreurLLM
        reponses = [ErreurLLM("tool call validation failed: attempted to call tool 'lire_docker'", code="400"),
                    SimpleNamespace(content=json.dumps(REPONSE_FINALE, ensure_ascii=False), tool_calls=None)]
        def modele(*a, **k):
            r = reponses.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch("agents.agent_econome.chat", modele):
            self.assertEqual(len(analyste_monde.analyser("brumeval")["zones"]), 3)

    def test_zones_mal_formees_rejetees_sans_planter(self):
        bonne = {"fichier": "journal/seance_03.md", "extrait": "le baron est mort l'hiver dernier"}
        cas = [
            {"type": ["pnj_fantome"], "titre": "t", "resume": "r", "priorite": "haute", "sources": [bonne]},
            {"type": "pnj_fantome", "titre": "t", "resume": "r", "priorite": "haute",
             "sources": [{"fichier": 3, "extrait": 4}]},
            {"type": "contradiction", "titre": "t", "resume": "r", "priorite": "haute", "sources": [bonne, dict(bonne)]},
            {"type": "pnj_fantome", "titre": "t", "resume": "r", "priorite": "haute", "sources": "pas une liste"},
        ]
        for zone in cas:
            self.assertTrue(analyste_monde.verifier_zone("brumeval", zone), zone)
        ok = {"type": "pnj_fantome", "titre": "t", "resume": "r", "priorite": "Haute", "sources": [bonne]}
        self.assertEqual(analyste_monde.verifier_zone("brumeval", ok), [])
        self.assertEqual(ok["priorite"], "haute")

    def test_erreur_413_devient_erreur_llm(self):
        import openai
        from common.llm import ErreurLLM
        # erreur 413 telle que la lève le SDK openai (construite sans réseau)
        erreur = openai.APIStatusError.__new__(openai.APIStatusError)
        Exception.__init__(erreur, "Request too large")
        erreur.status_code, erreur.message = 413, "Request too large"
        def modele(*a, **k):
            raise erreur
        with mock.patch("agents.agent_econome.chat", modele):
            with self.assertRaises(ErreurLLM) as contexte:
                analyste_monde.analyser("brumeval")
        self.assertEqual(contexte.exception.code, "413")

    def test_sans_json_echoue(self):
        """Pas de JSON (ex. appel d'outil écrit en texte) : une nouvelle demande, puis une erreur claire."""
        appels = []
        def modele(messages, tools=None, **kw):
            appels.append(tools)
            return SimpleNamespace(content="<tool_call><function=chercher>", tool_calls=None)
        with mock.patch("agents.agent_econome.chat", modele):
            with self.assertRaises(analyste_monde.ErreurAnalyse):
                analyste_monde.analyser("les_saules")
        self.assertEqual(len(appels), 2)

    def test_json_casse_repare(self):
        reponses = ['{"zones": [oups', '{"zones": []}']
        with mock.patch("agents.agent_econome.chat", lambda *a, **k: SimpleNamespace(content=reponses.pop(0), tool_calls=None)):
            self.assertEqual(analyste_monde.analyser("les_saules")["zones"], [])

    def test_erreur_503_partout_devient_erreur_llm(self):
        """Un 503 pendant la 2e demande de fin ou la réparation du JSON ne sort pas tel quel."""
        import openai
        from common.llm import ErreurLLM
        erreur = openai.APIStatusError.__new__(openai.APIStatusError)
        Exception.__init__(erreur, "Service Unavailable")
        erreur.status_code, erreur.message = 503, "Service Unavailable"
        for premiere in ["<tool_call>", '{"zones": [oups']:   # 2e demande de fin, puis réparation
            reponses = [SimpleNamespace(content=premiere, tool_calls=None), erreur]
            def modele(*a, **k):
                r = reponses.pop(0)
                if isinstance(r, Exception):
                    raise r
                return r
            with mock.patch("agents.agent_econome.chat", modele):
                with self.assertRaises(ErreurLLM) as contexte:
                    analyste_monde.analyser("les_saules")
            self.assertEqual(contexte.exception.code, "503")

    def test_lecture_coupee_signalee(self):
        faux = FauxModele()
        with mock.patch("outils.campagne.TAILLE_MAX", 300), mock.patch("agents.agent_econome.chat", faux):
            resultat = analyste_monde.analyser("brumeval")
        self.assertIn("dossier mj", resultat["lectures_coupees"])

    def test_priorite_invalide_mise_a_moyenne(self):
        zone = {"type": "pnj_fantome", "titre": "t", "resume": "r", "priorite": "urgente",
                "sources": [{"fichier": "journal/seance_03.md", "extrait": "le baron est mort l'hiver dernier"}]}
        self.assertEqual(analyste_monde.verifier_zone("brumeval", zone), [])
        self.assertEqual(zone["priorite"], "moyenne")

if __name__ == "__main__":
    unittest.main()
