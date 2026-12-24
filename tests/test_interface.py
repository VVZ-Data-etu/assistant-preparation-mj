"""
Tests de l'interface avec les agents simulés : sans navigateur, sans LLM, sans Internet.
AppTest (fourni par Streamlit) exécute app.py et clique sur ses boutons.

Lancer :  python -m unittest discover tests
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from interface import simulation
from interface.panneau import court, phrase, relire, totaux_par_agent
from orchestrateur import etat as module_etat
from outils import espace_mj
from tests import test_preparation


class TestParcoursDuMJ(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        for patch in (mock.patch.object(simulation, "PAUSE", 0), mock.patch.dict(simulation._sauvegardes, clear=True),
                      mock.patch.object(espace_mj, "ESPACE", Path(dossier.name))):
            patch.start()
            self.addCleanup(patch.stop)
        self.page = AppTest.from_file(str(RACINE / "app.py"), default_timeout=20).run()
        self.page.toggle[0].set_value(True).run()

    def cliquer(self, libelle):
        next(b for b in self.page.button if b.label == libelle).click().run()
        self.assertFalse(self.page.exception)

    def aller_a_la_validation(self):
        self.page.chat_input[0].set_value("Les joueurs vont dans la forêt").run()
        self.page.radio[0].set_value("Les moutons disparus")
        self.cliquer("Répondre")
        self.page.checkbox[0].check()
        self.cliquer("Continuer avec ma sélection")

    @property
    def etat(self):
        return self.page.session_state["etat"]

    def test_question_choix_puis_validation(self):
        self.aller_a_la_validation()
        self.assertEqual([e["reponse"] for e in self.etat.echanges], ["Les moutons disparus", ""])
        self.assertEqual(self.etat.choix_mj, ["Z1"])
        self.assertEqual(self.etat.attente["type"], "validation")
        self.cliquer("Valider")
        self.assertEqual(self.etat.statut, "termine")
        self.assertEqual(self.etat.propositions[0]["statut"], "validee")

    def test_option_et_explication_partent_ensemble(self):
        self.page.chat_input[0].set_value("Les joueurs vont dans la forêt").run()
        self.page.radio[0].set_value("Le manoir du baron")
        self.page.text_input[0].set_value("Liss veut y entrer de nuit")
        self.page.text_input[1].set_value("Non")
        self.cliquer("Répondre")
        self.assertEqual([e["reponse"] for e in self.etat.echanges],
                         ["Le manoir du baron : Liss veut y entrer de nuit", "Non"])

    def test_modifier_transmet_le_texte_du_mj(self):
        self.aller_a_la_validation()
        self.page.text_area[0].set_value("# Ma version").run()
        self.cliquer("Valider ma version")
        self.assertEqual(self.etat.propositions[0]["decision_mj"], "modifier")
        self.assertEqual(self.etat.propositions[0]["contenu"], "# Ma version")

    def test_refuser_demande_une_raison_puis_change_la_suite(self):
        self.aller_a_la_validation()
        self.cliquer("Refuser")
        self.assertEqual(len(self.etat.propositions), 1)  # sans raison, rien ne part
        next(t for t in self.page.text_input if t.label.startswith("Si vous refusez")).set_value("Trop riche").run()
        self.cliquer("Refuser")
        self.assertEqual(self.etat.propositions[0]["raison_mj"], "Trop riche")
        self.assertEqual(self.etat.attente["proposition_id"], "P2")

    def test_rouvrir_une_preparation(self):
        self.aller_a_la_validation()
        self.cliquer("Nouvelle préparation")
        self.assertIsNone(self.etat)
        self.cliquer("Rouvrir")
        self.assertEqual(self.etat.attente["type"], "validation")

    def test_le_panneau_compte_les_tokens_de_chaque_agent(self):
        self.aller_a_la_validation()
        totaux = totaux_par_agent(self.page.session_state["traces"])
        self.assertEqual(totaux["Analyste du monde"], {"appels": 2, "entree": 10600, "sortie": 810})
        affiche = {m.label: m.value for m in self.page.metric}
        self.assertEqual(affiche["Tokens entrée"], f"{sum(t['entree'] for t in totaux.values()):,}".replace(",", " "))


class TestPreparationEnregistree(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        for module, nom in ((module_etat, "RACINE_SORTIES"), (espace_mj, "ESPACE")):
            patch = mock.patch.object(module, nom, Path(dossier.name) / nom)
            patch.start()
            self.addCleanup(patch.stop)

    def test_rouvrir_une_copie_garde_les_traces_et_l_original(self):
        page = AppTest.from_file(str(RACINE / "app.py"), default_timeout=20).run()
        original = module_etat.EtatPreparation(id="0123abcd", campagne=page.selectbox[0].value, demande="la forêt")
        original.enregistrer()
        trace = {"heure": "10:00:00", "agent": "Orchestrateur", "type": "DÉCISION", "texte": "createur"}
        original.fichier.with_suffix(".traces.jsonl").write_text(json.dumps(trace) + "\n", encoding="utf-8")
        avant = original.fichier.read_text(encoding="utf-8")

        page.run()
        next(b for b in page.button if b.label == "Rouvrir une copie").click().run()
        self.assertFalse(page.exception)
        copie = page.session_state["etat"]
        self.assertNotEqual(copie.id, original.id)
        self.assertEqual(copie.demande, "la forêt")
        self.assertEqual(page.session_state["traces"], [trace])
        self.assertEqual(relire(copie.fichier.with_suffix(".traces.jsonl")), [trace])
        self.assertEqual(original.fichier.read_text(encoding="utf-8"), avant)

    def test_une_attente_429_est_expliquee(self):
        evt = {"agent": "Gardien", "type": "INFO",
               "texte": "Erreur 429 (trop de requêtes) : nouvelle tentative dans 30 s..."}
        self.assertEqual(phrase(evt), "**Gardien** attend 30 s : limite de Groq par minute (429)")


class TestAvecLeVraiOrchestrateur(test_preparation.Base):
    """Le vrai système, avec le faux modèle de test_preparation : seul le LLM est remplacé."""

    def test_refuser_puis_valider_ecrit_dans_les_notes(self):
        creer = dict(cible="Z1", nature="lieu", consigne="la forêt", raison="La forêt est vide.")
        self.scenario([test_preparation.outil("analyser_monde"), test_preparation.outil("creer", **creer),
                       test_preparation.outil("creer", **creer), test_preparation.outil("terminer", bilan="Fini.")],
                      [test_preparation.creation("Version A"), test_preparation.creation("Version B")],
                      [test_preparation.OK, test_preparation.OK])
        page = AppTest.from_file(str(RACINE / "app.py"), default_timeout=20)
        with mock.patch("common.llm.verifier_configuration", return_value=None):
            page.run()
            page.selectbox[0].set_value("brumeval").run()
            page.chat_input[0].set_value("ils vont dans la forêt").run()
            avant = self.notes()

            next(t for t in page.text_input if t.label.startswith("Si vous refusez")).set_value("Trop sombre").run()
            next(b for b in page.button if b.label == "Refuser").click().run()
            self.assertEqual(self.notes(), avant)
            next(b for b in page.button if b.label == "Valider").click().run()

        self.assertFalse(page.exception)
        etat = page.session_state["etat"]
        self.assertEqual([p["statut"] for p in etat.propositions], ["refusee", "validee"])
        nouvelles = set(self.notes()) - set(avant)
        self.assertEqual(nouvelles, {etat.propositions[1]["fichier"]})
        self.assertIn("Version B", self.notes()[nouvelles.pop()])
        self.assertEqual(relire(etat.fichier.with_suffix(".traces.jsonl")), page.session_state["traces"])


    def test_une_erreur_imprevue_ne_relance_pas_les_agents(self):
        self.scenario([KeyError("bug"), test_preparation.outil("terminer", bilan="Fini.")])
        page = AppTest.from_file(str(RACINE / "app.py"), default_timeout=20)
        with mock.patch("common.llm.verifier_configuration", return_value=None):
            page.run()
            page.chat_input[0].set_value("   ").run()
            self.assertIsNone(page.session_state["etat"])  # demande vide : rien ne démarre
            page.chat_input[0].set_value("la forêt").run()
            page.run()  # recharger la page
            self.assertFalse(page.exception)
            self.assertEqual(len(self.recus), 1)
            next(b for b in page.button if b.label == "Continuer la préparation").click().run()
        self.assertEqual(page.session_state["etat"].statut, "termine")


class TestTexteDuLLM(unittest.TestCase):
    def test_une_image_ecrite_par_le_llm_n_est_pas_affichee(self):
        self.assertEqual(court("![x](http://pirate.example)"), "\\!\\[x\\](http\\://pirate.example)")


if __name__ == "__main__":
    unittest.main()
