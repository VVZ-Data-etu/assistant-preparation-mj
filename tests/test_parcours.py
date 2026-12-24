"""
Parcours complets avec les vrais agents et un faux modèle : analyste des joueurs, créateur, gardien, MJ.

Lancer :  python -m unittest discover tests
"""

import unittest
from unittest import mock

from agents import analyste_joueurs
from common import llm
from orchestrateur import etat as module_etat
from orchestrateur import preparation
from outils import espace_mj
from scripts import mesurer_preparation
from tests.test_preparation import OK, Base, creation, outil, texte

QUESTIONS = texte({"questions": [{"texte": "Qui sera absent ?", "options": ["Personne", "Liss"]}]})


def prediction(titre, extrait, fichier="joueurs/brannoc_notes.md"):
    return {"titre": titre, "resume": "Il cherche son frère.", "joueurs": ["Brannoc"], "cible": "la forêt",
            "priorite": "haute", "sources": [{"fichier": fichier, "extrait": extrait}]}


class TestParcours(Base):
    def setUp(self):
        super().setUp()
        correctif = mock.patch.object(preparation, "analyste_joueurs", analyste_joueurs)
        correctif.start()
        self.addCleanup(correctif.stop)

    def test_questions_predictions_creation_validation(self):
        self.scenario([outil("analyser_joueurs"), outil("creer", cible="J1", nature="lieu", consigne="La forêt"),
                       outil("terminer", bilan="La forêt est prête.")], [creation("Lisière noire")], [OK])
        self.reponses[analyste_joueurs.NOM] = [QUESTIONS, texte({"predictions": [
            prediction("Fouiller la forêt", "on va dans la forêt, on règle les moutons"),
            prediction("Voler le trésor", "phrase inventée par le modèle")], "alertes": [], "questions": []})]
        avant = self.notes()

        etat = self.lancer("que vont faire mes joueurs ?")
        self.assertEqual((etat.statut, etat.attente["type"]), ("attente_mj", "question"))
        self.assertEqual(etat.attente["questions"][0]["options"], ["Personne", "Liss"])

        # le MJ ferme la page puis revient : l'état est relu depuis le disque
        etat = preparation.avancer(preparation.repondre(preparation.charger("brumeval", etat.id), {"reponses": ["Liss"]}))
        self.assertEqual([(p["id"], p["titre"]) for p in etat.predictions], [("J1", "Fouiller la forêt")])
        self.assertIn("Réponse du MJ : Liss", self.recus_par(analyste_joueurs.NOM)[1])
        self.assertIn("Fouiller la forêt", self.recus_par("Créateur")[0])
        self.assertEqual(etat.attente["type"], "validation")
        self.assertEqual(self.notes(), avant)

        etat = preparation.avancer(preparation.repondre(etat, {"decision": "valider"}))
        self.assertEqual(etat.statut, "termine")
        self.assertEqual(etat.cible("J1")["statut"], "traitee")
        ecrit = preparation.bilan(etat)["ecrits"][0]["fichier"]
        self.assertIn("Des hurlements montent", espace_mj.lire("brumeval", ecrit))
        self.assertEqual(self.analyses, 0)  # la demande ne passe pas par l'analyste du monde


class TestMesures(Base):
    def setUp(self):
        super().setUp()
        self.serie = espace_mj.ESPACE.parent / "mesures"
        for cible, nom in [(espace_mj, "ESPACE"), (module_etat, "RACINE_SORTIES"),
                           (preparation, "RACINE_SORTIES"), (llm, "FICHIER_TRACES")]:
            self.addCleanup(setattr, cible, nom, getattr(cible, nom))

    def executer(self, numero):
        return mesurer_preparation.executer("brumeval", "la forêt", self.serie / f"execution_{numero}")

    def test_executions_isolees_et_moyenne(self):
        travail = espace_mj.ESPACE
        self.scenario([outil("analyser_monde"), outil("creer", cible="Z1", nature="lieu"), outil("terminer", bilan="x")] * 2,
                      [creation()] * 2, [OK] * 2)
        mesures = [self.executer(1), self.executer(2)]
        self.assertEqual([m["statut"] for m in mesures], ["termine"] * 2)
        self.assertEqual(self.analyses, 2)     # rien n'est réutilisé d'une exécution à l'autre
        self.assertFalse(travail.exists())     # les notes de travail du MJ ne sont pas touchées
        self.assertEqual(mesures[1]["agents"]["Orchestrateur"]["appels"], 3)
        texte_rapport = mesurer_preparation.rapport(mesures, (1, 10))
        self.assertIn("| Créateur | 1.0 | 1000 | 100 | 0.0 | 0.0020 |", texte_rapport)

    def test_execution_arretee_hors_moyenne(self):
        self.scenario([llm.ErreurLLM("quota atteint")])
        mesure = self.executer(1)
        self.assertEqual(mesure["statut"], "arrete")
        self.assertNotIn("Moyenne", mesurer_preparation.rapport([mesure], (1, 10)))


if __name__ == "__main__":
    unittest.main()
